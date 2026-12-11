<p align="center">
  <a href="PRD.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="fa/PRD.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../README.md">🏠 README</a> ·
  <strong>📋 PRD</strong> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

# Product Requirements Document (PRD): DevTwitter RAG Knowledge Assistant

## 1. Project Overview
DevTwitter RAG is an intelligent, multimodal Retrieval-Augmented Generation (RAG) system built on top of the public archive of the Persian software engineering Telegram channel **"DevTwitter | توییت برنامه نویسی"** (`@DevTwitter`).

Yearly chat exports are published as JSON files in [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data), with media assets hosted under `https://media.dvtw.ir/`. The goal is to transform years of unstructured channel posts into a searchable, conversational knowledge base accessible via both a **Modern RTL Web Application** and a **Telegram Bot**.

---

## 2. Channel Branding & Attribution
- **Official Channel Logo:** [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg) (mirrored to `frontend/public/images/devtwitter-logo.jpg`).

> [!IMPORTANT]
> **Attribution Design Rule:**
> - **Dedicated Section:** The Web UI features a dedicated **Channel Attribution Card** (sidebar/footer) with the official DevTwitter logo and links to `https://t.me/DevTwitter` and `https://github.com/DevTwitter/devtwitter-data`. The Telegram Bot credits `@DevTwitter` in `/start` and `/about`.
> - **No Repetitive Per-Message Boilerplate:** Chat replies MUST NOT repeat generic boilerplate explaining where the archive comes from in every single message. Replies stay natural and concise, showing Source Cards / `[Post #ID]` citations only when referencing specific posts.

---

## 3. Target Audience & Core Use Cases

| Use Case | User Need & Expected Behavior |
| :--- | :--- |
| **Tool & Resource Discovery** | Ask *"What tools were introduced for Postgres monitoring or Docker?"* -> Curated Persian answer + direct links to `t.me/DevTwitter/<id>` and external repos. |
| **Deep Context Synthesis** | Answer questions whose details live inside attached screenshots (OCR), PDFs, voice notes, videos, or linked blog posts / GitHub READMEs. |
| **Temporal & Yearly Filtering** | Query trends within a specific timeframe (e.g., *"Summarize major JS/Node.js updates shared in 2025"*). |
| **Bidirectional Thread Tracking** | Surface both parent context and follow-up correction replies (`reply_to_message_id` & `child_reply_ids`). |
| **Bilingual Technical Precision** | Seamless handling of Persian queries, Finglish transliterations, and exact English identifiers (libraries, CLI flags, error codes). |
| **Multi-Turn Conversations** | Support natural follow-up questions (*"کدش رو به TypeScript بنویس"*) using `chat_history` contextualization. |

---

## 4. Functional Requirements

### 4.1 Data Ingestion & Universal Context Extraction
- **Automated GitHub Sync:** Dynamically discover and fetch yearly JSON files (`2020.json`–`2026.json+`) from `DevTwitter/devtwitter-data` with SHA diffing and incremental message updates.
- **Universal Attachment & Link Processing:** Extract and normalize:
  - Rich text & code blocks (`text` / `text_entities`) with deterministic Persian normalization (`utils/persian.py`).
  - Bidirectional reply chains (`reply_to_message_id`, `child_reply_ids`, `correction_notes`) and `forwarded_from`.
  - External URLs (articles via `trafilatura`, GitHub READMEs, YouTube transcripts).
  - Images (`photo`, `image/*`) via Multimodal Vision/OCR.
  - Audio & Voice (`voice_message`, `audio_file`) and Video/Animations (`video_file`, `animation`) via Gemini Files API.
  - Documents & Archives (PDF via PyMuPDF + Vision fallback, UTF-8 code/text, safe `.zip`/`.tar.gz` inspection).
  - Interactive elements (`poll` results and `reactions`).

### 4.2 RAG Engine & Retrieval Quality
- **Conversational Query Contextualization:** Rewrite follow-up questions using `chat_history` into standalone queries before retrieval.
- **Hybrid Search + Reranking:** Dense (`gemini-embedding-001`) + Sparse (`Qdrant/bm25` over Persian-normalized text) via RRF, metadata filtering (`year`, `content_types`, `hashtags`), multilingual cross-encoder reranking, and lightweight `reaction_score` boosting.
- **Abstention Gate:** Gracefully abstain in Persian when top reranker score falls below `RERANK_MIN_SCORE` instead of hallucinating.
- **Verifiable Citations:** Every `[Post #ID]` marker is verified against retrieved candidates before finalizing Source Cards and Telegram inline buttons.

### 4.3 Dual-Channel User Interfaces
- **Web Application (Primary UI):** Full Persian RTL layout (`dir="rtl"`), per-block `dir="auto"` syntax-highlighted code, SSE streaming, Year/Content-Type filters, interactive Source Cards, and `ChannelAttributionCard.tsx`.
- **Telegram Bot:** `aiogram` v3 connected to FastAPI over HTTP (`BACKEND_API_URL`), per-chat memory, `/start`, `/about`, `/year <YYYY>`, `/stats`, `/sync` (admin), and inline citation URL buttons.

---

## 5. Evaluation & Quality Bar

> [!TIP]
> Maintain a curated **Golden Evaluation Dataset** (`backend/eval/golden_dataset.json`, 30–50 questions) covering text, OCR, web links, audio/video, follow-ups, and out-of-archive abstention cases before tuning retrieval or prompts.

| Metric | Target | Scope |
| :--- | :--- | :--- |
| `Recall@5` | `>= 0.85` | Hybrid RRF + Reranker retrieval across golden queries |
| `MRR@5` | `>= 0.70` | Ranking precision of the primary relevant post |
| `Citation Accuracy` | `1.00` | Zero fabricated `[Post #ID]` markers (whitelist verified) |
| `Abstention Accuracy` | `>= 0.90` | Correct refusal on out-of-archive questions |

---

## 6. Non-Functional Requirements

> [!CAUTION]
> **Security, Cost & Concurrency Guardrails:**
> - **Idempotency:** Cache all URLs and media extractions in SQLite (`WAL` mode) by SHA-256 hash; support `--dry-run` and `MAX_DAILY_API_COST_USD`.
> - **Fault Tolerance:** Exponential backoff + jitter on `429`/`5xx`; log `status="failed"` on dead/403 links without halting ingestion.
> - **Security:** Enforce SSRF IP-range blocklists, Zip Bomb/Path Traversal limits, and Indirect Prompt Injection delimiters.
