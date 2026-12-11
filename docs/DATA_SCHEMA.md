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

## 2. Universal Ingestion & Caching Pipeline

```mermaid
flowchart LR
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef check fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef ext fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef out fill:#065f46,stroke:#34d399,color:#ecfdf5

    GH["GitHub {YEAR}.json (SHA & ID diff)"]:::src --> HASH{"raw_hash changed?"}:::check
    HASH -->|"No"| SKIP["Skip (Idempotent)"]:::out
    HASH -->|"Yes"| B1["Rich Text + Persian Normalizer"]:::ext
    HASH -->|"Yes"| B2["Web/GitHub/YouTube + SSRF Guard -> UrlCache"]:::ext
    HASH -->|"Yes"| B3["Image/Audio/Video/PDF/ZIP + Files API -> MediaCache"]:::ext
    HASH -->|"Yes"| B4["Bidirectional Replies & Polls"]:::ext
    B1 & B2 & B3 & B4 --> CHUNK["Parent-Child Semantic Chunking + Header Prefix"]:::ext
    CHUNK --> VEC["Dense (gemini-embedding-001) + Sparse (BM25)"]:::ext
    VEC --> QD["Upsert to Qdrant + Save Posts in SQLite"]:::out
```

> [!WARNING]
> **Security & Resource Cleanup Rules:**
> - **SSRF Guard:** Reject private, loopback, link-local, and cloud metadata IP ranges before fetching external URLs.
> - **Archive Safety:** Enforce Path Traversal (`..`) checks, max uncompressed size (`10MB`), and max file count (`200`) on `.zip` / `.tar.gz`.
> - **Gemini Files API Cleanup:** Always delete temporary audio/video uploads from Gemini Files API immediately after extraction.

---

## 3. Raw Telegram JSON Schema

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

## 4. Universal Content Extractors (All Data Types)
Every record with `type == "message"` is processed into a unified `EnrichedPost` document:

| Source Field / Type | Detection Rule | Extraction Strategy & Output |
| :--- | :--- | :--- |
| **Rich Text & Entities** | `text` / `text_entities` | Reconstruct clean Markdown (`pre`, `code`, `text_link`), collect URLs and `#hashtags`, and produce `normalized_text` via `utils/persian.py` for BM25. |
| **Bidirectional Reply Threads** | `reply_to_message_id != null` | **Child -> Parent:** Prepend `[Reply to Post #ID: <parent_snippet>]`.<br>**Parent -> Child:** Update parent's `child_reply_ids` and append `correction_notes`. |
| **External Web URLs** | `http(s)` links (excl. `t.me/DevTwitter`) | SSRF guard -> GitHub API (`README.md` + metadata), YouTube transcript (graceful skip on IP block), or `httpx` + `trafilatura` (15s timeout, max 20k chars, cached by URL SHA-256). |
| **Images** | `photo` or `image/*` | Download from `media_domain + path` (skip tiny decorative assets). Gemini Flash Vision OCR (exact text/code/errors) + technical summary. |
| **Audio & Voice** | `voice_message`, `audio_file`, `audio/*` | Download up to `MAX_MEDIA_SIZE_MB=50`. Upload via Gemini Files API (delete after extraction) for verbatim FA/EN transcription + takeaways. |
| **Video & Animations** | `video_file`, `animation`, `video/*` | Download up to `MAX_MEDIA_SIZE_MB=50`. Gemini Files API (delete after extraction) for spoken transcript + visual demo/screencast summary. |
| **Documents & Archives** | `file` (`application/pdf`, `text/*`, `.zip`, etc.) | PDF via PyMuPDF (`fitz`) with Vision fallback if `< 50` chars/page; UTF-8 decode for code/text; safe `.zip`/`.tar.gz` inspection (`README*` & config files). |
| **Polls & Stickers** | `poll`, `sticker` | Format poll question, options, and votes into Markdown; extract `sticker_emoji` as lightweight metadata. |

---

## 5. Normalized Canonical Schema (`EnrichedPost`)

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
    reaction_score: int              # Sum of reaction counts (ranking boost signal)

    # Extracted Text Layers
    clean_text: str                  # Reconstructed Telegram message Markdown
    normalized_text: str             # Persian-normalized text for BM25 indexing
    reply_context: str | None        # Summary of parent message if reply
    correction_notes: list[str] = [] # Brief summaries of child correction replies
    media_extractions: list[dict]    # [{type, filename, ocr_or_transcript, summary}]
    web_extractions: list[dict]      # [{url, title, extracted_markdown, status}]
    poll_text: str | None

    # Tracking & Caching
    raw_hash: str                    # SHA256 of raw message JSON to detect edits
    updated_at: datetime
```

</details>

---

## 6. Conversational Memory Schema (SQLite)

| Table | Columns | Purpose |
| :--- | :--- | :--- |
| **`ChatSession`** | `session_id` (PK, UUID or `tg_<chat_id>`), `channel` (`web` \| `telegram`), `active_year_filter`, `created_at`, `updated_at` | Tracks multi-turn user sessions and active filters |
| **`ChatMessage`** | `id` (PK), `session_id` (FK), `role` (`user` \| `assistant`), `content`, `cited_post_ids` (`JSON list[int]`), `created_at` | Stores conversation turns for query contextualization |
