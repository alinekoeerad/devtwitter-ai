"""Tests for Telegram bot HTML formatting, stats card rendering, and inline keyboards."""

from app.bot.formatting import format_persian_int, markdown_to_telegram_html, render_stats_card
from app.bot.handlers import _build_sources_keyboard, _build_year_keyboard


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
    assert src_kb.inline_keyboard[0][0].text == "📌 #9590 · 2025"
    assert src_kb.inline_keyboard[1][0].callback_data == "action:new"

    yr_kb = _build_year_keyboard([2023, 2024, 2025], active_year=2024)
    assert yr_kb.inline_keyboard[0][0].text == "همه سال‌ها"
    assert any(btn.text == "✅ 2024" for btn in yr_kb.inline_keyboard[1])
