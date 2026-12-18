<p align="center">
  <a href="DATA_SCHEMA.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="fa/DATA_SCHEMA.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../README.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <strong>🗄️ Data Schema</strong> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

# Data Schema & Universal Content Extraction Specification

## 1. Source Repository Structure

- **GitHub Repo:** `https://github.com/DevTwitter/devtwitter-data`
- **Raw File Pattern:** `https://raw.githubusercontent.com/DevTwitter/devtwitter-data/refs/heads/main/{YEAR}.json` (discovered dynamically via `https://api.github.com/repos/DevTwitter/devtwitter-data/contents/`).
- **Media Base URL:** Read dynamically per JSON file via `"media_domain"` (`https://media.dvtw.ir/`). Full asset URL = `urljoin(media_domain, relative_path)`.
- **Official Channel Logo:** [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg).

---

## 2. Universal Ingestion, Offline GPU Backfill & Caching Pipeline

Ingestion (`scripts/run_sync.py`) supports `--dry-run` (reporting full media inventory: item counts, total MB per media type, **filtered vs. actionable counts**, and estimated API cost), `--years`, `--tiers` (e.g., `--tiers text,web` for zero-cost backfill, plus `image`, `audio`, `video`, and `file`), `--limit`, `--verify-query`, `--web-concurrency`, and `--reindex` (re-chunk & re-upsert Qdrant while keeping cached extractions).

```mermaid
flowchart LR
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef check fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef ext fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef out fill:#065f46,stroke:#34d399,color:#ecfdf5

    GH["GitHub {YEAR}.json (SHA & ID diff)"]:::src --> HASH{"raw_hash changed OR is_dirty?"}:::check
    HASH -->|"No"| SKIP["Skip (Idempotent)"]:::out
    HASH -->|"Yes"| B1["Rich Text + Persian Normalizer (ZWNJ->space for BM25)"]:::ext
    HASH -->|"Yes"| B2["Web/GitHub/YouTube + SSRF Hop Guard -> UrlCache"]:::ext
    HASH -->|"Yes"| B3["Smart Media Filter + Online API / Offline GPU MediaCache"]:::ext
    HASH -->|"Yes"| B4["Reply Thread (Mark Parent is_dirty=True) & Polls"]:::ext
    B1 & B2 & B3 & B4 --> CHUNK["Post-to-Chunk Hierarchy + Contextual Header"]:::ext
    CHUNK --> VEC["Local fastembed Dense (passage_embed, E5-Large) + BM25 (no Header)"]:::ext
    VEC --> DEL["Delete Stale Qdrant Points by message_id"]:::ext
    DEL --> QD["Upsert uuid5 Points to devtwitter_multilingual_e5_large + Batched SQLite Commit"]:::out
```

> [!WARNING]
> **Security, Concurrency & Resource Cleanup Rules:**
>
> - **SSRF Redirect-Hop Guard:** Fetch with `follow_redirects=False`, allow only `http`/`https` schemes, and manually validate every `Location` redirect hop against private, loopback, link-local, and cloud metadata IP ranges.
> - **Archive Safety:** Enforce Path Traversal (`..`) checks, max uncompressed size (`10MB`), and max file count (`200`) on `.zip` / `.tar.gz`.
> - **Gemini Files API Cleanup:** When raw video/audio upload is explicitly enabled, delete temporary uploads from Gemini Files API immediately after extraction.
> - **SQLite WAL Discipline:** Keep ingestion write transactions short and batched to avoid `busy_timeout` contention with live chat; SQLite WAL requires local disk storage (never NFS/network filesystems).

---

## 3. Offline GPU & Full-Archive Colab Backfill (`media_cache_io.py`, `colab_full_backfill.ipynb` & `colab_offline_media_gpu.ipynb`)

To backfill the full archive without exhausting free-tier API quotas:

0. **Zero-Cost Full 6-Year Text/Web Backfill (`notebooks/colab_full_backfill.ipynb`):** Runs `--tiers text,web` year-by-year (`2020–2025`, **10,050 posts** & **4,298 web articles** -> **14,040 Qdrant points**) on Colab T4 GPU (`fastembed-gpu`) with per-year Google Drive auto-checkpointing and resume, then restores locally via `backend/scripts/restore_from_colab.py`.
1. **Export Pending Manifest:** `python -m scripts.media_cache_io --export-pending media_manifest.jsonl` scans yearly GitHub JSONs (optionally filtered by `--years`), applies smart pre-filters, and exports media items whose `content_hash` is not yet in SQLite `media_cache`. Each JSONL line contains:

   ```json
   {"message_id": 8255, "media_url": "https://media.dvtw.ir/photos/...", "media_path": "photos/...", "media_type": "photo", "content_hash": "sha256...", "caption_length": 42}
   ```

