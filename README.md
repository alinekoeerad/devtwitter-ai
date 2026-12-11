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
    <img src="https://img.shields.io/badge/Google-Gemini%202.5-0369a1?style=for-the-badge&logo=googlegemini&logoColor=white" alt="Gemini" />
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
| **Multimodal Deep Context** | Extracts knowledge from captions, screenshots (OCR), PDFs, voice/video notes, code archives, polls, GitHub READMEs, YouTube transcripts, and web articles (with SSRF redirect-hop guards). |
| **Bilingual Hybrid Search** | Combines `gemini-embedding-001` Dense vectors with Persian-normalized `Qdrant/bm25` Sparse vectors via RRF, single-call Intent Routing (`retrieve` \| `history_only` \| `chitchat`), and calibrated Cross-Encoder Reranking. |
| **Reply Threads & Server Sessions** | Links `reply_to_message_id` and `child_reply_ids` / `is_dirty` bidirectionally; persists multi-turn sessions strictly server-side (`UUIDv4` for Web, `X-Bot-Secret` for Telegram) with `slowapi` rate limiting. |
| **Verified Streaming & Dual-Channel UI** | Streaming Citation State Machine prevents unverified `[Post #ID]` leaks; serves a Next.js 15 Persian RTL Web App (dynamic stats filters + `<img>` guard) and an `aiogram` v3 Telegram Bot. |

---

## High-Level Pipeline Overview

```mermaid
flowchart LR
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef proc fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef store fill:#1e293b,stroke:#0ea5e9,color:#f8fafc
    classDef ui fill:#0369a1,stroke:#7dd3fc,color:#ffffff

    GH["GitHub JSON & Media CDN"]:::src --> ING["Universal Extractors + SSRF Guard + Persian Normalizer"]:::proc
    ING --> CACHE["SQLite (WAL) + Qdrant Server (devtwitter_gemini_emb_001)"]:::store
    CACHE --> RAG["Intent Router + Hybrid RRF + Rerank Gate + Citation Stream Guard"]:::proc
    RAG --> WEB["Next.js 15 RTL Web UI (UUIDv4)"]:::ui
    RAG --> BOT["Telegram Bot (aiogram v3 + X-Bot-Secret)"]:::ui
```

---

## Documentation Index

| Document | Focus | Link |
| :--- | :--- | :--- |
| **Product Requirements (PRD)** | Use cases, branding & attribution rules, functional scope, evaluation targets | [docs/PRD.md](docs/PRD.md) |
| **System Architecture** | Mermaid system & query-time RAG pipelines, API contract, observability | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| **Tech Stack & Standards** | Approved libraries, directory tree, concurrency rules, `.env.example` | [docs/TECH_STACK.md](docs/TECH_STACK.md) |
| **Data Schema & Extraction** | Telegram JSON schema, universal extractors, `EnrichedPost`, chat memory | [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md) |
| **Implementation Plan** | 5-phase roadmap, unit tests, corpus backfill & verification checkpoints | [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) |
| **Agent Engineering Guide** | Non-negotiable invariants, security constraints & execution order | [AGENTS.md](AGENTS.md) |
