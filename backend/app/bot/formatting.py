"""Telegram HTML formatting, table conversion, and stats card rendering."""

from __future__ import annotations

import html
import re
from typing import Any

_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

_FENCED_CODE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n?(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
_BULLET_RE = re.compile(r"^[ \t]*[\*\-]\s+", re.MULTILINE)
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\*)")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_POST_CITE_RE = re.compile(r"\[Post\s+#(\d+)\]")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")


def format_persian_int(n: int) -> str:
    """Format an integer with Persian digits and '٬' thousands separator."""
    return f"{n:,}".replace(",", "٬").translate(_PERSIAN_DIGITS)


_BQ_OPEN = "\x00BQO\x00"
_BQ_CLOSE = "\x00BQC\x00"
_B_OPEN = "\x00BO\x00"
_B_CLOSE = "\x00BC\x00"


def _strip_outer_bold(text: str) -> str:
    s = text.strip()
    if s.startswith("**") and s.endswith("**") and len(s) >= 4:
        return s[2:-2].strip()
    return s


def _convert_tables_to_cards(text: str) -> str:
    """Convert Markdown tables into clean mobile-friendly Telegram blockquote cards."""
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if (
            "|" in line
            and i + 1 < len(lines)
            and _TABLE_SEP_RE.match(lines[i + 1])
        ):
            headers = [_strip_outer_bold(c) for c in line.strip().strip("|").split("|")]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                cols = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if cols:
                    first = _strip_outer_bold(cols[0])
                    card_lines = [f"{_BQ_OPEN}{_B_OPEN}🔹 {first}{_B_CLOSE}"]
                    for idx, val in enumerate(cols[1:], start=1):
                        if not val:
                            continue
                        if idx < len(headers) and headers[idx]:
                            card_lines.append(f"• {_B_OPEN}{headers[idx]}:{_B_CLOSE} {val}")
                        else:
                            card_lines.append(f"• {val}")
                    card_lines[-1] = card_lines[-1] + _BQ_CLOSE
                    out.extend(card_lines)
                i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def markdown_to_telegram_html(
    text: str,
    source_urls: dict[int, str] | None = None,
) -> str:
    """Convert LLM Markdown into safe, readable Telegram HTML with clickable [Post #ID] links."""
    if not text:
        return ""

    fenced_blocks: list[str] = []
    inline_codes: list[str] = []

    def _stash_fenced(match: re.Match[str]) -> str:
        lang = html.escape(match.group(1).strip(), quote=True)
        code = html.escape(match.group(2).strip("\n"), quote=False)
        if lang:
            rendered = f'<pre><code class="language-{lang}">{code}</code></pre>'
        else:
            rendered = f"<pre><code>{code}</code></pre>"
        idx = len(fenced_blocks)
        fenced_blocks.append(rendered)
        return f"\x00FENCE{idx}\x00"

    def _stash_inline(match: re.Match[str]) -> str:
        code = html.escape(match.group(1), quote=False)
        idx = len(inline_codes)
        inline_codes.append(f"<code>{code}</code>")
        return f"\x00CODE{idx}\x00"

    working = _FENCED_CODE_RE.sub(_stash_fenced, text)
    working = _INLINE_CODE_RE.sub(_stash_inline, working)
    working = _convert_tables_to_cards(working)

    # Escape HTML special chars before introducing Telegram HTML tags
    working = html.escape(working, quote=False)

    # Headings, bullets, bold, italic
    working = _HEADING_RE.sub(r"<b>\1</b>", working)
    working = _BULLET_RE.sub("• ", working)
    working = _BOLD_RE.sub(r"<b>\1</b>", working)
    working = _ITALIC_RE.sub(r"<i>\1</i>", working)

    # Markdown links [label](url)
    working = _MD_LINK_RE.sub(
        lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>',
        working,
    )

    # Clickable [Post #ID] citations
    url_map = source_urls or {}

    def _link_post(match: re.Match[str]) -> str:
        pid = int(match.group(1))
        url = url_map.get(pid) or f"https://t.me/DevTwitter/{pid}"
        return f'<a href="{html.escape(url, quote=True)}">[Post #{pid}]</a>'

    working = _POST_CITE_RE.sub(_link_post, working)

    # Restore stashed code blocks & blockquote card tags
    for idx, snippet in enumerate(inline_codes):
        working = working.replace(f"\x00CODE{idx}\x00", snippet)
    for idx, block in enumerate(fenced_blocks):
        working = working.replace(f"\x00FENCE{idx}\x00", block)

    working = (
        working.replace(_BQ_OPEN, "<blockquote>")
        .replace(_BQ_CLOSE, "</blockquote>")
        .replace(_B_OPEN, "<b>")
        .replace(_B_CLOSE, "</b>")
    )

    return working.strip()


def render_stats_card(data: dict[str, Any]) -> str:
    """Render archive statistics as a clean Telegram HTML card with Unicode bars."""
    total = int(data.get("total_posts", 0) or 0)
    years = data.get("years") or []
    last_sync = str(data.get("last_sync_at") or "نامشخص")
    if "T" in last_sync:
        last_sync = last_sync.split("T")[0]

    lines = [
        "📊 <b>آمار آرشیو @DevTwitter</b>",
        "",
        f"• کل پست‌های ایندکس‌شده: <b>{format_persian_int(total)}</b>",
        f"• آخرین همگام‌سازی: <code>{html.escape(last_sync)}</code>",
    ]

    if years:
        max_count = max(int(y.get("count", 0) or 0) for y in years) or 1
        lines.append("")
        lines.append("<b>تفکیک سال‌ها:</b>")
        bar_lines: list[str] = []
        for y in years:
            yr = y.get("year")
            cnt = int(y.get("count", 0) or 0)
            filled = max(1, round((cnt / max_count) * 10)) if cnt > 0 else 0
            bar = "█" * filled + "░" * (10 - filled)
            bar_lines.append(f"{yr}  {bar}  {format_persian_int(cnt)}")
        lines.append("<pre>" + "\n".join(bar_lines) + "</pre>")

    return "\n".join(lines)
