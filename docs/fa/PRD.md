<p align="center">
  <a href="../PRD.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="PRD.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-0284c7?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../../README.fa.md">🏠 README</a> ·
  <strong>📋 PRD</strong> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

<div dir="rtl">

# سند نیازمندی‌های محصول (PRD): DevTwitter RAG Knowledge Assistant

## ۱. نمای کلی پروژه

پروژهٔ **DevTwitter RAG** یک سیستم هوشمند و Multimodal مبتنی بر Retrieval-Augmented Generation (RAG) است که بر پایهٔ آرشیو عمومی کانال تلگرامی مهندسی نرم‌افزار **«DevTwitter | توییت برنامه نویسی»** (`@DevTwitter`) ساخته می‌شود.

خروجی‌های سالانهٔ کانال به صورت JSON در مخزن [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data) و فایل‌های رسانه‌ای روی `https://media.dvtw.ir/` منتشر می‌شوند. هدف این پروژه تبدیل سال‌ها پست‌های بدون ساختار به یک پایگاه دانش قابل جستجو و محاوره‌ای در **وب‌اپلیکیشن مدرن RTL** و **Telegram Bot** است؛ به طوری که **Embeddingها کاملاً بدون هزینه (Zero-Cost)** و سیستم در برابر محدودیت‌های نرخ Free-Tier APIها مقاوم باشد.

---

## ۲. برندینگ و ارجاع به کانال (Channel Attribution)

- **لوگوهای رسمی کانال:** [`docs/assets/devtwitter-logo.jpg`](../assets/devtwitter-logo.jpg) (کپی‌شده در `frontend/public/images/devtwitter-logo.jpg` برای تم تیره و favicon مرورگر) همراه با `frontend/public/images/devtwitter-logo-light.jpg` (نسخهٔ تم روشن که به‌صورت خودکار توسط `DevTwitterLogo.tsx` جابه‌جا می‌شود).

> [!IMPORTANT]
> **قانون طراحی ارجاع منبع:**
>
> - **بخش اختصاصی:** ارجاع فعال در وب‌اپلیکیشن در فوتر مینیمال `@DevTwitter` داخل `FilterSidebar.tsx` رندر می‌شود (شامل لوگوی هماهنگ با تم، تعداد زندهٔ پست‌ها از `GET /api/v1/stats` و لینک `https://t.me/DevTwitter`؛ کامپوننت `ChannelAttributionCard.tsx` نیز به‌صورت مستقل/غیرمتصل شامل هر دو لینک تلگرام و گیت‌هاب وجود دارد). بات تلگرام نیز در `/start` و `/about` کانال را معرفی می‌کند.
> - **عدم تکرار کلیشه در هر پیام:** پاسخ‌های چت نباید در هر پیام به صورت تکراری منبع بودن کانال را توضیح دهند. پاسخ‌ها طبیعی و خلاصه هستند و فقط هنگام استناد به پست‌های خاص، Source Cards / ارجاع `[Post #ID]` نمایش داده می‌شود.

---

## ۳. مخاطبان هدف و موارد استفادهٔ اصلی (Core Use Cases)

| مورد استفاده | نیاز کاربر و رفتار مورد انتظار |
| :--- | :--- |
| **کشف ابزار و منابع** | پرسش *"چه ابزارهایی برای مانیتورینگ Postgres یا Docker معرفی شده؟"* -> پاسخ فارسی دسته‌بندی‌شده + لینک مستقیم به `t.me/DevTwitter/<id>` و مخازن. |
| **ترکیب کانتکست عمیق** | پاسخ به سؤالاتی که جواب آن‌ها داخل اسکرین‌شات (OCR)، PDF، ویس، ویدیو یا مقالهٔ وب / `README.md` لینک‌شده است. |
| **فیلتر زمانی و سالانه** | جستجوی روندها در بازهٔ مشخص (مثلاً *"خلاصهٔ تغییرات مهم JS/Node.js در سال ۲۰۲۵"*) همراه با ذکر بافت زمانی برای توصیه‌های قدیمی‌تر (مثلاً *"این توصیه مربوط به سال ۲۰۲۱ است"*). |
| **ردیابی Reply Thread** | نمایش هم‌زمان کانتکست پست والد و ریپلای‌های اصلاحی بعدی (`reply_to_message_id` و `child_reply_ids`) از طریق ایندکس مجدد با `is_dirty`. |
| **دقت دوزبانه و فنی** | پشتیبانی روان از فارسی (شامل حالت‌های نیم‌فاصله مثل `می‌خواهم/میخواهم`)، فینگلیش و شناسه‌های دقیق انگلیسی (`useEffect`, `--max-old-space-size`). |
| **مکالمات چندمرحله‌ای** | پشتیبانی از سؤالات پیگیری (*"کدش رو به TypeScript بنویس"*) با تاریخچهٔ سمت سرور `ChatSession` / `ChatMessage` (`MAX_HISTORY_TURNS=8`). |

