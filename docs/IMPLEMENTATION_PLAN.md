<p align="center">
  <a href="IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="fa/IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../README.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <strong>🗺️ Implementation Plan</strong>
</p>

# Phased Implementation Plan

Execute this project strictly phase by phase. Complete and verify each checkpoint before moving to the next.

## Roadmap Pipeline

```mermaid
flowchart LR
    classDef p fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef gate fill:#1e293b,stroke:#38bdf8,color:#f8fafc

    P1["Phase 1: Core, DBs & Text Sync"]:::p --> P2["Phase 2: Multimodal & Web Extractors"]:::p
    P2 --> P3["Phase 3: RAG Engine & Eval Gate"]:::p
    P3 --> P4["Phase 4: Next.js 15 RTL Web UI"]:::gate
    P3 --> P5["Phase 5: Telegram Bot & Docker"]:::gate
```

## Phase Summary

| Phase | Goal | Key Verification Gate | Status |
| :--- | :--- | :--- | :--- |
| **Phase 1** | Scaffolding, SQLite (WAL), Qdrant, Persian Normalizer & Text Sync | 50 messages in SQLite + searchable in Qdrant | `Pending` |
| **Phase 2** | Web, GitHub, YouTube, Vision, Audio, Video & Document Extractors | 20 diverse posts cached with zero crashes on dead links | `Pending` |
| **Phase 3** | Hybrid RAG, Reranker, Abstention, Streaming API & Golden Eval | `Recall@5 >= 0.85` & `Citation Accuracy == 1.00` | `Pending` |
| **Phase 4** | Next.js 15 RTL UI + `ChannelAttributionCard.tsx` | End-to-end streaming, follow-ups, filters & source links | `Pending` |
| **Phase 5** | `aiogram` v3 Bot (HTTP) + Docker Compose (Qdrant Server Mode) | Web UI & Bot run concurrently with zero lock errors | `Pending` |

---

## Phase 1: Project Scaffolding, Databases & Text Ingestion
**Goal:** Set up repository structure, configuration, SQLite persistence (WAL mode), Qdrant hybrid collection, Persian normalization, and basic text-only GitHub ingestion.

- [ ] Create the directory structure defined in [`docs/TECH_STACK.md`](TECH_STACK.md) along with `requirements.txt` and `.env.example`.
- [ ] Implement `backend/app/config.py` using `pydantic-settings`.
- [ ] Implement `backend/app/utils/persian.py` for deterministic Persian normalization (`ي/ك` -> `ی/ک`, ZWNJ cleanup, Persian/Arabic numerals -> ASCII).
- [ ] Implement SQLite models in `backend/app/db/sqlite.py` with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;`:
  - `Posts` (raw hash, normalized text, metadata, `child_reply_ids`, `correction_notes`, extraction status).
  - `UrlCache`, `MediaCache`, `SyncState`, `ChatSession`, and `ChatMessage`.
- [ ] Implement `backend/app/db/qdrant.py` supporting both `server` (default for Docker/multi-process) and `local` modes, initializing Dense (`gemini-embedding-001`) + Sparse (`Qdrant/bm25`) vectors and payload indexes (`year`, `date_unixtime`, `content_types`, `hashtags`).
- [ ] Implement `backend/app/ingestion/github_sync.py` and `text_parser.py` to fetch `{YEAR}.json` files dynamically from `DevTwitter/devtwitter-data`, reconstruct rich text/code blocks, resolve bidirectional `reply_to_message_id` / `child_reply_ids`, extract links/hashtags, and support `--dry-run` in `scripts/run_sync.py`.

> [!TIP]
> **Phase 1 Verification Checkpoint:** Run `python -m scripts.run_sync --years 2025 --text-only --limit 50` and verify 50 messages are stored in SQLite and searchable in Qdrant (including Persian normalized keyword queries).

---

## Phase 2: Universal Multimodal & Web Context Extractors
**Goal:** Enrich messages with deep context from external URLs and all Telegram media/document attachments safely and idempotently.

- [ ] Implement `backend/app/utils/security.py` (SSRF IP-range blocklist + Zip Bomb & Path Traversal guards) and `backend/app/utils/retry.py` (exponential backoff + jitter for `429`/`5xx`).
- [ ] Implement `backend/app/ingestion/web_extractor.py` for GitHub repos (`README.md` + metadata), YouTube transcripts (graceful skip on IP block), and general web articles via `httpx` + `trafilatura` with SSRF checks, semaphore concurrency (`MAX_CONCURRENT_EXTRACTIONS`), and SQLite caching.
- [ ] Implement `backend/app/ingestion/media_extractor.py` resolving `media_domain` (`https://media.dvtw.ir/`):
  - Images (`photo`, `image/*`) -> Gemini Vision OCR + technical summary.
  - Audio/Voice (`voice_message`, `audio/*`) -> Gemini Files API (delete after processing) -> transcription + summary.
  - Video/Animations (`video_file`, `animation`, `video/*`) -> Gemini Files API (cap at `MAX_MEDIA_SIZE_MB=50`, delete after processing).
  - Documents (`application/pdf` via PyMuPDF + Vision fallback; UTF-8 code/text; `.zip`/`.tar.gz` safe inspection) and `poll` formatting.
