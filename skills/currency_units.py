"""Currency conversion (frankfurter.app, free no-key) and unit conversion skill."""

from __future__ import annotations

import logging
import re
from typing import Any

import requests

from core.lang_utils import float_to_tamil, get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.currency_units")

CURRENCY_ALIASES = {
    "usd": "USD", "dollar": "USD", "dollars": "USD", "டாலர்": "USD",
    "inr": "INR", "rupee": "INR", "rupees": "INR", "ரூபாய்": "INR",
    "eur": "EUR", "euro": "EUR", "euros": "EUR", "யூரோ": "EUR",
    "gbp": "GBP", "pound": "GBP", "pounds": "GBP", "பவுண்ட்": "GBP",
    "jpy": "JPY", "yen": "JPY", "aed": "AED", "sgd": "SGD", "aud": "AUD", "cad": "CAD",
}

UNIT_FACTORS: dict[tuple[str, str], tuple[float, str]] = {
    ("km", "miles"): (0.621371, "மைல்கள்"),
    ("miles", "km"): (1.60934, "கிலோமீட்டர்"),
    ("kg", "lbs"): (2.20462, "பவுண்டுகள்"),
    ("lbs", "kg"): (0.453592, "கிலோகிராம்"),
    ("cm", "inch"): (0.393701, "அங்குலம்"),
    ("inch", "cm"): (2.54, "சென்டிமீட்டர்"),
    ("m", "ft"): (3.28084, "அடி"),
    ("ft", "m"): (0.3048, "மீட்டர்"),
    ("l", "gal"): (0.264172, "கேலன்"),
    ("gal", "l"): (3.78541, "லிட்டர்"),
}

UNIT_ALIASES = {
    "km": "km", "kilometer": "km", "kilometers": "km", "கிலோமீட்டர்": "km",
    "mile": "miles", "miles": "miles", "மைல்": "miles",
    "kg": "kg", "kilogram": "kg", "கிலோ": "kg",
    "lb": "lbs", "lbs": "lbs", "pound": "lbs", "pounds": "lbs",
    "cm": "cm", "inch": "inch", "inches": "inch",
    "meter": "m", "meters": "m", "m": "m", "மீட்டர்": "m",
    "foot": "ft", "feet": "ft", "ft": "ft", "அடி": "ft",
    "liter": "l", "liters": "l", "litre": "l", "லிட்டர்": "l",
    "gallon": "gal", "gallons": "gal",
    "celsius": "c", "c": "c", "செல்சியஸ்": "c",
    "fahrenheit": "f", "f": "f", "பாரன்ஹீட்": "f",
}


def _fmt(val: float) -> str:
    rounded = round(val, 2)
    return str(int(rounded)) if rounded.is_integer() else str(rounded)


def handle(query: str, context: dict[str, Any]) -> str:
    """Convert currencies via frankfurter.app or common physical units."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        num_match = re.search(r"(-?\d+(?:\.\d+)?)", lowered)
        amount = float(num_match.group(1)) if num_match else 1.0

        # Check currency tokens
        found_currencies: list[str] = []
        for token in re.findall(r"[a-zA-Z\u0B80-\u0BFF]+", lowered):
            code = CURRENCY_ALIASES.get(token)
            if code and code not in found_currencies:
                found_currencies.append(code)

        if len(found_currencies) >= 2:
            src, dst = found_currencies[0], found_currencies[1]
            resp = requests.get(
                "https://api.frankfurter.app/latest",
                params={"amount": amount, "from": src, "to": dst},
                timeout=6,
            )
            resp.raise_for_status()
            converted = float(resp.json()["rates"][dst])
            amt_str, conv_str = _fmt(amount), _fmt(converted)
            return get_response(
                responses,
                "converter.currency",
                lang,
                amount=amt_str,
                src=src,
                result=conv_str,
                dst=dst,
                amount_ta=float_to_tamil(amt_str),
                result_ta=float_to_tamil(conv_str),
            )

        # Check unit tokens
        found_units: list[str] = []
        for token in re.findall(r"[a-zA-Z\u0B80-\u0BFF]+", lowered):
            u = UNIT_ALIASES.get(token)
            if u and u not in found_units:
                found_units.append(u)

        if len(found_units) >= 2:
            src_u, dst_u = found_units[0], found_units[1]
            if (src_u, dst_u) == ("c", "f"):
                converted = (amount * 9.0 / 5.0) + 32.0
                dst_ta = "பாரன்ஹீட்"
            elif (src_u, dst_u) == ("f", "c"):
                converted = (amount - 32.0) * 5.0 / 9.0
                dst_ta = "செல்சியஸ்"
            elif (src_u, dst_u) in UNIT_FACTORS:
                factor, dst_ta = UNIT_FACTORS[(src_u, dst_u)]
                converted = amount * factor
            else:
                return get_response(responses, "converter.unsupported", lang)

            amt_str, conv_str = _fmt(amount), _fmt(converted)
            return get_response(
                responses,
                "converter.unit",
                lang,
                amount=amt_str,
                src=src_u,
                result=conv_str,
                dst=dst_u,
                dst_ta=dst_ta,
                amount_ta=float_to_tamil(amt_str),
                result_ta=float_to_tamil(conv_str),
            )

        return get_response(responses, "converter.usage", lang)
    except requests.ConnectionError:
        return get_response(responses, "converter.offline", lang)
    except Exception as exc:
        logger.exception("Currency/unit converter failed: %s", exc)
        return get_response(responses, "converter.error", lang)


def register() -> SkillSpec:
    """Register currency and unit converter skill."""
    return SkillSpec(
        name="converter",
        description="Convert currencies (USD, INR, EUR, etc.) and measurement units.",
        keywords={
            "ta": ["மாற்று", "டாலர்", "ரூபாய்", "யூரோ", "கிலோமீட்டர்", "செல்சியஸ்"],
            "tanglish": ["convert pannu", "dollar to rupee", "usd to inr"],
            "en": ["convert", "usd to", "inr to", "eur to", "km to miles", "kg to lbs", "celsius to fahrenheit"],
        },
        handler=handle,
        priority=2,
    )