---

## ۴. نیازمندی‌های عملکردی (Functional Requirements)

### ۴.۱ دریافت داده، فیلترینگ هوشمند و Offline GPU Backfill

- **همگام‌سازی خودکار و Layered Backfill:** کشف پویا و دریافت فایل‌های JSON سالانه از `DevTwitter/devtwitter-data` با تشخیص SHA، به‌روزرسانی تدریجی، گزارش کامل موجودی مدیا در `--dry-run` (تعداد، مجموع MB هر نوع، **تعداد فیلترشده در برابر قابل پردازش** و برآورد هزینهٔ API)، فلگ `--tiers` (`text,web` برای Backfill بدون هزینه، سپس `image` و سپس `audio,video`) و `--limit`.
- **Embedding محلی بدون هزینه (Zero-Cost Local Embeddings):** محاسبهٔ بردارهای Dense به صورت محلی روی CPU با `fastembed` (`intfloat/multilingual-e5-large`، با `passage_embed` در زمان Index و `query_embed` در زمان Query) در کنار بردارهای Sparse `Qdrant/bm25` — بدون هیچ هزینه یا محدودیت نرخ TPM.
- **Offline GPU Media Backfill (Kaggle/Colab) و همگام‌سازی تدریجی:**
  - ابزار `backend/scripts/media_cache_io.py` از `--export-pending media_manifest.jsonl` و `--import-cache media_cache.jsonl` پشتیبانی می‌کند (و پست‌های متاثر را برای ایندکس مجدد در Qdrant با `is_dirty=True` علامت می‌زند).
  - یک اسکریپت اختیاری GPU (`backend/scripts/offline_media_worker.py`) برای پردازش آرشیو تاریخی روی GPUهای رایگان Kaggle/Colab (`faster-whisper` `large-v3-turbo` برای صدا/تراک صوتی ویدیو + `Qwen2.5-VL-7B-Instruct` 4-bit برای تصاویر و ۲–۳ فریم کلیدی ویدیو).
  - به‌روزرسانی‌های تدریجی روزانه/هفتگی به صورت خودکار از APIهای رایگان ابری (`google-genai` Gemini Flash به صورت پیش‌فرض، یا Groq Whisper / ارائه‌دهندگان سازگار با OpenAI از طریق `.env`) استفاده می‌کنند.
- **پیش‌فیلترینگ هوشمند و استراتژی سبک ویدیو:**
  - رد کردن پیش‌فرض `animation` (GIFها) و `sticker` از پردازش سنگین Multimodal (`SKIP_ANIMATIONS=true`) و نگهداری صرفاً متادیتای سبک.
  - اولویت‌دهی Vision/OCR به تصاویر دارای کپشن کوتاه یا بدون لینک مقالهٔ خارجی (`IMAGE_OCR_MAX_CAPTION_CHARS=300`، `SKIP_BANNER_IMAGES_WITH_LINKS=true`).
  - برای ویدیوها به صورت پیش‌فرض استخراج تراک صوتی (`ffmpeg` -> رونویسی گفتار) + ۲–۳ فریم کلیدی نمونه‌برداری‌شده (`VIDEO_EXTRACT_MODE=audio_keyframes`) به جای آپلود خام فایل ۵۰ مگابایتی، مگر اینکه صراحتاً فعال شود.
- **Dirty-Flag و پاکسازی چانک‌های قدیمی:** هنگام دریافت ریپلای جدید یا import شدن `MediaCache` آفلاین، پست والد در SQLite با `is_dirty=True` علامت‌گذاری می‌شود تا حتی بدون تغییر `raw_hash` دوباره چانک و ایندکس شود. پیش از upsert نقاط قطعی `uuid5` در `devtwitter_multilingual_e5_large`، تمام نقاط قبلی آن `message_id` در Qdrant حذف می‌شوند.
- **پردازش جامع پیوست‌ها و لینک‌ها:**
  - متن غنی و بلوک‌های کد (`text` / `text_entities`) با نرمال‌سازی استاندارد فارسی (`utils/persian.py`: تبدیل ZWNJ به فاصله برای BM25 ضمن حفظ `clean_text` و شناسه‌های انگلیسی).
  - **Reply Thread** دوطرفه (`reply_to_message_id`، `child_reply_ids`، `correction_notes`) و `forwarded_from`.
  - لینک‌های وب خارجی (مقالات با `trafilatura`، `README.md` مخازن GitHub و رونویس YouTube) با بررسی دستی هاپ‌های ریدایرکت SSRF (`follow_redirects=False`).
  - اسناد و آرشیوها (PDF با PyMuPDF + fallback به Vision، کد/متن UTF-8، بازبینی امن `.zip`/`.tar.gz`) و المان‌های تعاملی (`poll` و `reactions` نرمال‌سازی‌شده با `log1p`).