- [ ] Integrate extractors into `backend/app/ingestion/pipeline.py` with Parent-Child semantic chunking and cost-estimation logging.

> [!TIP]
> **Phase 2 Verification Checkpoint:** Test ingestion on 20 diverse messages containing images, external links, PDFs, and polls; inspect SQLite `MediaCache` and `UrlCache` to confirm rich extracted context, zero crashes on dead/403 links, and no leftover temporary Gemini Files API uploads.

---

## Phase 3: Core RAG Engine, FastAPI Endpoints & Evaluation Harness
**Goal:** Build conversational hybrid retrieval, reranking, abstention, grounded generation, streaming API, and automated evaluation.

- [ ] Implement `backend/app/rag/query_analyzer.py` (uses `chat_history` to rewrite follow-up questions into standalone queries, extracts year/content filters, and generates normalized Persian + English search queries).
- [ ] Implement `backend/app/rag/retriever.py` (Qdrant Hybrid RRF search + Jina/Cohere/LLM reranking + lightweight `reaction_score` boost + per-post deduplication + `RERANK_MIN_SCORE` abstention gate).
- [ ] Implement `backend/app/rag/generator.py` (grounded Persian prompt with Indirect Prompt Injection isolation, inline `[Post #ID]` citations, post-generation citation whitelist verification, no repetitive channel-source boilerplate per message, and structured source payload builder).
- [ ] Implement FastAPI routes (`routes_chat.py`, `routes_posts.py`, `routes_admin.py`, `/health`) including SSE streaming (`/api/v1/chat/stream`) and structured stage latency/token logging.
- [ ] Create `backend/eval/golden_dataset.json` (30–50 curated questions across text, OCR, web, audio/video, follow-ups, and abstention cases) and `backend/eval/run_eval.py`.

> [!TIP]
> **Phase 3 Verification Checkpoint:** Query `/api/v1/chat` with image-only/web-only questions, a follow-up question, and an out-of-domain question; run `python -m eval.run_eval` and verify `Recall@5 >= 0.85` and `Citation Accuracy == 1.00`.

---

## Phase 4: Next.js Web Application (RTL UI)
**Goal:** Build a polished, responsive Persian web interface with dedicated DevTwitter channel attribution.

- [ ] Initialize Next.js 15 + TypeScript + Tailwind CSS in `frontend/` with `Vazirmatn` font and RTL layout (`<html lang="fa" dir="rtl">`).
- [ ] Copy [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg) to `frontend/public/images/devtwitter-logo.jpg` and build `ChannelAttributionCard.tsx` (placed in the sidebar/footer) crediting `@DevTwitter` and `DevTwitter/devtwitter-data`.
- [ ] Build `ChatWindow.tsx` and `MessageBubble.tsx` supporting SSE token streaming, multi-turn `chat_history`, Markdown tables, and bidirectional (`dir="auto"`) syntax-highlighted code blocks.
- [ ] Build `SourceCard.tsx` displaying cited Telegram post metadata, badges (`متن`, `تصویر`, `لینک وب`, `فایل`, `صوت/ویدیو`), extracted context preview, and external links.
- [ ] Build `FilterSidebar.tsx` allowing users to filter by Year (`2020–2026+`) and Content Type, plus displaying channel archive stats from `/api/v1/stats`.

> [!TIP]
> **Phase 4 Verification Checkpoint:** Run backend + frontend locally and verify end-to-end streaming chat, multi-turn follow-ups, code block rendering, filtering, source links, and the DevTwitter attribution card.

---

## Phase 5: Telegram Bot Integration & Docker Deployment
**Goal:** Connect the Telegram bot interface via HTTP API and package the full multi-service stack with Qdrant Server Mode.

- [ ] Implement `backend/app/bot/bot.py` and `handlers.py` using `aiogram` v3:
  - Commands: `/start`, `/about` (both crediting `@DevTwitter` and `DevTwitter/devtwitter-data`), `/help`, `/year <YYYY>`, `/stats`, and admin `/sync`.
  - Direct Q&A calling FastAPI over HTTP (`BACKEND_API_URL`) with per-chat `session_id` memory, clean formatting (without repetitive source boilerplate in every reply), and Inline Keyboard URL buttons (`پست #8250 در کانال`).
- [ ] Create `docker-compose.yml` (with dedicated `qdrant`, `backend`, `bot`, and `frontend` services), `backend/Dockerfile`, `frontend/Dockerfile`, and update `README.md`.

> [!TIP]
> **Phase 5 Verification Checkpoint:** Run `docker-compose up --build` and verify both the Web UI and Telegram Bot work simultaneously against Qdrant Server & SQLite (WAL) with zero lock errors.