2. **Offline GPU Processing (Kaggle / Colab):** `scripts/offline_media_worker.py` (wrapped by `notebooks/colab_offline_media_gpu.ipynb`) reads `media_manifest.jsonl` and runs `faster-whisper` (`large-v3-turbo`) on voice/audio + `ffmpeg`-extracted video soundtracks, and `Qwen2.5-VL-7B-Instruct` (4-bit) on images (`photo`/`image`; video keyframe sampling `fps=1/10 -vframes 3` runs in online `media_extractor.py`), writing `media_cache.jsonl` (including `"message_id"`, required by `--import-cache` to update `posts.media_extractions` and set `is_dirty=True`):

   ```json
   {"message_id": 8255, "content_hash": "sha256...", "media_path": "photos/...", "media_type": "photo", "ocr_or_transcript": "...", "summary": "...", "status": "ok", "error_reason": null}
   ```

3. **Import Cache & Mark Dirty:** `python -m scripts.media_cache_io --import-cache media_cache.jsonl` validates records, idempotently upserts them into SQLite `media_cache`, and sets `is_dirty=True` on affected `posts` so `run_sync.py` re-chunks and re-indexes them locally at zero API cost.

---

## 4. Raw Telegram JSON Schema

<details>
<summary><strong>Click to expand Raw {YEAR}.json Message Structure</strong></summary>

```json
{
  "name": "DevTwitter | توییت برنامه نویسی",
  "media_domain": "https://media.dvtw.ir/",
  "messages": [
    {
      "id": 8250,
      "type": "message",
      "date": "2025-01-01T11:11:27",
      "date_unixtime": "1735717287",
      "edited": "2025-01-01T11:15:00",
      "from": "DevTwitter | توییت برنامه نویسی",
      "from_id": "channel1377200663",
      "reply_to_message_id": 8245,
      "forwarded_from": "Optional Source Name",
      "text": [
        "Plain string ",
        { "type": "link", "text": "https://example.com" },
        { "type": "text_link", "text": "Anchor", "href": "https://example.com" },
        { "type": "pre", "text": "console.log('hi')", "language": "js" }
      ],
      "text_entities": [ ... ],
      "photo": "photos/photo_123@01-01-2025_11-11-27.jpg",
      "file": "files/doc_456.pdf",
      "media_type": "video_file | voice_message | audio_file | animation | sticker",
      "mime_type": "application/pdf | video/mp4 | audio/ogg | ...",
      "file_name": "original_name.pdf",
      "poll": {
        "question": "Poll title",
        "closed": true,
        "total_voters": 420,
        "answers": [{ "text": "Option A", "voters": 300 }]
      },
      "reactions": [{ "emoji": "🔥", "count": 45 }]
    }
  ]
}
```

</details>

---

## 5. Universal Content Extractors & Smart Media Filtering

Every record with `type == "message"` is processed into a unified `EnrichedPost` document:

| Source Field / Type | Detection Rule | Extraction Strategy & Output |
| :--- | :--- | :--- |
| **Rich Text & Entities** | `text` / `text_entities` | Reconstruct display Markdown (`clean_text`), collect URLs and `#hashtags`, and produce BM25-ready `normalized_text` via `utils/persian.py` (ZWNJ -> space, Arabic/Persian letter & digit unification, preserving English identifiers like `useEffect` and `--max-old-space-size`). |
| **Reply Threads** | `reply_to_message_id != null` | **Child -> Parent:** Prepend `[Reply to Post #ID: <parent_snippet>]`.<br>**Parent -> Child:** Update parent's `child_reply_ids`, append `correction_notes`, and set `is_dirty=True` on the parent post in SQLite so it re-indexes even when its `raw_hash` is unchanged. |
| **External Web URLs** | `http(s)` links (excl. `t.me/DevTwitter`) | `follow_redirects=False` + per-hop SSRF validation (`http`/`https` only) -> GitHub API (`README.md` + metadata), YouTube transcript (graceful skip on IP block), or `httpx` + `trafilatura` (15s timeout, max 20k chars, cached by URL SHA-256). |
| **Images** | `photo` or `image/*` | **Smart Filter:** Prioritize images with short captions (`<= IMAGE_OCR_MAX_CAPTION_CHARS`) or no external article links; skip tiny decorative assets (`< 3KB`) and long-caption news banners (`SKIP_BANNER_IMAGES_WITH_LINKS=true`). Extract OCR + technical summary via offline `MediaCache` or Gemini Flash Vision. |
| **Audio & Voice** | `voice_message`, `audio_file`, `audio/*` | Download up to `MAX_MEDIA_SIZE_MB=50` (gated by `--tiers`). Transcribe via offline `faster-whisper` (`MediaCache`) or ongoing Groq Whisper (`whisper-large-v3-turbo`) / Gemini Flash. |
| **Video & Animations** | `video_file`, `animation`, `video/*` | **Smart Filter:** Skip `animation` (GIFs) by default (`SKIP_ANIMATIONS=true`). For `video_file`, default to `VIDEO_EXTRACT_MODE=audio_keyframes` (`ffmpeg` audio track transcription + 2–3 sampled keyframes) rather than raw 50MB API upload unless explicitly enabled. |
| **Documents & Archives** | `file` (`application/pdf`, `text/*`, `.zip`, etc.) | PDF via PyMuPDF (`pymupdf`) with Vision fallback if `< 50` chars/page; UTF-8 decode for code/text; safe `.zip`/`.tar.gz` inspection (`README*` & config files). |
| **Polls & Stickers** | `poll`, `sticker` | Format poll question, options, and votes into Markdown; skip heavy processing on `sticker`, keeping `sticker_emoji` as lightweight metadata. |

