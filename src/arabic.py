"""Arabic text helpers: normalisation, Arabic-Indic digits, number words.

Everything here is deliberately dependency-free. The goal is that the same
message typed on an iPhone with an Arabic keyboard ("عايز ٢ شاي") and on an
Android with an English keyboard ("عايز 2 شاي") reaches the parser identically.
"""

from __future__ import annotations

import re
import unicodedata

ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
EXTENDED_ARABIC_INDIC = "۰۱۲۳۴۵۶۷۸۹"
_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate(ARABIC_INDIC)}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate(EXTENDED_ARABIC_INDIC)})

_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
_TATWEEL = "\u0640"
_PUNCT = re.compile(r"[^\w\s]")

# Egyptian/Gulf keyboards produce several spellings of the same word.
_LETTER_MAP = str.maketrans(
    {
        "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
        "ى": "ي", "ئ": "ي", "ؤ": "و",
        "ة": "ه",
        "گ": "ك",
    }
)

_NUMBER_WORDS = {
    "نص": 0.5, "نصف": 0.5, "ربع": 0.25,
    "واحد": 1, "واحده": 1, "كمان واحد": 1,
    "اتنين": 2, "اثنين": 2, "اتنان": 2, "تنين": 2,
    "تلاته": 3, "ثلاثه": 3, "تلات": 3,
    "اربعه": 4, "اربع": 4,
    "خمسه": 5, "خمس": 5,
    "سته": 6, "ست": 6,
    "سبعه": 7, "سبع": 7,
    "تمانيه": 8, "ثمانيه": 8,
    "تسعه": 9, "تسع": 9,
    "عشره": 10, "عشر": 10,
    "عشرين": 20, "تلاتين": 30, "خمسين": 50, "ميه": 100,
}


def to_western_digits(text: str) -> str:
    """Convert ٠١٢٣٤٥٦٧٨٩ and ۰۱۲۳۴۵۶۷۸۹ to 0-9."""
    return text.translate(_DIGIT_MAP)


def normalize(text: str) -> str:
    """Fold a message into a stable form for keyword matching.

    Lower-cases Latin text, removes diacritics and tatweel, unifies alef/ya/
    ta-marbuta spellings, strips punctuation and collapses whitespace.
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = to_western_digits(text)
    text = _DIACRITICS.sub("", text)
    text = text.replace(_TATWEEL, "")
    text = text.translate(_LETTER_MAP)
    text = _PUNCT.sub(" ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def tokens(text: str) -> list[str]:
    return normalize(text).split()


def contains_any(normalized_text: str, phrases: list[str]) -> bool:
    """True when any phrase appears as a whole-word sequence."""
    haystack = f" {normalized_text} "
    return any(f" {normalize(p)} " in haystack for p in phrases)


def parse_quantity(text: str) -> float | None:
    """Read a quantity from free text: digits, Arabic digits or number words."""
    norm = normalize(text)
    if not norm:
        return None
    match = re.search(r"(?<![\w.])(\d+(?:[.,]\d+)?)(?![\w.])", norm)
    if match:
        return float(match.group(1).replace(",", "."))
    for word, value in sorted(_NUMBER_WORDS.items(), key=lambda kv: -len(kv[0])):
        if f" {normalize(word)} " in f" {norm} ":
            return float(value)
    return None


def format_money(amount: float) -> str:
    """110.0 -> '110'، 110.5 -> '110.5' (Egyptian shops quote whole pounds)."""
    if abs(amount - round(amount)) < 1e-9:
        return str(int(round(amount)))
    return f"{amount:.2f}".rstrip("0").rstrip(".")
