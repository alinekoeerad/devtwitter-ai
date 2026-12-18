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

Execute this project phase by phase. Complete and verify each checkpoint before moving to the next. **Phases 4 and 5 can run in parallel after Phase 3** (or sequentially if executed by a single agent).

## Roadmap Pipeline

```mermaid
flowchart LR
    classDef p fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef bf fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef gate fill:#1e293b,stroke:#38bdf8,color:#f8fafc

    P1["Phase 1: Core, Qdrant Compose, Local E5 & Text Sync"]:::p --> P2["Phase 2: Web/Media Extractors & Offline GPU Bridge"]:::p
    P2 --> BF["Corpus Backfill (1+ Yr text,web + Sampled/GPU image)"]:::bf
    BF --> P3["Phase 3: RAG Engine, Streaming Guard & Eval Gate"]:::p
    P3 --> P4["Phase 4: Next.js 15 RTL Web UI"]:::gate
    P3 --> P5["Phase 5: Telegram Bot & Full Docker"]:::gate
```

## Phase Summary

| Phase | Goal | Key Verification Gate | Status |
| :--- | :--- | :--- | :--- |
| **Phase 1** | Scaffolding, Qdrant Compose, SQLite (WAL), Local E5 + BM25, Text Sync & Unit Tests | 50 msgs in SQLite + Qdrant (`devtwitter_multilingual_e5_large`) at $0 embedding cost; `test_persian` & `test_chunking` pass | `Completed` |
| **Phase 2** | Web/Doc Extractors, Smart Media Filter, Offline GPU `media_cache_io.py` & Corpus Backfill | 20 diverse posts cached; `test_security` & `test_media_cache_io` pass; 1+ yr `text,web` + sampled/imported `image` backfilled | `Completed` |
| **Phase 3** | Server Sessions, Provider-Agnostic LLM, Intent Routing, Citation Guard, Eval & Unit Tests | `test_citation_stream` (`1.00`), `Recall@5 >= 0.85`, `MRR@5 >= 0.70`, `Faithfulness >= 0.90`, `Abstention >= 0.90` + 95% CIs + TTFT | `Completed (Eval Expansion Pending)` |
| **Phase 4** | Next.js 15 RTL UI (`UUIDv4` session, dynamic years, `<img>` guard, Attribution Footer) | End-to-end streaming, follow-ups, dynamic filters, source links & attribution footer | `Completed` |
| **Phase 5** | `aiogram` v3 Bot (`X-Bot-Secret`) + Full Docker Compose | Web UI & Bot run concurrently against Qdrant Server & SQLite WAL with zero locks | `Completed` |

---

## Phase 1: Project Scaffolding, Databases & Zero-Cost Text Ingestion

**Goal:** Set up repository structure, minimal Qdrant `docker-compose.yml`, SQLite persistence (local-disk WAL mode), Qdrant hybrid collection with local CPU `fastembed` (`intfloat/multilingual-e5-large`), Persian normalization, text-only GitHub ingestion, and unit tests.

- [x] Create the directory structure defined in [`docs/TECH_STACK.md`](TECH_STACK.md) along with `requirements.txt`, `.env.example`, and a minimal `docker-compose.yml` running the `qdrant` server (`QDRANT_MODE=server` is required from Phase 1).
- [x] Implement `backend/app/config.py` using `pydantic-settings` (including `EMBEDDING_MODEL=intfloat/multilingual-e5-large`, `EMBEDDING_DIM=1024`, `QDRANT_COLLECTION_NAME=devtwitter_multilingual_e5_large`, multi-provider LLM/Groq Whisper settings, and smart media filter flags).
- [x] Implement `backend/app/utils/persian.py` for canonical Persian normalization (`ي/ك` -> `ی/ک`, Persian/Arabic numerals -> ASCII, ZWNJ -> regular space for BM25 while preserving display `clean_text` and English identifiers like `useEffect` and `--max-old-space-size`).
- [x] Implement SQLite models in `backend/app/db/sqlite.py` with `PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout=5000;`, `PRAGMA foreign_keys=ON;`, and `PRAGMA synchronous=NORMAL;` (local disk only, short batched write transactions):
  - `Posts` (`raw_hash`, `is_dirty`, `normalized_text`, metadata, `child_reply_ids`, `correction_notes`, extraction status).
  - `UrlCache`, `MediaCache`, `SyncState`, `ChatSession`, and `ChatMessage`.