### ۴.۲ موتور RAG و کیفیت بازیابی

- **لایهٔ LLM مستقل از ارائه‌دهنده (Provider-Agnostic):** پشتیبانی از `google-genai` (`gemini-2.5-flash` اصلی + `gemini-3.5-flash-lite` سریع با fallback خودکار `404` و `ThinkingConfig(thinking_budget=0)` روی فراخوانی‌های JSON نسخه ۲.۵) در کنار ارائه‌دهندگان رایگان سازگار با OpenAI (مثل Groq و OpenRouter `:free`) از طریق `.env` برای تحلیل کوئری و تولید پاسخ.
- **مسیریابی نیت (Intent Routing) و زمینه‌سازی تک‌فراخوانی:** ماژول `query_analyzer.py` در یک فراخوانی ساختاریافته LLM، هم‌زمان `intent` (`retrieve` | `history_only` | `chitchat`؛ با پیش‌فرض `retrieve` در موارد مبهم مثل *"یه مثال دیگه بزن"*), بازنویسی مستقل، فیلترها و معادل‌های FA/EN را تولید می‌کند.
- **Hybrid Search + Reranking:** انکود هم‌زمان محلی `fastembed` Dense (`query_embed` روی `intfloat/multilingual-e5-large`) + Sparse (`Qdrant/bm25` بدون هدر `[Post #ID | Date | Sources...]`) با RRF، فیلتر متادیتای چندساله و نوع محتوا (`years: list[int]` با `MatchAny` در Qdrant، `year` و `content_types`؛ `hashtags` در Qdrant ایندکس و از طریق BM25 قابل جستجو است اما فیلتر زمان کوئری ندارد)، Reranker نسخه‌ثابت‌شده (`jina-reranker-v2-base-multilingual` یا `rerank-v3.5`، یا ارزیابی دودویی `can_answer: bool` در fallback).
- **گیت امتناع پیش از بوست محبوبیت:** گیت امتناع (`JINA_MIN_SCORE` / `COHERE_MIN_SCORE` / `can_answer`) **پیش از** اعمال وزن `reaction_score` (نرمال‌سازی‌شده با `log1p`) اجرا می‌شود تا محبوبیت باعث دور زدن امتناع نشود.
- **ماشین حالت استریم ارجاعات (Streaming Citation State Machine):** هرگز توکن تاییدنشدهٔ `[Post #ID]` ارسال نشود. بافر SSE **فقط** زمانی فعال می‌شود که `[` با پیشوند `Post #` همراه باشد (بنابراین `arr[0]` هرگز تاخیر نمی‌خورد)؛ شناسه‌ها با Whitelist (شامل `cited_post_ids` نوبت‌های قبل در تمام نوبت‌های غیرِ `chitchat`) بررسی، موارد نامعتبر حذف/اصلاح و متن **پاکسازی‌شده** در `ChatMessage` ذخیره می‌شوند.

### ۴.۳ رابط‌های کاربری دوکاناله

- **وب‌اپلیکیشن (رابط اصلی، پورت داکر `3010:3000`):** چیدمان RTL فارسی (`dir="rtl"`)، تم تیره (`Logo Graphite`) و تم روشن (`Warm Soft Paper`) همراه با لوگوی هماهنگ با تم (`devtwitter-logo.jpg` / `devtwitter-logo-light.jpg`) و favicon مرورگر، بلوک‌های کد `dir="auto"`، استریم SSE با `session_id` غیرقابل حدس `UUIDv4` (بدون ارسال `chat_history` در بدنهٔ درخواست)، پنل شیشه‌ای مینیمال و پویای فیلتر چندساله + نوع محتوا (`FilterBar.tsx` + `FilterSidebar.tsx`) از `GET /api/v1/stats`، نمایش ۳ سؤال پرتکرار زنده از `GET /api/v1/popular-questions`، مودال سهمیه و تنظیمات (`ApiSettingsModal.tsx` شامل تب‌های BYOK و Owner `X-Admin-Key`، گزینه‌های ذخیره در `localStorage`/`sessionStorage` و `/api/v1/models` زنده)، مدیریت گفتگوها (Pin/Rename/Delete/Search + `DELETE /api/v1/sessions/{session_id}`)، خروجی MD، `PostInspectorDrawer.tsx` و مسدودسازی `<img>`های راه‌دور در `react-markdown` (مجاز بودن فقط `https://media.dvtw.ir/` و مسدودسازی سایر تصاویر راه‌دور).
- **Telegram Bot (`aiogram` v3):** متصل به FastAPI از طریق HTTP (`BACKEND_API_URL`) با هدر داخلی `X-Bot-Secret` (`BOT_INTERNAL_SECRET`) برای نشست‌های `tg_<chat_id>`؛ اعمال سهمیهٔ روزانهٔ رایگان به ازای هر چت (`DEFAULT_DAILY_FREE_QUOTA`، معاف با `TELEGRAM_ADMIN_IDS` + `ADMIN_API_KEY` یا کلید شخصی BYOK)؛ شامل استریم زنده از `/api/v1/chat/stream`، تبدیل Markdown به Telegram HTML (`formatting.py` شامل کارت‌های `<blockquote>` برای جداول و لینک کلیک‌پذیر `[Post #ID]`)، ثبت خودکار منوی دستورات (`set_my_commands`)، `/start` با ۳ سؤال پرتکرار پویا، `/new` برای پاک‌سازی نشست، منوی شیشه‌ای چندساله `/year`، `/api` (کلید شخصی موقت BYOK در حافظهٔ رم با حذف فوری پیام کاربر و اعتبارسنجی زنده به‌همراه داشبورد سهمیه)، `/model` (انتخابگر صفحه‌بندی‌شده و زندهٔ مدل‌های Gemini از `GET /api/v1/models`)، کارت بصری `/stats`، `/about`، `/help`، `/sync` (محافظت‌شده با `TELEGRAM_ADMIN_IDS` + `ADMIN_API_KEY`) و دکمه‌های ۲ ستونه منابع.

