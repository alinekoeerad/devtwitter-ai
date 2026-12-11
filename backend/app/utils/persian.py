"""Canonical Persian text normalization for display and BM25 indexing/querying."""

import re

# Arabic/Persian character unification
_CHAR_MAP = str.maketrans(
    {
        "\u0643": "\u06a9",  # ك -> ک
        "\u064a": "\u06cc",  # ي -> ی
        "\u0649": "\u06cc",  # ى -> ی
        "\u0629": "\u0647",  # ة -> ه
        "\u0623": "\u0627",  # أ -> ا
        "\u0625": "\u0627",  # إ -> ا
        "\u0622": "\u0627",  # آ -> ا (optional? Wait: keep آ intact for meaning, only unify أ/إ)
    }
)

# Careful: keep آ (\u0622) intact in Persian so words like "آمار" stay distinct if needed,
# only unify Arabic hamza-alef variants أ/إ -> ا, ك -> ک, ي/ى -> ی, ة -> ه.
_PERSIAN_CHAR_MAP = str.maketrans(
    {
        "\u0643": "\u06a9",  # ك -> ک
        "\u064a": "\u06cc",  # ي -> ی
        "\u0649": "\u06cc",  # ى -> ی
        "\u0629": "\u0647",  # ة -> ه
        "\u0623": "\u0627",  # أ -> ا
        "\u0625": "\u0627",  # إ -> ا
    }
)

# Persian and Eastern Arabic digits -> ASCII 0-9
_DIGIT_MAP = str.maketrans(
    {
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
    }
)

# Arabic diacritics (tashkeel) and tatweel
_DIACRITICS_RE = re.compile(r"[\u064b-\u065f\u0670\u0640]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_ZWNJ_RE = re.compile(r"\u200c+")


def normalize_persian_display(text: str) -> str:
    """Normalize Arabic/Persian variants and digits while preserving ZWNJ and English identifiers."""
    if not text:
        return ""
    out = text.translate(_PERSIAN_CHAR_MAP).translate(_DIGIT_MAP)
    out = _DIACRITICS_RE.sub("", out)
    # Collapse repeated ZWNJs to a single ZWNJ, preserve single ZWNJ for clean display
    out = _ZWNJ_RE.sub("\u200c", out)
    out = _MULTI_NEWLINE_RE.sub("\n\n", out)
    return out.strip()


def normalize_persian_bm25(text: str) -> str:
    """Normalize Persian text for BM25: unify chars/digits, convert ZWNJ to space, keep English intact."""
    if not text:
        return ""
    out = text.translate(_PERSIAN_CHAR_MAP).translate(_DIGIT_MAP)
    out = _DIACRITICS_RE.sub("", out)
    # Canonical ZWNJ handling for BM25: convert ZWNJ to a regular space
    out = _ZWNJ_RE.sub(" ", out)
    # Normalize whitespace without touching hyphens inside English flags/identifiers (--max-old-space-size)
    out = _MULTI_SPACE_RE.sub(" ", out)
    out = _MULTI_NEWLINE_RE.sub("\n", out)
    return out.strip()
