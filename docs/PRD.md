<p align="center">
  <a href="PRD.md"><img src="https://img.shields.io/badge/English-Active-2563eb?style=for-the-badge" alt="English" /></a>
  <a href="fa/PRD.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

# Product Requirements Document (PRD): DevTwitter RAG Knowledge Assistant

## 1. Project Overview
DevTwitter RAG is an intelligent, multimodal Retrieval-Augmented Generation (RAG) system built on top of the public archive of the Persian software engineering Telegram channel **"DevTwitter | توییت برنامه نویسی"** (`@DevTwitter`).

The channel's yearly chat exports are published as JSON files in the GitHub repository [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data), with media assets hosted under `https://media.dvtw.ir/`.

The goal is to transform years of unstructured channel posts—including Persian/English text, code snippets, reply threads, external web articles, GitHub repositories, images, voice/video notes, documents, and polls—into a searchable, conversational knowledge base accessible via both a **Modern RTL Web Application** and a **Telegram Bot**.

---

## 2. Channel Branding & Attribution
- **Official Channel Logo:** Stored in [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg) (and mirrored to `frontend/public/images/devtwitter-logo.jpg` for the web app).
- **Dedicated Attribution Section (Required):**
  - **Web Application:** Include a dedicated, visible **Channel Attribution / About** section (e.g., in the sidebar/footer) displaying the official DevTwitter logo, channel name (`DevTwitter | توییت برنامه نویسی`), and direct links to the Telegram channel (`https://t.me/DevTwitter`) and open-source data repository (`https://github.com/DevTwitter/devtwitter-data`).
  - **Telegram Bot:** Credit `@DevTwitter` and `DevTwitter/devtwitter-data` cleanly in the `/start` and `/about` responses.
- **No Repetitive Per-Message Boilerplate:** Chat responses MUST NOT repeat generic boilerplate about where the knowledge base comes from in every single reply. Responses should remain natural, direct, and concise; Source Cards and inline `[Post #ID]` citations are used only to cite the specific retrieved posts relevant to the user's question.

---

## 3. Target Audience & Core Use Cases
1. **Tool & Resource Discovery:** Users ask *"What tools or libraries were introduced in DevTwitter for Postgres monitoring or Docker deployment?"* and receive curated answers with direct links to the original Telegram posts and external resources.
2. **Deep Context Synthesis:** Users ask questions whose answers live inside an attached screenshot, PDF, voice note, or linked blog post/GitHub repo rather than just the short Telegram caption.
3. **Temporal & Yearly Filtering:** Users query trends or releases within a specific timeframe (e.g., *"Summarize the major JavaScript/Node.js updates shared in 2025"*).
4. **Thread & Correction Tracking:** When a channel post has follow-up replies (`reply_to_message_id`) adding context or corrections, the system surfaces the complete thread context bidirectionally (both parent-to-child and child-to-parent).
5. **Bilingual & Technical Precision:** Seamless handling of Persian queries, Finglish transliterations, and exact English technical identifiers (library names, CLI flags, error codes).
6. **Multi-Turn Follow-Up Conversations:** Users can ask natural follow-up questions (e.g., *"کدش رو به TypeScript بنویس"* or *"توضیح بیشتری در مورد ابزار دوم بده"*) with conversational memory resolving references accurately.

---

## 4. Functional Requirements

### 4.1 Data Ingestion & Universal Context Extraction
- **Automated GitHub Sync:** Fetch yearly JSON files (e.g., `2020.json` through `2026.json+`) dynamically from `DevTwitter/devtwitter-data`. Support both full initial indexing and incremental updates (detecting file SHA changes and new/edited `message.id` entries).
- **Universal Attachment & Link Processing:** Extract and index semantic content from all Telegram message payload types:
  - Rich text & formatted code blocks (`text` / `text_entities`), with deterministic Persian text normalization (`ي/ك` -> `ی/ک`, ZWNJ handling, numeral normalization).
  - Bidirectional reply chains (`reply_to_message_id` and `child_reply_ids` / `correction_notes`) and forwarded attributions (`forwarded_from`).
  - External URLs (articles, documentation, GitHub repos, YouTube videos).
  - Images (`photo`, image files) via Multimodal Vision/OCR.
  - Audio & Voice messages (`voice_message`, `audio_file`) via speech transcription & summarization.
  - Video & Animations (`video_file`, `animation`) via multimodal frame/audio analysis (using Gemini Files API for large media).
  - Documents & Archives (PDF, Markdown, Code, TXT, ZIP) via text/structure extraction.
  - Interactive elements (`poll` questions, options, vote counts, and `reactions`).