- [x] Implement `backend/app/db/qdrant.py` initializing collection `devtwitter_multilingual_e5_large` with local CPU `fastembed` Dense (`intfloat/multilingual-e5-large`, `passage_embed` at index time / `query_embed` at query time, with contextual header) + Sparse (`Qdrant/bm25` **excluding** contextual header) vectors, payload indexes (`message_id`, `year`, `date_unixtime`, `content_types`, `hashtags`), stale-point deletion by `message_id`, and deterministic `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")` point IDs.
- [x] Implement `backend/app/ingestion/github_sync.py` and `text_parser.py` to fetch `{YEAR}.json` files dynamically from `DevTwitter/devtwitter-data`, reconstruct rich text/code blocks, resolve bidirectional **Reply Threads** (marking parent `is_dirty=True` when a child reply arrives), extract links/hashtags, and support `--dry-run` (full media inventory: counts, MB per type, **filtered vs. actionable counts**, estimated API cost), `--tiers`, and `--limit` in `scripts/run_sync.py`.
- [x] Add `pytest` unit tests in `backend/tests/test_persian.py` and `backend/tests/test_chunking.py` (covering ZWNJ normalization, English identifier preservation, `is_dirty`, `uuid5` determinism, and stale-chunk deletion).

> [!TIP]
> **Phase 1 Verification Checkpoint:** Start `qdrant` via `docker compose up -d qdrant`, run `pytest backend/tests/test_persian.py backend/tests/test_chunking.py`, then run `python -m scripts.run_sync --years 2025 --tiers text --limit 50` and verify 50 messages are stored in SQLite and searchable in Qdrant (`devtwitter_multilingual_e5_large`) with zero embedding API calls.

---

## Phase 2: Universal Extractors, Smart Filtering, Offline GPU Backfill & Corpus Backfill

**Goal:** Enrich messages with web/document/media extractors, implement smart media pre-filtering and offline Kaggle/Colab GPU `MediaCache` import/export, then backfill a substantial evaluation corpus.

- [x] Implement `backend/app/utils/security.py` (`follow_redirects=False` SSRF redirect-hop validation, `http`/`https`-only schemes, Zip Bomb & Path Traversal guards) and `backend/app/utils/retry.py` (exponential backoff + jitter for `429`/`5xx`).
- [x] Implement `backend/app/ingestion/web_extractor.py` for GitHub repos (`README.md` + metadata), YouTube transcripts (graceful skip on IP block), and general web articles via `httpx` (`follow_redirects=False` + hop check) + `trafilatura` with semaphore concurrency (`MAX_CONCURRENT_EXTRACTIONS`) and SQLite caching.
- [x] Implement `backend/app/ingestion/media_extractor.py` resolving `media_domain` (`https://media.dvtw.ir/`) with smart pre-filtering & multi-provider ongoing APIs:
  - Skip `animation` (GIFs) and `sticker` from heavy processing (`SKIP_ANIMATIONS=true`).
  - Images (`photo`, `image/*`): prioritize short-caption / no-link images (`IMAGE_OCR_MAX_CAPTION_CHARS=300`, `SKIP_BANNER_IMAGES_WITH_LINKS=true`) -> Gemini Flash Vision OCR + technical summary.
  - Audio/Voice (`voice_message`, `audio/*`) -> Groq Whisper (`whisper-large-v3-turbo`) or Gemini Flash fallback.
  - Video (`video_file`, `video/*`) -> default `VIDEO_EXTRACT_MODE=audio_keyframes` (`ffmpeg` audio track transcription + 2–3 sampled keyframes); raw 50MB upload via Gemini Files API (delete after processing) opt-in only.
  - Documents (`application/pdf` via PyMuPDF + Vision fallback; UTF-8 code/text; `.zip`/`.tar.gz` safe inspection) and `poll` formatting.
