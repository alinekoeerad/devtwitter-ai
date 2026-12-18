"""Tests for Telegram bot HTML formatting, popular questions, stats card, and keyboards."""

from app.api.routes_posts import _extract_popular_questions
from app.bot.formatting import format_persian_int, markdown_to_telegram_html, render_stats_card
from app.bot.handlers import (
    _build_api_keyboard,
    _build_chat_headers,
    _build_model_keyboard,
    _build_sources_keyboard,
    _build_start_keyboard,
    _build_year_keyboard,
    _chat_api_keys,
    _chat_models,
    _format_years_summary,
    _mask_api_key,
)


def test_format_persian_int():
    assert format_persian_int(10050) == "۱۰٬۰۵۰"
    assert format_persian_int(0) == "۰"


def test_markdown_to_telegram_html_elements_and_citations():
    md = (
        "### عنوان تست\n"
        "* **ابزار Portainer** برای <script>alert(1)</script> عالیه [Post #9590].\n"
        "کد اینلاین `docker ps` و بلوک:\n"
        "```shell\ndocker run -d -p 9000:9000 portainer\n```\n"
        "| نام | نوع | منبع |\n"
        "| :--- | :--- | :--- |\n"
        "| **HTTPie** | وب | [Post #9590] |\n"
    )
    out = markdown_to_telegram_html(md, source_urls={9590: "https://t.me/DevTwitter/9590"})
    assert "<b>عنوان تست</b>" in out
    assert "<b>ابزار Portainer</b>" in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert '<a href="https://t.me/DevTwitter/9590">[Post #9590]</a>' in out
    assert "<code>docker ps</code>" in out
    assert '<pre><code class="language-shell">docker run -d -p 9000:9000 portainer</code></pre>' in out
    assert (
        '<blockquote><b>🔹 HTTPie</b>\n'
        '• <b>نوع:</b> وب\n'
        '• <b>منبع:</b> <a href="https://t.me/DevTwitter/9590">[Post #9590]</a></blockquote>'
    ) in out


def test_extract_popular_questions_ranks_and_filters():
    raw = [
        "سلام، خوبی؟",
        "همین‌ها رو در یک جدول مقایسه خلاصه کن",
        "یه ابزار دیگه هم تو کانال هست؟",
        "ابزارهای جایگزین Postman که در کانال معرفی شده چیست؟",
        "ابزارهای جایگزین Postman که در کانال معرفی شده چیست",
        "ابزارهای مانیتورینگ Docker در کانال چیست؟",
        "ابزارهای مانیتورینگ Docker در کانال چیست؟",
        "ابزارهای مانیتورینگ Docker در کانال چیست؟",
    ]
    top = _extract_popular_questions(raw, limit=3)
    assert len(top) == 3
    assert "Docker" in top[0]["query"]
    assert top[0]["count"] == 3
    assert "Postman" in top[1]["query"]
    assert top[1]["count"] == 2


