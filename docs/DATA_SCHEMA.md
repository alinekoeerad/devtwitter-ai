<p align="center">
  <a href="DATA_SCHEMA.md"><img src="https://img.shields.io/badge/English-Active-2563eb?style=for-the-badge" alt="English" /></a>
  <a href="fa/DATA_SCHEMA.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

# Data Schema & Universal Content Extraction Specification

## 1. Source Repository Structure
- **GitHub Repo:** `https://github.com/DevTwitter/devtwitter-data`
- **Raw File Pattern:** `https://raw.githubusercontent.com/DevTwitter/devtwitter-data/refs/heads/main/{YEAR}.json` (Discover available `.json` files dynamically via the GitHub Contents API: `https://api.github.com/repos/DevTwitter/devtwitter-data/contents/`).
- **Media Base URL:** Defined dynamically per JSON file via root field `"media_domain"` (currently `"https://media.dvtw.ir/"`). Full asset URL = `urljoin(media_domain, relative_path)`.
- **Official Channel Logo:** [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg).

---

## 2. Raw Telegram JSON Schema
Each `{YEAR}.json` file has the following structure:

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

---

## 3. Universal Content Extraction Pipeline (All Data Types)
Every record with `type == "message"` (ignore `type == "service"` unless pinned metadata is needed) is processed through modular extractors into a unified `EnrichedPost` document:

| Source Field / Type | Detection Rule | Extraction Strategy & Output |
| :--- | :--- | :--- |
| **Rich Text & Entities** | `text` / `text_entities` | Reconstruct clean Markdown: convert `pre` to fenced code blocks (` ```lang `), `code` to inline `` `code` ``, `text_link` to `[text](href)`, and collect all `link`/`text_link` URLs and `#hashtag` tags into metadata arrays. Produce a Persian-normalized copy (`normalized_text`) for BM25 indexing. |
| **Bidirectional Reply Threads** | `reply_to_message_id != null` | **Child -> Parent:** Resolve parent message snippet from DB and prepend `[Reply to Post #ID: <parent_snippet>]`.<br>**Parent -> Child:** Update parent's `child_reply_ids` and append a brief `correction_notes` summary so queries hitting the original post also surface later corrections. |
| **External Web URLs** | Extracted `http(s)` links (excluding `t.me/DevTwitter`) | **SSRF Guard:** Reject private/loopback/link-local/metadata IPs before fetching.<br>1. **GitHub Repos:** Fetch repo description, topics, and `README.md` via GitHub API.<br>2. **YouTube Links:** Fetch video title, description, and transcript (gracefully log and skip if IP-blocked).<br>3. **Articles / Docs:** Crawl via `httpx` + `trafilatura` (15s timeout, max 20,000 chars cleaned Markdown; gracefully record `status="failed"` on Cloudflare/403/JS-only pages). Cache by normalized URL SHA-256. |
| **Images** | `photo` present OR `mime_type` starts with `image/` | Download from `media_domain + path` (skip tiny/decorative assets below configurable size threshold). Send to Multimodal Vision API (Gemini Flash) with prompt to extract: (1) exact OCR text/code/errors, and (2) detailed technical summary of diagrams, UI, or infographics. |
| **Audio & Voice** | `media_type` in `["voice_message", "audio_file"]` OR `mime_type` starts with `audio/` | Download from `media_domain + file` (up to `MAX_MEDIA_SIZE_MB=50`). Upload via **Gemini Files API** for large files (and delete after processing) to get verbatim Persian/English transcription + key technical takeaways. |
| **Video & Animations** | `media_type` in `["video_file", "animation"]` OR `mime_type` starts with `video/` | Download from `media_domain + file` (cap at `MAX_MEDIA_SIZE_MB=50`). Use **Gemini Files API** (and delete after processing) to transcribe spoken audio and describe visual demonstrations/screencasts. |
| **Documents & Code Files** | `file` present with `mime_type` (`application/pdf`, `text/*`, `application/json`, `.md`, `.py`, `.js`, etc.) | - **PDF:** Extract text via PyMuPDF (`fitz`); if scanned/image-heavy (< 50 chars/page), fall back to Multimodal Vision API.<br>- **Text/Code/Markdown:** Decode UTF-8 directly.<br>- **Archives (`.zip`, `.tar.gz`):** Enforce Path Traversal (`..`) and Zip Bomb checks (strict max uncompressed size: 10MB, max 200 files); list directory tree and extract `README*` / primary config files. |
| **Polls & Structured Data** | `poll`, `location_information`, `contact_information` | Format poll question, options, and vote distribution into readable Markdown text. |
| **Stickers** | `media_type == "sticker"` | Extract `sticker_emoji` as lightweight metadata; skip heavy vision processing unless paired with text. |

---

## 4. Normalized Canonical Schema (Stored in Relational DB & Indexed)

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

---

## 5. Conversational Memory Schema (SQLite)
To support multi-turn follow-up questions across both the Web UI and Telegram Bot:
- **`ChatSession`:** `session_id` (PK, UUID or `tg_<chat_id>`), `channel` (`web` | `telegram`), `active_year_filter` (`int | None`), `created_at`, `updated_at`.
- **`ChatMessage`:** `id` (PK), `session_id` (FK), `role` (`user` | `assistant`), `content` (`text`), `cited_post_ids` (`JSON list[int]`), `created_at`.
