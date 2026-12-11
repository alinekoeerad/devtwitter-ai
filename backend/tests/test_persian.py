"""Unit tests for canonical Persian normalization."""

from app.utils.persian import normalize_persian_bm25, normalize_persian_display


def test_arabic_persian_char_and_digit_unification() -> None:
    raw = "كلاس هاي جاوااسكريپت ۲۰۲۵ و ١٢٣"
    assert normalize_persian_display(raw) == "کلاس های جاوااسکریپت 2025 و 123"
    assert normalize_persian_bm25(raw) == "کلاس های جاوااسکریپت 2025 و 123"


def test_zwnj_handling_display_vs_bm25() -> None:
    with_zwnj = "می\u200cخواهم داکر را نصب کنم"
    without_zwnj = "می خواهم داکر را نصب کنم"

    # Display preserves ZWNJ
    assert "\u200c" in normalize_persian_display(with_zwnj)
    # BM25 converts ZWNJ to regular space so both forms tokenize identically
    assert normalize_persian_bm25(with_zwnj) == normalize_persian_bm25(without_zwnj)
    assert "\u200c" not in normalize_persian_bm25(with_zwnj)


def test_english_technical_identifiers_preserved() -> None:
    raw = "استفاده از useEffect و فلگ --max-old-space-size=4096 در Node.js"
    bm25 = normalize_persian_bm25(raw)
    assert "useEffect" in bm25
    assert "--max-old-space-size=4096" in bm25
    assert "Node.js" in bm25
