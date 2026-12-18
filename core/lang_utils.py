"""Tamil, English, and Tanglish language utilities and natural Tamil formatters."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any

TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
DECIMAL_RE = re.compile(r"(?<![\w.])(-?\d+)\.(\d+)(?![\w.])")
INT_RE = re.compile(r"(?<![\w.])(-?\d+)(?![\w.])")

TANGLISH_MARKERS = {
    "vanakkam", "vanakam", "nandri", "nanri", "mani", "enna", "eppadi", "epdi",
    "vanilai", "mazhai", "veyil", "kaathu", "neram", "thethi", "naal", "naalai",
    "innaiku", "inniku", "thira", "pannu", "pannunga", "podu", "podunga",
    "paattu", "pattu", "sollu", "sollunga", "kaattu", "kaattunga", "thedu",
    "thedi", "vaikkanum", "vai", "vechiko", "vechukko", "nyabagam", "nabagam",
    "ninaivu", "niruthu", "niruthunga", "podhum", "podum", "seri", "sari",
    "aam", "aama", "illa", "illai", "vendaam", "vena", "tamizh", "tamil",
    "kaalai", "maalai", "iravu", "madhiyam", "nalla", "irukku", "irukka",
    "irukkiya", "irukinga", "yaaru", "enga", "inga", "anga", "eppo", "yen",
    "ethu", "itha", "atha", "kudu", "thaa", "paaru", "kelu", "pesu",
    "peru", "peyar", "ennoda", "enaku", "unnoda", "saavi", "vilaiyattu",
    "seidhi", "seithi", "varalaaru", "ariviyal", "kanakku", "romba", "konjam",
    "marakkatha", "marandhu",
}

_TANGLISH_VARIANTS = {
    "epdi": "eppadi",
    "inniku": "innaiku",
    "vanakam": "vanakkam",
    "nanri": "nandri",
    "nyabagam": "ninaivu",
    "nabagam": "ninaivu",
    "vechiko": "vai",
    "vechukko": "vai",
    "vaikkanum": "vai",
    "tamizh": "tamil",
    "seidhi": "seithi",
    "paattu": "pattu",
    "podhum": "podum",
    "sari": "seri",
    "aama": "aam",
    "peyar": "peru",
    "ennoda": "en",
    "pannunga": "pannu",
    "sollunga": "sollu",
    "kaattunga": "kaattu",
    "niruthunga": "niruthu",
}


def normalize_tanglish(text: str) -> str:
    """Normalize common Tanglish spelling variants for consistent rule matching."""
    if not text or contains_tamil(text):
        return text
    words = text.lower().split()
    normalized = [_TANGLISH_VARIANTS.get(re.sub(r"[^\w]", "", w), w) for w in words]
    return " ".join(normalized)

_UNITS = (
    "பூஜ்ஜியம்", "ஒன்று", "இரண்டு", "மூன்று", "நான்கு",
    "ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது",
)
_TEENS = (
    "பத்து", "பதினொன்று", "பன்னிரண்டு", "பதின்மூன்று", "பதினான்கு",
    "பதினைந்து", "பதினாறு", "பதினேழு", "பதினெட்டு", "பத்தொன்பது",
)
_TENS_EXACT = {
    20: "இருபது", 30: "முப்பது", 40: "நாற்பது", 50: "ஐம்பது",
    60: "அறுபது", 70: "எழுபது", 80: "எண்பது", 90: "தொண்ணூறு",
}
_TENS_PREFIX = {
    20: "இருபத்து", 30: "முப்பத்து", 40: "நாற்பத்து", 50: "ஐம்பத்து",
    60: "அறுபத்து", 70: "எழுபத்து", 80: "எண்பத்து", 90: "தொண்ணூற்று",
}
_HUNDREDS_EXACT = {
    1: "நூறு", 2: "இருநூறு", 3: "முன்னூறு", 4: "நானூறு",
    5: "ஐந்நூறு", 6: "அறுநூறு", 7: "எழுநூறு", 8: "எண்ணூறு", 9: "தொள்ளாயிரம்",
}
_HUNDREDS_PREFIX = {
    1: "நூற்று", 2: "இருநூற்று", 3: "முன்னூற்று", 4: "நானூற்று",
    5: "ஐந்நூற்று", 6: "அறுநூற்று", 7: "எழுநூற்று", 8: "எண்ணூற்று", 9: "தொள்ளாயிரத்து",
}
_THOUSANDS_PREFIX = {
    1: "ஓராயிரத்து", 2: "இரண்டாயிரத்து", 3: "மூன்றாயிரத்து", 4: "நான்காயிரத்து",
    5: "ஐந்தாயிரத்து", 6: "ஆறாயிரத்து", 7: "ஏழாயிரத்து", 8: "எட்டாயிரத்து",
    9: "ஒன்பதாயிரத்து",
}
_THOUSANDS_EXACT = {
    1: "ஆயிரம்", 2: "இரண்டாயிரம்", 3: "மூன்றாயிரம்", 4: "நான்காயிரம்",
    5: "ஐந்தாயிரம்", 6: "ஆறாயிரம்", 7: "ஏழாயிரம்", 8: "எட்டாயிரம்",
    9: "ஒன்பதாயிரம்",
}

TAMIL_MONTHS = {
    1: "ஜனவரி", 2: "பிப்ரவரி", 3: "மார்ச்", 4: "ஏப்ரல்",
    5: "மே", 6: "ஜூன்", 7: "ஜூலை", 8: "ஆகஸ்ட்",
    9: "செப்டம்பர்", 10: "அக்டோபர்", 11: "நவம்பர்", 12: "டிசம்பர்",
}

TAMIL_WEEKDAYS = {
    0: "திங்கள்", 1: "செவ்வாய்", 2: "புதன்", 3: "வியாழன்",
    4: "வெள்ளி", 5: "சனி", 6: "ஞாயிறு",
}


def contains_tamil(text: str) -> bool:
    """Return True if the string contains any Tamil Unicode characters."""
    return bool(TAMIL_CHAR_RE.search(text or ""))


def is_tanglish(text: str) -> bool:
    """Heuristically detect Tanglish (Tamil words written in Latin letters)."""
    if not text or contains_tamil(text):
        return False
    lowered = text.lower()
    tokens = set(re.findall(r"[a-z]+", lowered))
    if tokens & TANGLISH_MARKERS:
        return True
    for phrase in ("open pannu", "play pannu", "search pannu", "close pannu"):
        if phrase in lowered:
            return True
    return False


def detect_language(text: str, default: str = "ta") -> str:
    """Detect whether text is Tamil ('ta'), Tanglish ('tanglish'), or English ('en')."""
    if not text or not text.strip():
        return default
    if contains_tamil(text):
        return "ta"
    if is_tanglish(text):
        return "tanglish"
    if re.search(r"[A-Za-z]", text):
        return "en"
    return default


def reply_language_for(detected: str, active_lang: str = "ta") -> str:
    """Map detected user language to response script ('ta' or 'en').

    Tamil and Tanglish both receive spoken Tamil script replies.
    """
    if detected in ("ta", "tanglish"):
        return "ta"
    if detected == "en":
        return "en"
    return active_lang if active_lang in ("ta", "en") else "ta"


def number_to_tamil(num: int) -> str:
    """Convert an integer into natural spoken Tamil words."""
    if num < 0:
        return f"மைனஸ் {number_to_tamil(-num)}"
    if num < 10:
        return _UNITS[num]
    if num < 20:
        return _TEENS[num - 10]
    if num < 100:
        tens, rem = divmod(num, 10)
        base = tens * 10
        if rem == 0:
            return _TENS_EXACT[base]
        return f"{_TENS_PREFIX[base]} {_UNITS[rem]}"
    if num < 1000:
        hundreds, rem = divmod(num, 100)
        if rem == 0:
            return _HUNDREDS_EXACT[hundreds]
        return f"{_HUNDREDS_PREFIX[hundreds]} {number_to_tamil(rem)}"
    if num < 100_000:
        thousands, rem = divmod(num, 1000)
        if thousands < 10:
            if rem == 0:
                return _THOUSANDS_EXACT[thousands]
            return f"{_THOUSANDS_PREFIX[thousands]} {number_to_tamil(rem)}"
        prefix = number_to_tamil(thousands)
        if rem == 0:
            return f"{prefix} ஆயிரம்"
        return f"{prefix} ஆயிரத்து {number_to_tamil(rem)}"
    if num < 10_000_000:
        lakhs, rem = divmod(num, 100_000)
        lakh_word = "ஒரு லட்சம்" if lakhs == 1 else f"{number_to_tamil(lakhs)} லட்சம்"
        if rem == 0:
            return lakh_word
        lakh_prefix = "ஒரு லட்சத்து" if lakhs == 1 else f"{number_to_tamil(lakhs)} லட்சத்து"
        return f"{lakh_prefix} {number_to_tamil(rem)}"
    # Fallback digit-by-digit for huge integers
    return " ".join(_UNITS[int(ch)] for ch in str(num))


def float_to_tamil(value: float | str) -> str:
    """Convert a decimal number or numeric string to natural Tamil words."""
    raw = str(value).strip()
    if "." not in raw:
        return number_to_tamil(int(raw))
    neg = raw.startswith("-")
    if neg:
        raw = raw[1:]
    whole_str, frac_str = raw.split(".", 1)
    frac_str = frac_str.rstrip("0")
    whole_word = number_to_tamil(int(whole_str or "0"))
    if not frac_str:
        res = whole_word
    else:
        frac_words = " ".join(_UNITS[int(ch)] for ch in frac_str if ch.isdigit())
        res = f"{whole_word} புள்ளி {frac_words}"
    return f"மைனஸ் {res}" if neg else res


def time_to_tamil(dt: datetime) -> str:
    """Format a datetime's time in natural spoken Tamil."""
    hour24 = dt.hour
    minute = dt.minute

    if 4 <= hour24 < 12:
        period = "காலை"
    elif 12 <= hour24 < 16:
        period = "மதியம்"
    elif 16 <= hour24 < 19:
        period = "மாலை"
    else:
        period = "இரவு"

    hour12 = hour24 % 12 or 12
    hour_word = number_to_tamil(hour12)
    if minute == 0:
        return f"{period} {hour_word}"
    if minute < 10:
        min_word = f"பூஜ்ஜியம் {number_to_tamil(minute)}"
    else:
        min_word = number_to_tamil(minute)
    return f"{period} {hour_word} {min_word}"


