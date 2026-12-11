<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/English-Active-2563eb?style=for-the-badge" alt="English" /></a>
  <a href="README.fa.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

# DevTwitter AI — Multimodal RAG Knowledge Assistant

<p align="center">
  <img src="docs/assets/devtwitter-logo.jpg" alt="DevTwitter Logo" width="140" />
</p>

An intelligent, bilingual (Persian/English), multimodal Retrieval-Augmented Generation (RAG) knowledge assistant built on the public archive of the Persian software engineering Telegram channel **"DevTwitter | توییت برنامه نویسی"** ([@DevTwitter](https://t.me/DevTwitter)), sourced from [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data).

---

## Architecture Overview
- **Core Backend:** FastAPI (async-first) with conversational query contextualization, bilingual Persian/English query expansion, hybrid retrieval, cross-encoder reranking, abstention gate, and grounded SSE streaming.
- **Vector & Relational Stores:** Qdrant (Server Mode for multi-process concurrency: Dense `gemini-embedding-001` + Normalized Persian Sparse BM25) and SQLite (WAL mode) for idempotent URL/media caching and chat history.
- **Multimodal & Web Ingestion:** Google Gemini API (Vision OCR, Audio/Voice transcription, Video analysis via Files API), PyMuPDF, `trafilatura`, GitHub API, and YouTube transcripts with SSRF and archive security guards.
- **User Interfaces:**
  - **Web App:** Next.js 15 + React 19 + Tailwind CSS (Persian RTL with `dir="auto"` code blocks, Source Cards, and dedicated `@DevTwitter` attribution).
  - **Telegram Bot:** `aiogram` v3 connected to the FastAPI backend via HTTP API with inline post citation buttons.

---

## Documentation
- [Product Requirements Document (PRD)](docs/PRD.md)
- [System Architecture & RAG Pipeline](docs/ARCHITECTURE.md)
- [Tech Stack & Engineering Standards](docs/TECH_STACK.md)
- [Data Schema & Universal Extraction](docs/DATA_SCHEMA.md)
- [Phased Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