def test_render_stats_card_and_keyboards():
    card = render_stats_card(
        {
            "total_posts": 10050,
            "last_sync_at": "2026-12-17T18:00:00Z",
            "years": [
                {"year": 2024, "count": 2000},
                {"year": 2025, "count": 2451},
            ],
        }
    )
    assert "۱۰٬۰۵۰" in card
    assert "2025" in card
    assert "۲٬۴۵۱" in card
    assert "█" in card

    src_kb = _build_sources_keyboard(
        [
            {"message_id": 9590, "year": 2025, "telegram_url": "https://t.me/DevTwitter/9590"},
            {"message_id": 9754, "year": 2025, "telegram_url": "https://t.me/DevTwitter/9754"},
            {"message_id": 9590, "year": 2025, "telegram_url": "https://t.me/DevTwitter/9590"},
        ]
    )
    assert len(src_kb.inline_keyboard) == 2
    assert len(src_kb.inline_keyboard[0]) == 2
    assert src_kb.inline_keyboard[0][0].text == "📌 #9590 · ۲۰۲۵"
    assert src_kb.inline_keyboard[1][0].callback_data == "action:new"
    assert src_kb.inline_keyboard[1][2].callback_data == "menu:api"

    yr_kb = _build_year_keyboard([2023, 2024, 2025], active_years={2024, 2025})
    assert yr_kb.inline_keyboard[0][0].text == "همه سال‌ها"
    assert any(btn.text == "✅ ۲۰۲۴" for btn in yr_kb.inline_keyboard[1])
    assert any(btn.text == "✅ ۲۰۲۵" for btn in yr_kb.inline_keyboard[1])
    assert _format_years_summary({2023, 2024, 2025}) == "۲۰۲۳ تا ۲۰۲۵"
    assert _format_years_summary({2021, 2025}) == "۲۰۲۵، ۲۰۲۱"

    start_kb = _build_start_keyboard(
        [
            {"query": "q1", "label": "سوال اول", "count": 5},
            {"query": "q2", "label": "سوال دوم", "count": 4},
            {"query": "q3", "label": "سوال سوم", "count": 3},
        ]
    )
    assert len(start_kb.inline_keyboard) == 6
    assert len(start_kb.inline_keyboard[0]) == 1
    assert start_kb.inline_keyboard[0][0].callback_data == "pq:0"
    assert len(start_kb.inline_keyboard[3]) == 2
    assert len(start_kb.inline_keyboard[4]) == 2
    assert start_kb.inline_keyboard[4][0].callback_data == "menu:api"
    assert start_kb.inline_keyboard[4][1].callback_data == "menu:model"
    assert len(start_kb.inline_keyboard[5]) == 2


def test_bot_byok_keyboards_and_headers(monkeypatch) -> None:
    assert _mask_api_key("AIzaSy1234567890abcd") == "AIza...abcd"
    assert _mask_api_key("short") == "***"

    kb_no_key = _build_api_keyboard(has_key=False)
    assert kb_no_key.inline_keyboard[0][0].callback_data == "api:set"
    assert len(kb_no_key.inline_keyboard[0]) == 1

    kb_with_key = _build_api_keyboard(has_key=True)
    assert kb_with_key.inline_keyboard[0][0].callback_data == "api:set"
    assert kb_with_key.inline_keyboard[0][1].callback_data == "api:clear"

    models = [{"id": f"gemini-2.{i}-flash", "display_name": f"Gemini 2.{i}"} for i in range(10)]
    model_kb_p0 = _build_model_keyboard(
        models, active_model="gemini-2.1-flash", default_model="gemini-2.5-flash", page=0
    )
    assert model_kb_p0.inline_keyboard[0][0].callback_data == "model:default"
    assert not model_kb_p0.inline_keyboard[0][0].text.startswith("✅")
    assert model_kb_p0.inline_keyboard[2][0].text.startswith("✅ gemini-2.1-flash")
    assert model_kb_p0.inline_keyboard[2][0].callback_data == "model:pick:1"
    assert any(btn.callback_data == "model:page:1" for btn in model_kb_p0.inline_keyboard[-2])

    model_kb_p1 = _build_model_keyboard(
        models, active_model=None, default_model="gemini-2.5-flash", page=1
    )
    assert model_kb_p1.inline_keyboard[0][0].text.startswith("✅ پیش‌فرض سرور")
    assert any(btn.callback_data == "model:page:0" for btn in model_kb_p1.inline_keyboard[-2])

    from types import SimpleNamespace

    monkeypatch.setattr(
        "app.bot.handlers.get_settings",
        lambda: SimpleNamespace(
            bot_internal_secret="bot-sec",
            admin_api_key="adm-sec",
            telegram_admin_ids="999",
        ),
    )
    _chat_api_keys.clear()
    _chat_models.clear()
    _chat_api_keys[101] = "AIzaUserKey1234"
    _chat_models[101] = "gemini-2.5-pro"
    headers_byok = _build_chat_headers(101, user_id=999)
    assert headers_byok == {
        "X-Bot-Secret": "bot-sec",
        "X-Gemini-Api-Key": "AIzaUserKey1234",
        "X-Gemini-Model": "gemini-2.5-pro",
    }

    _chat_api_keys.pop(101, None)
    headers_admin = _build_chat_headers(101, user_id=999)
    assert headers_admin == {
        "X-Bot-Secret": "bot-sec",
        "X-Admin-Key": "adm-sec",
        "X-Gemini-Model": "gemini-2.5-pro",
    }
    _chat_models.clear()
