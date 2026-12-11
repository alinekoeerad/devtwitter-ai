<p align="center">
  <a href="IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/English-Active-2563eb?style=for-the-badge" alt="English" /></a>
  <a href="fa/IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

# Phased Implementation Plan

Execute this project strictly phase by phase. Complete and verify each phase before moving to the next.

---

## Phase 1: Project Scaffolding, Databases & Text Ingestion
**Goal:** Set up repository structure, configuration, SQLite persistence (WAL mode), Qdrant hybrid collection, Persian normalization, and basic text-only GitHub ingestion.

1. Create the directory structure defined in [`docs/TECH_STACK.md`](TECH_STACK.md) along with `requirements.txt` and `.env.example`.
2. Implement `backend/app/config.py` using `pydantic-settings`.
3. Implement `backend/app/utils/persian.py` for deterministic Persian normalization (`ي/ك` -> `ی/ک`, ZWNJ cleanup, Persian/Arabic numerals -> ASCII).
4. Implement SQLite models in `backend/app/db/sqlite.py` with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;`:
   - `Posts` (raw hash, normalized text, metadata, `child_reply_ids`, `correction_notes`, extraction status).
   - `UrlCache` (caches crawled web pages by URL SHA-256).
   - `MediaCache` (caches multimodal extractions by media path/hash).
   - `SyncState` (tracks GitHub file SHAs and last synced message IDs).
   - `ChatSession` & `ChatMessage` (stores multi-turn conversation history).
5. Implement `backend/app/db/qdrant.py` supporting both `server` (default for Docker/multi-process) and `local` modes, initializing a Qdrant collection with Dense (`gemini-embedding-001`) and Sparse (`Qdrant/bm25`) vector configurations and payload indexes (`year`, `date_unixtime`, `content_types`, `hashtags`).
6. Implement `backend/app/ingestion/github_sync.py` and `text_parser.py` to fetch `{YEAR}.json` files dynamically from `DevTwitter/devtwitter-data`, reconstruct rich text/code blocks, resolve bidirectional `reply_to_message_id` / `child_reply_ids` context, extract links/hashtags, and support `--dry-run` in `scripts/run_sync.py`.
7. **Verification Checkpoint:** Run `python -m scripts.run_sync --years 2025 --text-only --limit 50` and verify 50 messages are stored in SQLite and searchable in Qdrant (including Persian normalized keyword queries).

---

## Phase 2: Universal Multimodal & Web Context Extractors
**Goal:** Enrich messages with deep context from external URLs and all Telegram media/document attachments safely and idempotently.

1. Implement `backend/app/utils/security.py` (SSRF IP-range blocklist for private/loopback/metadata IPs, plus Zip Bomb & Path Traversal guards) and `backend/app/utils/retry.py` (exponential backoff + jitter for 429/5xx).
2. Implement `backend/app/ingestion/web_extractor.py`:
   - Handle GitHub repository URLs (fetch repo metadata + `README.md`).
   - Handle YouTube URLs (fetch title + transcript, with graceful fallback on IP blocks).
   - Handle general web articles/docs using `httpx` + `trafilatura` with SSRF checks, semaphore concurrency control (`MAX_CONCURRENT_EXTRACTIONS`), and SQLite caching.
3. Implement `backend/app/ingestion/media_extractor.py`:
   - Resolve full asset URLs using each JSON file's `media_domain` (`https://media.dvtw.ir/`).
   - Images (`photo`, `image/*`) -> Gemini Vision OCR + technical summary.
   - Audio/Voice (`voice_message`, `audio/*`) -> Gemini Files API (with post-extraction delete) -> transcription + summary.
   - Video/Animations (`video_file`, `animation`, `video/*`) -> Gemini Files API (cap at `MAX_MEDIA_SIZE_MB=50`, delete after processing) -> multimodal extraction.
   - Documents (`application/pdf` via PyMuPDF + Vision fallback; text/code files; `.zip`/`.tar.gz` safe inspection).
   - Polls (`poll` question & vote results).
4. Integrate extractors into `backend/app/ingestion/pipeline.py` with Parent-Child semantic chunking and cost-estimation logging.
5. **Verification Checkpoint:** Test ingestion on 20 diverse messages containing images, external links, PDFs, and polls; inspect SQLite `MediaCache` and `UrlCache` to confirm rich extracted context, zero crashes on dead/403 links, and no leftover temporary Gemini Files API uploads.

