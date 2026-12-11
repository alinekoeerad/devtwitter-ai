# AGENTS.md — DevTwitter RAG Engineering Guide

## 1. Project & Single Source of Truth
DevTwitter AI is a bilingual (Persian/English), multimodal RAG assistant built on the `@DevTwitter` Telegram channel archive (`DevTwitter/devtwitter-data`).

The canonical specifications live strictly in `docs/`:
- `docs/PRD.md` — Product scope, attribution rules, evaluation targets, NFRs
- `docs/ARCHITECTURE.md` — System & RAG pipelines, API contract, observability
- `docs/TECH_STACK.md` — Approved stack, directory layout, env vars, coding rules
- `docs/DATA_SCHEMA.md` — Telegram schema, extractors, `EnrichedPost`, `ChatSession`/`ChatMessage`
- `docs/IMPLEMENTATION_PLAN.md` — Phased execution plan, unit tests, backfill & checkpoints

Do not let documentation drift: keep `docs/*.md` as the canonical specification source of truth and keep `docs/fa/*.md` synchronized whenever `docs/*.md` changes.

## 2. Non-Negotiable Architecture Invariants
- **Qdrant Server Mode & Versioned Collection:** Run `QDRANT_MODE=server` from Phase 1 via `docker-compose.yml` (never `local` in multi-process/Docker). Use collection name `devtwitter_gemini_emb_001`, deterministic point IDs `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")`, and delete all existing points for `message_id` before upserting edited or `is_dirty` posts.
- **SQLite WAL Discipline:** Initialize SQLite with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` on local disk storage only (never NFS/network filesystems). Keep ingestion write transactions short and batched.
- **Server-Side Session Truth & Auth:** Never accept `chat_history` in `POST /api/v1/chat` or `/api/v1/chat/stream`. Load and persist history strictly server-side in `ChatSession` / `ChatMessage` (`MAX_HISTORY_TURNS=8`). Web UI uses unguessable `UUIDv4` `session_id`s; Telegram Bot (`tg_<chat_id>`) requires `X-Bot-Secret` (`BOT_INTERNAL_SECRET`), and public callers are rejected from `tg_*` sessions.
- **Terminology:** Use **Reply Thread** for Telegram replies/corrections (`reply_to_message_id`, `child_reply_ids`, `correction_notes`, parent `is_dirty=True`) and **Post-to-Chunk Hierarchy** for chunking.
- **BM25 & Persian Normalization:** `backend/app/utils/persian.py` must run identically at index and query time: unify `ي/ك` -> `ی/ک`, digits -> ASCII, convert ZWNJ (`\u200c`) to a regular space for BM25 (keeping display `clean_text` untouched), and preserve English technical identifiers (`useEffect`, `--max-old-space-size`). Include the `[Post #ID | Date | Sources...]` contextual header in Dense embeddings and the LLM prompt, but exclude it from BM25 input.
- **Intent Routing & Abstention:** `query_analyzer.py` outputs `intent` (`retrieve` | `history_only` | `chitchat`, defaulting to `retrieve` when uncertain), standalone rewrite, filters, and FA/EN variants in one structured LLM call. Run the Abstention Gate (`JINA_MIN_SCORE` / `COHERE_MIN_SCORE` / LLM `can_answer: bool`) **before** applying `log1p`/percentile `reaction_score` tie-breaking.
- **Streaming Citation State Machine:** Never emit unverified `[Post #ID]` tokens. Buffer in SSE **only** when `[` is followed by a prefix of `Post #` (so `arr[0]` is never delayed), validate against the whitelist (including prior turns' `cited_post_ids` on `history_only` turns), strip/fix invalid IDs, and persist sanitized assistant text to `ChatMessage`.
- **Attribution & Temporal Context:** Credit `@DevTwitter` in the dedicated Web UI `ChannelAttributionCard.tsx` and Telegram `/start` / `/about` only—never repeat source boilerplate in every chat reply. Pass post dates to the generator prompt so older advice is explicitly noted.

## 3. Security & Cost Constraints
- **SSRF Redirect-Hop Guard:** In `web_extractor.py`, set `follow_redirects=False`, allow only `http`/`https` schemes, and validate every `Location` redirect hop against private, loopback, link-local, and cloud metadata IP ranges.
- **Archive & Media Safety:** Enforce Path Traversal (`..`), Zip Bomb (`10MB` uncompressed, max `200` files), and immediate Gemini Files API upload deletion after audio/video extraction.
- **Prompt & Frontend Guards:** Wrap scraped content in untrusted-data delimiters against Indirect Prompt Injection. In `react-markdown`, block arbitrary remote `<img>` tags (allow only `https://media.dvtw.ir/` or disable remote images).
- **Rate Limits & Split Cost Caps:** Enforce `slowapi` (`CHAT_RATE_LIMIT`) on `/api/v1/chat*` and separate daily spend caps (`MAX_DAILY_CHAT_COST_USD` vs. `MAX_DAILY_INGESTION_COST_USD`).

## 4. Coding, Testing & Evaluation Rules
- Strict async I/O (`httpx.AsyncClient`, `aiosqlite`, async Qdrant); check `UrlCache`/`MediaCache` by SHA-256 before external API calls; exponential backoff + jitter on `429`/`5xx`.
- Dynamic discovery: discover yearly JSON files from GitHub and UI year filters from `GET /api/v1/stats` (never hardcode years).
- Write `pytest` unit tests across Phases 1–3 (`test_persian.py`, `test_chunking.py`, `test_security.py`, `test_citation_stream.py` proving `Citation ID Validity == 1.00`).
- Tune thresholds on `backend/eval/golden_dev.json` (~25 questions) and verify on held-out `backend/eval/golden_test.json` (~25–35 questions, including ZWNJ & bilingual pairs) with 95% confidence intervals (`Recall@5 >= 0.85`, `MRR@5 >= 0.70`, `Faithfulness >= 0.90`, `Abstention Accuracy >= 0.90`).

## 5. Execution Order
Execute strictly in order, verifying every checkpoint before advancing:
1. **Phase 1:** Scaffolding, `qdrant` in `docker-compose.yml`, SQLite WAL, `persian.py`, text ingestion (`--dry-run`, `--tiers`), `test_persian` & `test_chunking`.
2. **Phase 2 + Corpus Backfill:** `security.py` (`test_security`), multimodal/web extractors, then backfill 1+ full year (`--tiers text,web,image`) before Phase 3 evaluation.
3. **Phase 3:** Server sessions, `slowapi`, intent routing, calibrated reranking, streaming citation state machine (`test_citation_stream`), and `golden_test.json` eval + TTFT gate.
4. **Phases 4 & 5 (parallelizable after Phase 3):** Next.js 15 RTL Web UI and `aiogram` v3 Telegram Bot (`X-Bot-Secret`) + full Docker Compose verification.
