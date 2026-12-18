"""Weather skill using Open-Meteo (free, no API key required)."""

from __future__ import annotations

import logging
import re
from typing import Any

import requests

from core.lang_utils import float_to_tamil, get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.weather")

WMO_CONDITIONS: dict[int, tuple[str, str]] = {
    0: ("தெளிவான வானம்", "clear skies"),
    1: ("பெரும்பாலும் தெளிவான வானம்", "mainly clear"),
    2: ("ஓரளவு மேகமூட்டம்", "partly cloudy"),
    3: ("மேகமூட்டமாக உள்ளது", "overcast"),
    45: ("பனிமூட்டம்", "foggy"),
    48: ("அடர்ந்த பனிமூட்டம்", "depositing rime fog"),
    51: ("லேசான தூறல்", "light drizzle"),
    53: ("மிதமான தூறல்", "moderate drizzle"),
    55: ("அடர்ந்த தூறல்", "dense drizzle"),
    61: ("லேசான மழை", "slight rain"),
    63: ("மிதமான மழை", "moderate rain"),
    65: ("கனமழை", "heavy rain"),
    71: ("லேசான பனிப்பொழிவு", "slight snow"),
    80: ("லேசான மழைத் தூறல்", "rain showers"),
    81: ("மிதமான மழைப் பொழிவு", "moderate rain showers"),
    82: ("பலத்த மழைப் பொழிவு", "violent rain showers"),
    95: ("இடியுடன் கூடிய மழை", "thunderstorm"),
    96: ("இடி மற்றும் ஆலங்கட்டி மழை", "thunderstorm with hail"),
}

_STRIP_CITY_WORDS = (
    "வானிலை எப்படி", "வானிலை", "மழை வருமா", "வெப்பநிலை",
    "weather in", "weather for", "weather at", "weather", "forecast in",
    "forecast", "temperature in", "temperature", "vanilai eppadi", "vanilai",
    "eppadi irukku", "mazhai varuma", "இப்போது", "இன்று", "நகரில்", "ஊரில்",
    "in", "at", "today", "now", "how", "is", "the", "what", "tell", "me",
)


def _extract_city(query: str, default_city: str) -> str:
    cleaned = query.strip()
    for word in sorted(_STRIP_CITY_WORDS, key=len, reverse=True):
        cleaned = re.sub(re.escape(word), " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[?.,!]", " ", cleaned)
    cleaned = " ".join(cleaned.split())
    if cleaned and len(cleaned) >= 2 and not re.search(r"[\u0B80-\u0BFF]{1,2}$", cleaned):
        return cleaned
    return default_city


def handle(query: str, context: dict[str, Any]) -> str:
    """Fetch current weather from Open-Meteo and reply in Tamil or English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    cfg = context.get("cfg", {})
    default_city = cfg.get("location", {}).get("city", "Chennai")
    city = _extract_city(query, default_city)

    try:
        geo_resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "en", "format": "json"},
            timeout=6,
        )
        geo_resp.raise_for_status()
        geo_data = geo_resp.json()
        results = geo_data.get("results") or []
        if not results:
            return get_response(responses, "weather.city_not_found", lang, city=city)

        place = results[0]
        lat = place["latitude"]
        lon = place["longitude"]
        resolved_city = place.get("name", city)

        wx_resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,weather_code,wind_speed_10m",
                "timezone": "auto",
            },
            timeout=6,
        )
        wx_resp.raise_for_status()
        current = wx_resp.json().get("current", {})

        temp = round(float(current.get("temperature_2m", 0)), 1)
        wind = round(float(current.get("wind_speed_10m", 0)), 1)
        code = int(current.get("weather_code", 0))
        condition_ta, condition_en = WMO_CONDITIONS.get(
            code, ("இதமான வானிலை", "moderate weather")
        )

        temp_str = str(int(temp)) if temp.is_integer() else str(temp)
        wind_str = str(int(wind)) if wind.is_integer() else str(wind)

        return get_response(
            responses,
            "weather.current",
            lang,
            city=resolved_city,
            condition_ta=condition_ta,
            condition_en=condition_en,
            temp_ta=float_to_tamil(temp_str),
            wind_ta=float_to_tamil(wind_str),
            temp=temp_str,
            wind=wind_str,
        )
    except requests.ConnectionError:
        return get_response(responses, "weather.offline", lang)
    except Exception as exc:
        logger.exception("Weather skill failed: %s", exc)
        return get_response(responses, "weather.error", lang)


def register() -> SkillSpec:
    """Register the weather skill plugin."""
    return SkillSpec(
        name="weather",
        description="Check current weather for a city using Open-Meteo.",
        keywords={
            "ta": ["வானிலை எப்படி", "வானிலை", "மழை வருமா", "வெப்பநிலை", "கிளைமேட்"],
            "tanglish": ["vanilai eppadi", "vanilai", "mazhai varuma", "weather eppadi", "climate eppadi"],
            "en": ["weather", "forecast", "temperature", "is it raining", "rain today"],
        },
        parameters={
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City name to check weather for."},
            },
        },
        handler=handle,
        priority=2,
    )