def date_to_tamil(dt: datetime) -> tuple[str, str]:
    """Return (date_ta, weekday_ta) in natural spoken Tamil."""
    year_word = number_to_tamil(dt.year)
    month_word = TAMIL_MONTHS[dt.month]
    day_word = number_to_tamil(dt.day)
    weekday_word = TAMIL_WEEKDAYS[dt.weekday()]
    return f"{year_word} {month_word} {day_word}", weekday_word


def verbalize_tamil_numbers(text: str) -> str:
    """Convert embedded digits, times (HH:MM), and decimals inside Tamil text to Tamil words."""
    if not text:
        return text

    def _replace_time(match: re.Match[str]) -> str:
        hour = int(match.group(1))
        minute = int(match.group(2))
        if hour > 23 or minute > 59:
            return match.group(0)
        hour12 = hour % 12 or 12
        if minute == 0:
            return f"{number_to_tamil(hour12)} மணி"
        return f"{number_to_tamil(hour12)} {number_to_tamil(minute)}"

    out = TIME_RE.sub(_replace_time, text)
    out = DECIMAL_RE.sub(lambda m: float_to_tamil(f"{m.group(1)}.{m.group(2)}"), out)
    out = INT_RE.sub(lambda m: number_to_tamil(int(m.group(1))), out)
    return out


def get_response(
    responses: dict[str, Any],
    key: str,
    lang: str = "ta",
    **kwargs: Any,
) -> str:
    """Look up a dotted template key (e.g. 'time.now') in tamil_responses.yaml."""
    node: Any = responses
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return ""
        node = node[part]

    if isinstance(node, dict):
        template = node.get(lang) or node.get("ta") or node.get("en") or ""
    elif isinstance(node, str):
        template = node
    else:
        return ""

    try:
        return template.format(**kwargs)
    except KeyError:
        return template