---

## 6. Normalized Canonical Schema (`EnrichedPost`) & Qdrant Identity

- **Qdrant Collection Name:** Embeds the embedding model version (`QDRANT_COLLECTION_NAME=devtwitter_multilingual_e5_large`) so model upgrades trigger clean re-indexing.
- **Deterministic Point IDs & Stale Cleanup:** Point IDs use `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")`. Before upserting chunks for an edited or `is_dirty` post (or on post deletion), delete all existing Qdrant points matching `message_id`.

<details>
<summary><strong>Click to expand EnrichedPost Pydantic v2 Model</strong></summary>

```python
class EnrichedPost(BaseModel):
    message_id: int                  # Primary key (e.g., 8250)
    year: int                        # Derived from date (e.g., 2025)
    date_iso: str                    # "2025-01-01T11:11:27"
    date_unixtime: int               # 1735717287
    telegram_url: str                # "https://t.me/DevTwitter/8250"
    reply_to_message_id: int | None
    child_reply_ids: list[int] = []  # Follow-up replies/corrections pointing here
    forwarded_from: str | None
    hashtags: list[str]
    external_urls: list[str]
    content_types: list[str]         # e.g., ["text", "link", "photo", "pdf", "poll"]
    reaction_score: int              # Raw reaction sum (normalized via log1p at rank time)

    # Extracted Text Layers
    clean_text: str                  # Reconstructed display Markdown (preserves ZWNJ)
    normalized_text: str             # BM25-ready text (ZWNJ -> space, no contextual header)
    reply_context: str | None        # Summary of parent message if reply
    correction_notes: list[str] = [] # Brief summaries of child correction replies
    media_extractions: list[dict]    # [{type, filename, ocr_or_transcript, summary, status}]
    web_extractions: list[dict]      # [{url, title, extracted_markdown, status}]
    poll_text: str | None

    # Tracking & Caching
    raw_hash: str                    # SHA256 of raw message JSON to detect edits
    is_dirty: bool = False           # Set True when child reply or MediaCache import updates post
    updated_at: datetime
```

</details>

---

## 7. Conversational & Persistent Schema (SQLite — Server-Side Single Source of Truth)

Conversation history is loaded and persisted **strictly server-side** in SQLite (`MAX_HISTORY_TURNS=8` sliding window; tables: `posts` including `extraction_status`, `url_cache`, `media_cache`, `sync_state`, `chat_sessions`, `chat_messages` with `ON DELETE CASCADE`, and `daily_quotas`); public requests never supply `chat_history`.

| Table (Model) | Columns | Purpose |
| :--- | :--- | :--- |
| **`chat_sessions`** (`ChatSession`) | `session_id` (PK: `UUIDv4` for Web UI, `tg_<chat_id>` protected by `X-Bot-Secret` for Telegram), `channel` (`web` \| `telegram`), `active_year_filter`, `created_at`, `updated_at` | Isolates Web and Telegram sessions; blocks public access to `tg_*` IDs |
| **`chat_messages`** (`ChatMessage`) | `id` (PK), `session_id` (FK `ON DELETE CASCADE`), `role` (`user` \| `assistant`), `content` (**sanitized** post-citation-check text), `cited_post_ids` (`JSON list[int]`), `created_at` | Stores verified turns for follow-up whitelisting and contextualization |
| **`daily_quotas`** (`DailyQuota`) | `quota_key` (PK: SHA-256 of client IP or `tg_<chat_id>` + UTC `YYYY-MM-DD`), `used_count`, `updated_at` | Enforces `DEFAULT_DAILY_FREE_QUOTA` server-side per IP (Web) or per chat (Telegram), bypassed by `X-Admin-Key` or transient BYOK `X-Gemini-Api-Key` |
