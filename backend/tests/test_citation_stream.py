"""Unit tests for Streaming Citation State Machine, session isolation, and ChatRequest guardrails."""

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes_chat import ChatRequest, _resolve_and_authorize_session
from app.rag.generator import CitationStreamFilter


def test_citation_stream_validates_fragmented_tokens_and_strips_fabricated_ids() -> None:
    cfilter = CitationStreamFilter(allowed_post_ids={8250, 8292})
    tokens = [
        "برای نصب داکر ",
        "[",
        "Post",
        " #829",
        "2] را ببینید و همچنین ",
        "[",
        "Post #999",
        "999] ",
        "معتبر نیست. ",
        "مقدار آرایه arr[0] و لینک [Vite](https://vitejs.dev) بدون تاخیر می‌آیند.",
    ]

    emitted = "".join(cfilter.feed(t) for t in tokens) + cfilter.flush()

    assert "[Post #8292]" in emitted
    assert "[Post #999999]" not in emitted
    assert "arr[0]" in emitted
    assert "[Vite](https://vitejs.dev)" in emitted
    assert cfilter.cited_ids == [8292]
    assert cfilter.sanitized_text == emitted
    assert "999999" not in cfilter.sanitized_text


def test_citation_stream_zero_delay_on_non_citation_brackets() -> None:
    cfilter = CitationStreamFilter(allowed_post_ids={8250})
    # "[" followed by "0]" must flush immediately on "0", not wait for stream end
    assert cfilter.feed("arr[") == "arr"
    assert cfilter.feed("0]") == "[0]"
    assert cfilter.feed(" [") == " "
    assert cfilter.feed("link]") == "[link]"


def test_history_only_whitelist_includes_prior_cited_ids() -> None:
    prior_cited = {8250}
    cfilter = CitationStreamFilter(allowed_post_ids=prior_cited)
    out = cfilter.feed("طبق [Post #8250] و نه [Post #12345]، کد به این شکل است.") + cfilter.flush()
    assert "[Post #8250]" in out
    assert "[Post #12345]" not in out
    assert cfilter.cited_ids == [8250]


def test_chat_request_rejects_client_chat_history() -> None:
    with pytest.raises(ValidationError):
        ChatRequest(query="سلام", chat_history=[{"role": "user", "content": "hack"}])  # type: ignore[call-arg]


def test_telegram_session_requires_valid_x_bot_secret() -> None:
    with pytest.raises(HTTPException) as exc_info:
        _resolve_and_authorize_session("tg_123456", None, "super_secret")
    assert exc_info.value.status_code == 403

    with pytest.raises(HTTPException) as exc_info2:
        _resolve_and_authorize_session("tg_123456", "wrong_secret", "super_secret")
    assert exc_info2.value.status_code == 403

    sid, channel = _resolve_and_authorize_session("tg_123456", "super_secret", "super_secret")
    assert sid == "tg_123456" and channel == "telegram"


def test_citation_stream_supports_multi_id_brackets() -> None:
    """Multi-ID brackets like [Post #8275, #8292, #99999] expand to valid [Post #ID] tokens only."""
    from app.rag.generator import CitationStreamFilter

    cf = CitationStreamFilter(allowed_post_ids={8275, 8292})
    text = "توضیح [Post #8275, #8292, #99999] و پایان."
    out = "".join(cf.feed(ch) for ch in text) + cf.flush()
    assert "[Post #8275] [Post #8292]" in out
    assert "99999" not in out
    assert cf.cited_ids == [8275, 8292]
