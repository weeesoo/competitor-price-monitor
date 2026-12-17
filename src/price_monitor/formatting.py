"""Arabic-aware number formatting for messages and reports."""
from __future__ import annotations

DIGITS = str.maketrans("0123456789", "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669")
CURRENCY_WORDS = {"EGP": "جنيه", "SAR": "ريال", "AED": "درهم", "USD": "دولار"}
COMPETITOR_NAMES = {
    "noon": "نون",
    "jumia": "جوميا",
    "amazon_eg": "أمازون مصر",
    "amazon_sa": "أمازون السعودية",
    "extra_sa": "إكسترا السعودية",
    "noon_sa": "نون السعودية",
    "carrefour_eg": "كارفور مصر",
}


def arabic_digits(value: str | int | float) -> str:
    return str(value).translate(DIGITS)


def competitor_name(key: str) -> str:
    return COMPETITOR_NAMES.get(key, key)


def money(value: float | None, currency: str | None) -> str:
    if value is None:
        return "—"
    text = f"{value:.2f}"
    if text.endswith(".00"):
        text = text[:-3]
    label = CURRENCY_WORDS.get(currency or "", currency or "")
    return f"{arabic_digits(text).replace('.', '٫')} {label}".strip()


def percent(value: float) -> str:
    return arabic_digits(f"{value:+.1f}").replace(".", "٫") + "٪"
