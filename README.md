<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="README.fa.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<div align="center">
  <img src="docs/assets/devtwitter-logo.jpg" alt="DevTwitter Logo" width="130" />
  <h1>DevTwitter AI</h1>
  <p><strong>Multimodal, Bilingual (Persian/English) RAG Knowledge Assistant for the @DevTwitter Archive</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11+-0284c7?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/FastAPI-Async-0ea5e9?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Qdrant-Hybrid%20Search-1e293b?style=for-the-badge" alt="Qdrant" />
    <img src="https://img.shields.io/badge/fastembed-E5--Large-0369a1?style=for-the-badge" alt="fastembed" />
    <img src="https://img.shields.io/badge/Next.js-15%20RTL-0f172a?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js" />
    <img src="https://img.shields.io/badge/aiogram-v3%20Bot-0284c7?style=for-the-badge&logo=telegram&logoColor=white" alt="aiogram" />
    <img src="https://img.shields.io/badge/Docker-Ready-1e293b?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
  </p>
</div>

> [!NOTE]
> Powered by the public archive of **"DevTwitter | توییت برنامه نویسی"** ([@DevTwitter](https://t.me/DevTwitter)) published at [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data). Attribution is presented in dedicated UI & bot sections rather than repeated in every chat reply.

---

## Core Capabilities

| Capability | Description |
| :--- | :--- |
| **Zero-Cost Local Embeddings** | Computes Dense vectors locally on CPU via `fastembed` (`intfloat/multilingual-e5-large`, `passage_embed` / `query_embed`) alongside `Qdrant/bm25` sparse vectors—zero embedding API cost or TPM limits. |
| **Smart Media & Offline GPU Backfill** | Skips GIFs/stickers by default, prioritizes short-caption OCR, extracts video via `ffmpeg` audio + keyframes, and bridges free Kaggle/Colab GPUs (`faster-whisper` + `Qwen2.5-VL-7B`) via `media_cache_io.py`. |
| **Bilingual Hybrid Search & Intent Routing** | Single-call provider-agnostic LLM (`gemini-2.5-flash` + `gemini-3.5-flash-lite` with `404` fallback, or Groq/OpenRouter `:free`) for `retrieve` \| `history_only` \| `chitchat` routing, concurrent Dense+BM25 encoding, RRF fusion, and calibrated Cross-Encoder Reranking. |
| **Reply Threads, Quota & Server Sessions** | Links `reply_to_message_id` and `child_reply_ids` / `is_dirty` bidirectionally; persists multi-turn sessions strictly server-side (`UUIDv4` for Web, `X-Bot-Secret` for Telegram) with `slowapi` rate limiting, per-IP daily quota (`DailyQuotaModel`), and transient BYOK (`X-Gemini-Api-Key`). |
| **Verified Streaming & Dual-Channel UI** | Streaming Citation State Machine prevents unverified `[Post #ID]` leaks; serves a Next.js 15 Persian RTL Web App (port `3010:3000`, theme-matched Dark/Light logos, dynamic multi-year `FilterBar`, live popular questions, `<img>` guard) and an `aiogram` v3 Telegram Bot (live SSE streaming, HTML `<blockquote>` tables, dynamic `/start` popular questions, multi-year `/year`, `/api` transient BYOK + quota, `/model` live selector, `/new`). |

---

## High-Level Pipeline Overview

```mermaid
flowchart LR
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef proc fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef store fill:#1e293b,stroke:#0ea5e9,color:#f8fafc
    classDef ui fill:#0369a1,stroke:#7dd3fc,color:#ffffff

    GH["GitHub JSON, Media CDN & Offline GPU"]:::src --> ING["Smart Extractors + SSRF Guard + Local E5/BM25"]:::proc
    ING --> CACHE["SQLite (WAL) + Qdrant Server (devtwitter_multilingual_e5_large)"]:::store
    CACHE --> RAG["Intent Router + Hybrid RRF + Rerank Gate + Citation Stream Guard"]:::proc
    RAG --> WEB["Next.js 15 RTL Web UI (Port 3010, UUIDv4, BYOK)"]:::ui
    RAG --> BOT["Telegram Bot (aiogram v3 + SSE + X-Bot-Secret)"]:::ui
```

---

## Quick Start & Full Archive Backfill

- **Docker Compose (4 services):** `docker compose up -d --build` (Web UI on `http://localhost:3010`, FastAPI on `http://localhost:8000`, Qdrant on `127.0.0.1:6333`, Telegram Bot polling). For running the frontend outside Docker (`npm run dev` on port `3010`), copy `frontend/.env.local.example` (`NEXT_PUBLIC_API_URL=http://localhost:8000`).
- **Zero-Cost Full 6-Year Backfill (`2020–2025`):** Run `notebooks/colab_full_backfill.ipynb` on Google Colab T4 GPU (with per-year Google Drive auto-checkpointing), then restore locally in seconds via `python -m scripts.restore_from_colab --bundle path/to/devtwitter_backfill_bundle.zip` (`10,050` posts, `4,298` cached web extractions, `14,040` Qdrant points). For optional zero-cost GPU media backfill, use `notebooks/colab_offline_media_gpu.ipynb` alongside `scripts/media_cache_io.py`.
- **Tests & CI:** `38` `pytest` unit tests + Next.js production build verified via `.github/workflows/ci.yml`.

---

## Documentation Index

| Document | Focus | Link |
| :--- | :--- | :--- |
| **Product Requirements (PRD)** | Use cases, branding & attribution rules, functional scope, evaluation targets | [docs/PRD.md](docs/PRD.md) |
| **System Architecture** | Mermaid system & query-time RAG pipelines, API contract, observability | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| **Tech Stack & Standards** | Approved libraries, directory tree, concurrency rules, `.env.example` | [docs/TECH_STACK.md](docs/TECH_STACK.md) |
| **Data Schema & Extraction** | Telegram JSON schema, offline GPU backfill, `EnrichedPost`, chat memory | [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md) |
| **Implementation Plan** | 5-phase roadmap, unit tests, corpus backfill & verification checkpoints | [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) |
| **Agent Engineering Guide** | Non-negotiable invariants, security constraints & execution order | [AGENTS.md](AGENTS.md) |
