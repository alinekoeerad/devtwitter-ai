<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="README.fa.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-2563eb?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <img src="docs/assets/devtwitter-logo.jpg" alt="DevTwitter Logo" width="140" />
</p>

<div dir="rtl">

# DevTwitter AI — دستیار هوشمند دانش مبتنی بر Multimodal RAG

یک دستیار دانش هوشمند، دوزبانه (فارسی/انگلیسی) و Multimodal مبتنی بر معماری RAG که روی آرشیو عمومی کانال تلگرامی مهندسی نرم‌افزار **«DevTwitter | توییت برنامه نویسی»** ([@DevTwitter](https://t.me/DevTwitter)) ساخته شده و داده‌های آن از مخزن [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data) دریافت می‌شود.

---

## نمای کلی معماری
- **Core Backend:** فریم‌ورک FastAPI (به صورت async-first) شامل Query Contextualization برای مکالمات چندمرحله‌ای، بسط کوئری دوزبانه (فارسی/انگلیسی)، Hybrid Retrieval، Reranking با Cross-Encoder، گیت امتناع (Abstention Gate) و خروجی SSE Streaming همراه با اعتبارسنجی ارجاعات.
- **ذخیره‌سازی برداری و رابطه‌ای:** دیتابیس Qdrant (در حالت `Server Mode` برای همزمانی چندپروسه‌ای: بردارهای Dense با `gemini-embedding-001` + بردارهای Sparse BM25 روی متن نرمال‌سازی‌شدهٔ فارسی) و SQLite (در حالت `WAL Mode`) برای کشینگ Idempotent لینک‌ها/مدیا و تاریخچهٔ گفتگو.
- **Ingestion چندرسانه‌ای و وب:** استفاده از Google Gemini API (Vision OCR، رونویسی Audio/Voice، تحلیل Video از طریق Files API)، PyMuPDF، `trafilatura`، GitHub API و رونویس YouTube همراه با لایه‌های امنیتی SSRF و بررسی آرشیوها.
- **رابط‌های کاربری:**
  - **وب‌اپلیکیشن:** Next.js 15 + React 19 + Tailwind CSS (چیدمان RTL فارسی با بلوک‌های کد `dir="auto"`، نمایش Source Cards و بخش اختصاصی معرفی کانال `@DevTwitter`).
  - **بات تلگرام:** `aiogram` v3 متصل به هستهٔ FastAPI از طریق HTTP API همراه با دکمه‌های Inline برای لینک مستقیم به پست‌های استنادشده.

---

## مستندات پروژه
- [سند نیازمندی‌های محصول (PRD)](docs/fa/PRD.md)
- [معماری سیستم و پایپ‌لاین RAG](docs/fa/ARCHITECTURE.md)
- [پشتهٔ فناوری و استانداردهای مهندسی (Tech Stack)](docs/fa/TECH_STACK.md)
- [اسکیما و استخراج جامع محتوا (Data Schema)](docs/fa/DATA_SCHEMA.md)
- [برنامهٔ اجرایی مرحله‌بندی‌شده (Implementation Plan)](docs/fa/IMPLEMENTATION_PLAN.md)

</div>