- [x] Implement `backend/scripts/media_cache_io.py` (`--export-pending media_manifest.jsonl`, `--import-cache media_cache.jsonl` marking affected posts `is_dirty=True`), `backend/scripts/offline_media_worker.py`, and `notebooks/colab_offline_media_gpu.ipynb` (Kaggle/Colab GPU worker using `faster-whisper` `large-v3-turbo` + `Qwen2.5-VL-7B-Instruct` 4-bit).
- [x] Integrate extractors in `backend/app/ingestion/pipeline.py`, Post-to-Chunk Hierarchy in `backend/app/ingestion/chunking.py`, and orchestration + `MAX_DAILY_INGESTION_COST_USD` enforcement in `backend/scripts/run_sync.py`.
- [x] Add `pytest` unit tests in `backend/tests/test_security.py` (SSRF redirect-hop blocking, non-http scheme rejection, Zip Bomb / Path Traversal rejection) and `backend/tests/test_media_cache_io.py` (manifest export, idempotent cache import, and `is_dirty=True` propagation).
- [x] **Corpus Backfill:** Implemented `notebooks/colab_full_backfill.ipynb` (zero-cost T4 GPU full 6-year `2020–2025` backfill with per-year Google Drive auto-checkpointing) + `backend/scripts/restore_from_colab.py`, restoring **10,050 posts**, **4,298 cached web extractions**, and **14,040 Qdrant hybrid points** (`devtwitter_multilingual_e5_large`). Offline GPU media (`image`/`video`) remains optional via `media_cache_io.py`, `offline_media_worker.py`, and `notebooks/colab_offline_media_gpu.ipynb`.

> [!TIP]
> **Phase 2 Verification Checkpoint:** Run `pytest backend/tests/test_security.py backend/tests/test_media_cache_io.py`; test ingestion on 20 diverse messages; confirm smart filtering skips GIFs/stickers, `MediaCache`/`UrlCache` populate cleanly, zero crashes on dead/403 links, and complete the 1-year `text,web` + sampled/imported `image` Corpus Backfill.

---

## Phase 3: Core RAG Engine, FastAPI Endpoints & Evaluation Harness

**Goal:** Build server-side session management, provider-agnostic LLM calls, intent routing, local `query_embed` hybrid retrieval, calibrated reranking, streaming citation guard, and automated evaluation.

- [x] Implement server-side `ChatSession` / `ChatMessage` history (`MAX_HISTORY_TURNS=8`), `DailyQuotaModel` (`DEFAULT_DAILY_FREE_QUOTA=20`), transient BYOK (`X-Gemini-Api-Key`, `X-Gemini-Model`), `GET /api/v1/quota`, `GET /api/v1/models`, `GET /api/v1/popular-questions`, `DELETE /api/v1/sessions/{session_id}`, and `slowapi` rate limiting in `routes_chat.py` / `routes_quota.py` / `routes_posts.py`.
- [x] Implement provider-agnostic `LLMClient` (`gemini-2.5-flash` + `gemini-3.5-flash-lite` with `404` fallback, `ThinkingConfig(thinking_budget=0)` on 2.5 JSON calls, plus OpenAI-compatible Groq/OpenRouter).
- [x] Implement `query_analyzer.py` (single-call `intent` routing, rewrite, `years: list[int]` / `content_types` filters, FA/EN variants), `retriever.py` (concurrent E5+BM25 encoding, Qdrant `MatchAny` multi-year filter, Abstention Gate before `log1p` boost), and `generator.py` (Streaming Citation State Machine preserving `prior_cited` across non-`chitchat` follow-up turns).
- [x] Add `pytest` unit tests (`test_citation_stream.py`, `test_quota_and_byok.py`, `test_bot_formatting.py` — **40 tests passing** total).
- [x] Implement `backend/eval/run_eval.py` (reporting `Recall@5`, `Abstention Accuracy`, `Faithfulness` via LLM-as-a-Judge with **95% Wilson confidence intervals**, `MRR@5`, and `TTFT_ms` `p50`/`p95`) and starter datasets `backend/eval/golden_dev.json` (5 cases) and `backend/eval/golden_test.json` (6 cases including ZWNJ variants `می‌خواهم/میخواهم` and bilingual pairs `داکر/Docker`).
- [ ] Expand `golden_dev.json` (~25 tuning questions) and `golden_test.json` (~25–35 held-out questions) and verify all Phase 3 evaluation gate targets.