---

## Phase 3: Core RAG Engine, FastAPI Endpoints & Evaluation Harness
**Goal:** Build conversational hybrid retrieval, reranking, abstention, grounded generation, streaming API, and automated evaluation.

1. Implement `backend/app/rag/query_analyzer.py` (uses `chat_history` to rewrite follow-up questions into standalone queries, extracts year/content filters, and generates normalized Persian + English search queries).
2. Implement `backend/app/rag/retriever.py` (Qdrant Hybrid RRF search + Jina/Cohere/LLM reranking + lightweight `reaction_score` boost + per-post deduplication + `RERANK_MIN_SCORE` abstention gate).
3. Implement `backend/app/rag/generator.py` (grounded Persian prompt with Indirect Prompt Injection isolation, inline `[Post #ID]` citations, post-generation citation whitelist verification, no repetitive channel-source boilerplate per message, and structured source payload builder).
4. Implement FastAPI routes (`routes_chat.py`, `routes_posts.py`, `routes_admin.py`, and `/health`) including SSE streaming (`/api/v1/chat/stream`) and structured stage latency/token logging.
5. Create `backend/eval/golden_dataset.json` (30–50 curated questions across text, OCR, web, audio/video, follow-ups, and abstention cases) and `backend/eval/run_eval.py`.
6. **Verification Checkpoint:**
   - Query `/api/v1/chat` with questions whose answers exist only inside an image or linked web page, plus a follow-up question and an out-of-domain question, verifying accurate Persian answers, abstention, and clickable `t.me/DevTwitter/<id>` citations.
   - Run `python -m eval.run_eval` and verify `Recall@5 >= 0.85` and `Citation Accuracy == 1.00`.

---

## Phase 4: Next.js Web Application (RTL UI)
**Goal:** Build a polished, responsive Persian web interface with dedicated DevTwitter channel attribution.

1. Initialize Next.js 15 + TypeScript + Tailwind CSS in `frontend/` with `Vazirmatn` font and RTL layout (`<html lang="fa" dir="rtl">`).
2. Copy [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg) to `frontend/public/images/devtwitter-logo.jpg` and build `ChannelAttributionCard.tsx` (placed in the sidebar/footer) showcasing the DevTwitter logo, channel name, and links to `https://t.me/DevTwitter` and `https://github.com/DevTwitter/devtwitter-data`.
3. Build `ChatWindow.tsx` and `MessageBubble.tsx` supporting SSE token streaming, multi-turn `chat_history`, Markdown tables, and bidirectional (`dir="auto"`) syntax-highlighted code blocks.
4. Build `SourceCard.tsx` displaying cited Telegram post metadata, badges (`متن`, `تصویر`, `لینک وب`, `فایل`, `صوت/ویدیو`), extracted context preview, and external links.
5. Build `FilterSidebar.tsx` allowing users to filter by Year (`2020–2026+`) and Content Type, plus displaying channel archive stats from `/api/v1/stats`.
6. **Verification Checkpoint:** Run backend + frontend locally and verify end-to-end streaming chat, multi-turn follow-ups, code block rendering, filtering, source links, and the DevTwitter attribution card.

---

## Phase 5: Telegram Bot Integration & Docker Deployment
**Goal:** Connect the Telegram bot interface via HTTP API and package the full multi-service stack with Qdrant Server Mode.

1. Implement `backend/app/bot/bot.py` and `handlers.py` using `aiogram` v3:
   - Commands: `/start`, `/about` (both crediting `@DevTwitter` and `DevTwitter/devtwitter-data`), `/help`, `/year <YYYY>`, `/stats`, and admin `/sync`.
   - Direct Q&A calling the FastAPI backend over HTTP (`BACKEND_API_URL`) with per-chat `session_id` memory, formatting responses in Telegram HTML/MarkdownV2 (without repetitive source boilerplate in every reply), and attaching Inline Keyboard URL buttons for each cited post (`پست #8250 در کانال`).
2. Create `docker-compose.yml` (with a dedicated `qdrant` service, `backend`, `bot`, and `frontend` services), `backend/Dockerfile`, `frontend/Dockerfile`, and a clear `README.md` with setup instructions.
3. **Verification Checkpoint:** Run full stack via `docker-compose up --build` and verify both the Web UI and Telegram Bot work simultaneously against the shared Qdrant Server & SQLite (WAL) stores with zero lock errors.
