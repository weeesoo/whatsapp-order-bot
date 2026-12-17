"""Rule-based Arabic understanding: intents, phone numbers, addresses, names.

Small shops do not need an LLM for this. A fixed vocabulary covers the way
Egyptian customers actually type ("عايز", "محتاج", "بكام", "خلاص") and costs
nothing per message.
"""

from __future__ import annotations

import re

from .arabic import contains_any, normalize, parse_quantity

GREETINGS = [
    "السلام عليكم", "سلام عليكم", "السلام", "اهلا", "اهلا وسهلا", "هاي",
    "مرحبا", "ازيك", "ازيكم", "صباح الخير", "مساء الخير", "hello", "hi", "hey",
]
AFFIRMATIVE = [
    "ايوه", "ايوا", "ايوة", "ايوه كده", "نعم", "تمام", "ماشي", "اوك", "اوكي",
    "اكيد", "اه", "موافق", "تاكيد", "أكد", "اكد", "يب", "yes", "ok", "okay",
    "متفقين", "صح",
]
NEGATIVE = ["لا", "لأ", "لاء", "مش عايز", "بلاش", "no", "مش دلوقتي", "لأ شكرا"]
CANCEL = ["الغاء", "الغي", "الغى", "كنسل", "cancel", "مش عايز الطلب", "الغوا الطلب"]
DONE_ORDERING = [
    "خلاص", "كفايه", "كفاية", "تمام كده", "بس كده", "ده كل حاجه", "دي كل حاجه",
    "خلصت", "مش عايز حاجه تاني", "مش عايز حاجه تانيه", "done", "بس",
]
PRICE_QUESTIONS = ["بكام", "كام", "السعر", "سعر", "بكم", "price", "how much", "بكام ده"]
ADDRESS_WORDS = [
    "شارع", "عماره", "عمارة", "الدور", "بجوار", "امام", "خلف", "ميدان",
    "الحي", "حي", "مول", "محطه", "محطة", "مسجد", "جامع", "مدرسه", "مدرسة",
    "بعد", "قبل", "فوق", "تحت", "على اليمين", "على الشمال", "بنك", "صيدليه", "صيدلية",
]

ORDER_WORDS = {
    "عايز", "عاوزه", "محتاج", "هات", "طلب", "اطلب", "شاي", "زيت", "رز",
    "سكر", "بيض", "لبن", "مكرونه", "مسحوق", "مناديل", "مياه",
}

_MOBILE = re.compile(r"^01[0125]\d{8}$")
_LANDLINE = re.compile(r"^0[2-9]\d{7,8}$")


def is_greeting(text: str) -> bool:
    return contains_any(normalize(text), GREETINGS)


def is_affirmative(text: str) -> bool:
    norm = normalize(text)
    if not norm:
        return False
    return contains_any(norm, AFFIRMATIVE) or norm in {"اه", "ايوه", "ايوة"}


def is_negative(text: str) -> bool:
    norm = normalize(text)
    if not norm:
        return False
    return norm in {normalize(p) for p in NEGATIVE} or contains_any(norm, NEGATIVE)


def is_cancel(text: str) -> bool:
    return contains_any(normalize(text), CANCEL)


def is_done_ordering(text: str) -> bool:
    return contains_any(normalize(text), DONE_ORDERING)


def asks_price(text: str) -> bool:
    return contains_any(normalize(text), PRICE_QUESTIONS)


def wants_menu(text: str) -> bool:
    return contains_any(normalize(text), ["المنيو", "منيو", "عندكم ايه", "عندك ايه", "ايه المتاح", "menu"])


def extract_phone(text: str) -> str | None:
    """Return a normalised Egyptian mobile number (01XXXXXXXXX) or None."""
    digits = re.sub(r"\D", "", normalize(text))
    if not digits:
        return None
    candidates: list[str] = []
    if len(digits) == 12 and digits.startswith("20"):
        candidates.append("0" + digits[2:])
    if len(digits) == 11 and digits.startswith("0"):
        candidates.append(digits)
    if len(digits) == 10 and digits.startswith("1"):
        candidates.append("0" + digits)
    if len(digits) > 11:  # number embedded in a longer message
        for start in range(0, len(digits) - 10):
            chunk = digits[start:start + 11]
            if _MOBILE.match(chunk):
                candidates.append(chunk)
    for candidate in candidates:
        if _MOBILE.match(candidate):
            return candidate
    return None


def looks_like_landline(text: str) -> bool:
    digits = re.sub(r"\D", "", normalize(text))
    return bool(_LANDLINE.match(digits)) and not _MOBILE.match(digits)


def looks_like_address(text: str) -> bool:
    """An address is long enough and either has a number or a landmark word."""
    norm = normalize(text)
    if len(norm) < 12:
        return False
    has_number = bool(re.search(r"\d", norm))
    has_landmark = contains_any(norm, ADDRESS_WORDS)
    return has_number or has_landmark


def extract_name(text: str) -> str | None:
    """Pull a name out of 'اسمي محمد' / 'انا محمد' / 'معك محمد'."""
    norm = normalize(text)
    for prefix in ("اسمي", "معك", "معاك"):
        marker = f" {prefix} "
        if marker in f" {norm} ":
            rest = f" {norm} ".split(marker, 1)[1].strip()
            candidate = " ".join(rest.split()[:3])
            words = candidate.split()
            if 2 <= len(candidate) <= 40 and not any(
                w in ORDER_WORDS for w in words
            ):
                return candidate
    return None


def quantity_from(text: str) -> float | None:
    return parse_quantity(text)