> [!TIP]
> **Phase 3 Verification Checkpoint:** Run `pytest backend/tests/test_citation_stream.py`; query `/api/v1/chat` with image-only/web-only questions, a follow-up question, and an out-of-domain question; run `python -m eval.run_eval` against `golden_test.json` and verify `Recall@5 >= 0.85`, `MRR@5 >= 0.70`, `Faithfulness >= 0.90`, `Abstention Accuracy >= 0.90`, and TTFT targets (`p50 <= 1.5s`, `p95 <= 3.0s`).

---

## Phase 4: Next.js Web Application (RTL UI) — *Parallelizable with Phase 5*

**Goal:** Build a polished, responsive Persian web interface with dedicated DevTwitter channel attribution and Markdown security guards.

- [x] Initialize Next.js 15 + TypeScript + Tailwind CSS in `frontend/` (`3010:3000`) with `Vazirmatn` font, Dark (`Logo Graphite`) & Light (`Warm Soft Paper`) themes (`globals.css`), and RTL layout (`<html lang="fa" dir="rtl">`).
- [x] Install theme-matched logo variants (`devtwitter-logo.jpg` + `devtwitter-logo-light.jpg`) in `DevTwitterLogo.tsx` and browser favicon (`layout.tsx`), plus active `@DevTwitter` footer attribution in `FilterSidebar.tsx` (`ChannelAttributionCard.tsx` also exists as a standalone/unused component).
- [x] Build `ChatWindow.tsx` and `MessageBubble.tsx` (UUIDv4 sessions, SSE streaming, Edit/Regenerate/Retry, `TTFT` formatting, Export MD, live Top-3 popular questions from `/api/v1/popular-questions`, and `<img>` exfiltration guard).
- [x] Build `FilterBar.tsx` (minimal dynamic Glass Popover with multi-year `years` + `content_types` from `GET /api/v1/stats`), `FilterSidebar.tsx` (Pin/Rename/Delete/Search), `PostInspectorDrawer.tsx`, and `ApiSettingsModal.tsx` (BYOK + Owner + live `/api/v1/models`).

> [!TIP]
> **Phase 4 Verification Checkpoint:** Run backend + frontend locally and verify end-to-end streaming chat, server-managed multi-turn follow-ups, dynamic year filters, `<img>` exfiltration blocking, source links, and the DevTwitter attribution card.

---

## Phase 5: Telegram Bot Integration & Full Docker Deployment — *Parallelizable with Phase 4*

**Goal:** Connect the Telegram bot interface via authenticated HTTP API and extend `docker-compose.yml` with all services.

- [x] Implement `backend/app/bot/bot.py`, `formatting.py`, and `handlers.py` using `aiogram` v3:
  - Auto-registered menu commands (`set_my_commands`): `/start`, `/new`, `/year`, `/api`, `/model`, `/stats`, `/help`, `/about`, plus admin `/sync` (`TELEGRAM_ADMIN_IDS` + `ADMIN_API_KEY`).
  - Live SSE streaming (`/api/v1/chat/stream`), Markdown-to-Telegram-HTML (`<blockquote>` comparison cards for tables, clickable `[Post #ID]` links), dynamic Top-3 popular questions on `/start`, multi-year `/year` inline keyboard, `/api` (transient in-memory BYOK Gemini API key with immediate message deletion & per-chat quota card), `/model` (paginated live Gemini model selector), and 2-column compact source buttons.
- [x] Extend `docker-compose.yml` (4 services: `qdrant`, `backend`, `bot`, `frontend` on `3010:3000`), add `backend/Dockerfile`, `frontend/Dockerfile` (`node:22-slim`), `.github/workflows/ci.yml`, and update `README.md` / `README.fa.md`.

> [!TIP]
> **Phase 5 Verification Checkpoint:** Run `docker compose up --build` and verify both the Web UI and Telegram Bot work simultaneously against Qdrant Server & SQLite (WAL) with zero lock errors and `tg_*` session isolation verified.