---

## ۵. ارزیابی و استاندارد کیفیت (Evaluation & Quality Bar)

> [!TIP]
> مجموعهٔ ارزیابی در `backend/eval/` به دو بخش تقسیم می‌شود:
>
> - **`golden_dev.json`** (در حال حاضر ۵ سؤال پایه؛ هدف `~۲۵`) برای تنظیم آستانه‌ها، وزن‌های RRF و پرامپت‌ها.
> - **`golden_test.json`** (در حال حاضر ۶ سؤال نگهداشته‌شدهٔ پایه؛ هدف `~۲۵–۳۵`، شامل حالت‌های ZWNJ مثل `می‌خواهم/میخواهم` و جفت‌های دوزبانه مثل `داکر/Docker`) همراه با گزارش **بازهٔ اطمینان ۹۵٪ (95% CI)** روی گیت ارزیابی.
> - **تست‌های واحد خودکار `pytest`** معیار `Citation ID Validity == 1.00`، نرمال‌سازی فارسی، بررسی هاپ‌های SSRF، `is_dirty` و Idempotency در `media_cache_io.py` را تضمین می‌کنند.

| متریک | هدف | محدوده |
| :--- | :--- | :--- |
| `Recall@5` | `>= 0.85` | بازیابی Hybrid RRF + Reranker روی `golden_test.json` |
| `MRR@5` | `>= 0.70` | دقت رتبه‌بندی پست مرتبط اصلی |
| `Faithfulness` | `>= 0.90` | ارزیابی LLM-as-a-Judge نسبت به کانتکست بازیابی‌شده |
| `Abstention Accuracy` | `>= 0.90` | امتناع صحیح در پرسش‌های خارج از آرشیو |
| `Citation ID Validity` | `1.00` | تضمین‌شده توسط تست‌های واحد `pytest` روی ماشین حالت استریم |

---

## ۶. نیازمندی‌های غیرعملکردی

> [!CAUTION]
> **کنترل‌های تاخیر، امنیت، هزینه و همزمانی:**
>
> - **اهداف TTFT:** در حالت `retrieve` برابر `p50 <= 1.5s` و `p95 <= 3.0s`؛ در حالت `history_only` / `chitchat` برابر `p50 <= 0.8s`.
> - **امنیت نشست و API:** تاریخچه فقط سمت سرور (`MAX_HISTORY_TURNS=8`)؛ مسدود بودن دسترسی عمومی به نشست‌های `tg_*`؛ محدودیت نرخ بر اساس IP با `slowapi` (`CHAT_RATE_LIMIT=20/minute`)؛ سقف هزینهٔ روزانهٔ جداگانه (`MAX_DAILY_CHAT_COST_USD` و `MAX_DAILY_INGESTION_COST_USD`).
> - **انضباط SQLite WAL:** الزام به دیسک محلی (هرگز NFS/فایل‌سیستم شبکه‌ای) با تراکنش‌های کوتاه و دسته‌ای (Batched).
> - **تحمل خطا و امنیت:** Exponential Backoff + Jitter در `429`/`5xx`؛ بررسی ریدایرکت‌های SSRF با `follow_redirects=False` (فقط `http`/`https`)؛ کنترل Zip Bomb / Path Traversal؛ ایزوله‌سازی Indirect Prompt Injection و مسدودسازی `<img>` در Frontend.

</div>
