"""Egyptian governorates: aliases and cash-on-delivery delivery fees.

The fees are the ones a Cairo grocery typically charges for courier delivery.
They live in one table so a shop can change them without touching the bot.
"""

from __future__ import annotations

from .arabic import normalize

# governorate -> (delivery fee in EGP, aliases people actually type)
GOVERNORATES: dict[str, tuple[float, tuple[str, ...]]] = {
    "القاهرة": (25, ("قاهرة", "القاهره", "مصر الجديدة", "مدينة نصر", "المعادي", "المعادى", "وسط البلد", "التجمع", "الرحاب")),
    "الجيزة": (25, ("جيزة", "الجيزه", "فيصل", "الهرم", "الدقي", "المهندسين", "بولاق", "امبابة", "6 اكتوبر", "اكتوبر", "الشيخ زايد")),
    "الإسكندرية": (30, ("اسكندرية", "الاسكندرية", "اسكندريه", "سموحة", "سموحه", "المنتزه", "العجمي", "سيدي جابر")),
    "القليوبية": (30, ("قليوبية", "بنها", "شبرا الخيمة", "القناطر")),
    "الدقهلية": (35, ("دقهلية", "المنصورة", "المنصوره", "طلخا", "ميت غمر")),
    "الشرقية": (35, ("شرقية", "الزقازيق", "بلبيس", "العاشر من رمضان")),
    "الغربية": (35, ("غربية", "طنطا", "المحلة", "المحله", "كفر الزيات")),
    "المنوفية": (35, ("منوفية", "شبين الكوم", "منوف", "قويسنا")),
    "البحيرة": (35, ("بحيرة", "دمنهور", "كفر الدوار", "ايتاي البارود")),
    "كفر الشيخ": (35, ("كفر الشيخ", "دسوق", "بلطيم")),
    "دمياط": (35, ("دمياط", "راس البر", "فارسكور")),
    "بورسعيد": (35, ("بورسعيد", "بور سعيد")),
    "الإسماعيلية": (35, ("اسماعيلية", "الاسماعيلية", "فايد")),
    "السويس": (35, ("سويس", "السويس", "عتاقة")),
    "الفيوم": (40, ("فيوم", "الفيوم", "سنورس")),
    "بني سويف": (40, ("بني سويف", "بني سويف", "الواسطى")),
    "المنيا": (40, ("منيا", "المنيا", "ملوي", "بني مزار")),
    "أسيوط": (45, ("اسيوط", "أسيوط", "ديروط", "ابوتيج")),
    "سوهاج": (45, ("سوهاج", "طهطا", "جرجا")),
    "قنا": (50, ("قنا", "قوص", "نجع حمادي")),
    "الأقصر": (50, ("اقصر", "الاقصر", "ارمنت")),
    "أسوان": (55, ("اسوان", "الاسوان", "كوم امبو")),
    "البحر الأحمر": (60, ("بحر الاحمر", "الغردقة", "الغردقه", "سفاجا", "مرسى علم")),
    "مطروح": (60, ("مطروح", "مرسى مطروح", "سيدي عبد الرحمن")),
    "شمال سيناء": (60, ("شمال سيناء", "العريش")),
    "جنوب سيناء": (60, ("جنوب سيناء", "شرم الشيخ", "دهب", "نويبع")),
    "الوادي الجديد": (60, ("وادي الجديد", "الخارجة", "الداخلة")),
}

DEFAULT_FEE = 35.0


def detect_governorate(text: str) -> tuple[str, float] | None:
    """Find the governorate (or a well-known city inside it) in an address."""
    haystack = f" {normalize(text)} "
    best: tuple[str, float] | None = None
    best_len = 0
    for governorate, (fee, aliases) in GOVERNORATES.items():
        for name in (governorate, *aliases):
            needle = normalize(name)
            if len(needle) < 3:
                continue
            if f" {needle} " in haystack and len(needle) > best_len:
                best, best_len = (governorate, fee), len(needle)
    return best


def fee_for(governorate: str | None, default: float = DEFAULT_FEE) -> float:
    if not governorate:
        return default
    entry = GOVERNORATES.get(governorate)
    return entry[0] if entry else default