### 4.2 RAG Engine & Retrieval Quality
- **Conversational Query Contextualization:** Rewrite follow-up questions using recent `chat_history` into standalone queries before retrieval.
- **Hybrid Search:** Combine dense semantic embeddings with sparse lexical/keyword search (BM25 on normalized Persian + English text) to handle both conceptual Persian questions and exact English package/API names.
- **Metadata Filtering:** Filter retrieval by `year`, `date_range`, `media_types`, `hashtags`, and `has_links`.
- **Reranking & Signal Blending:** Re-score top retrieved candidates with a multilingual cross-encoder, apply lightweight `reaction_score` boosting, and deduplicate chunks per post before passing context to the generator LLM.
- **Abstention Gate:** When the top reranker score falls below a configurable confidence threshold (`RERANK_MIN_SCORE`), the assistant must gracefully abstain (e.g., *"در آرشیو کانال دو توییتر اطلاعات معتبری در این مورد پیدا نشد."*) rather than hallucinating.
- **Verifiable Citations:** Every factual claim in the generated answer must map to verifiable source metadata (`message_id`, `date`, `telegram_url`, `external_urls`, and `content_source_type`), validated post-generation against retrieved candidate IDs.

### 4.3 User Interfaces (Dual-Channel)
- **Web Application (Primary UI):**
  - Full Persian RTL layout with automatic LTR (`dir="auto"`) rendering for English text and syntax-highlighted code blocks.
  - Dedicated **Channel Attribution Card** featuring the DevTwitter logo and channel/repo links.
  - Real-time streaming chat responses (SSE) with multi-turn session history.
  - Sidebar/toolbar filters (`Year`, `Content Type`: Text/Image/Web/File/Audio/Video).
  - Interactive Source Cards below each answer displaying post date, snippet, badges for extracted media/links, and one-click links to `https://t.me/DevTwitter/<id>` and external URLs.
- **Telegram Bot:**
  - Connects to the FastAPI Core Backend over HTTP (`BACKEND_API_URL`) rather than accessing local DB/vector files directly.
  - Supports natural language Q&A with per-chat conversational memory, `/start`, `/about`, `/year <YYYY>` filtering, `/stats`, `/sync` (admin-only trigger), and inline keyboard buttons linking directly to cited channel messages.

---

## 5. Evaluation & Quality Bar
To prevent blind tuning of chunking, RRF weights, or reranking thresholds, the project maintains a **Golden Evaluation Dataset** (`backend/eval/golden_dataset.json`) of 30–50 curated real-world questions covering text, screenshots/OCR, external articles, voice/video, polls, reply corrections, and out-of-domain abstention cases.
- **Target Retrieval Metrics:** `Recall@5 >= 0.85`, `MRR@5 >= 0.70`
- **Target Generation Metrics:** `Citation Accuracy == 1.00` (zero fabricated `[Post #ID]` references), high `Faithfulness` to retrieved context, and accurate abstention on out-of-archive queries.

---

## 6. Non-Functional Requirements
- **Cloud-First API Architecture:** All LLM, Multimodal (Vision/Audio/Video), Embedding, and Reranking calls operate via cloud APIs (configurable via `.env`, defaulting to Google Gemini API for unified multimodal capabilities).
- **Idempotency & Cost Control:** Extracted media descriptions, transcriptions, and scraped web pages MUST be persisted in a relational cache (SQLite with `WAL` mode) keyed by `message_id` / `raw_hash` / `url_hash` so re-indexing or re-embedding never re-triggers expensive multimodal or web-scraping API calls. Ingestion supports `--dry-run` cost/volume estimation and configurable daily API cost caps.
- **Fault Tolerance & Rate Limiting:** Dead links, 403/404 web pages, corrupted files, or 429 rate-limited external APIs must use exponential backoff + jitter, log structured warnings, and fall back gracefully without halting the ingestion pipeline.
- **Security:** Enforce SSRF protection (blocking private/loopback/metadata IP ranges) on external URL crawling, Zip Bomb / Path Traversal limits on archive extraction, and prompt-injection isolation for untrusted scraped web/README content.
