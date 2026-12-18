"""Jokes, motivational quotes, and interesting facts (Tamil + English)."""

from __future__ import annotations

import logging
import random
from typing import Any

import requests

from core.lang_utils import get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.jokes_quotes_facts")

TAMIL_JOKES = [
    "ஆசிரியர்: 'ஏன் லேட்டா வந்த?' மாணவன்: 'வழியில ரோடு ஒர்க் போர்டு இருந்தது, மெதுவா போன்னு எழுதியிருந்தது சார்!'",
    "நண்பன்: 'நீ ஏன் கண்ணாடியை மூடிட்டு சிரிக்கிற?' மற்றவன்: 'தூக்கத்துல நான் சிரிப்பேனான்னு பார்க்கிறேன்!'",
    "ஒருவர்: 'டாக்டர், எனக்கு மறதி அதிகமாயிடுச்சு.' டாக்டர்: 'எப்போல இருந்து?' நோயாளி: 'என்னது டாக்டர்?'",
]

TAMIL_QUOTES = [
    "முயற்சி திருவினையாக்கும், முயற்றின்மை இன்மை புகுத்தி விடும் — திருவள்ளுவர்.",
    "கனவு காணுங்கள், ஆனால் அந்தக் கனவு உங்களைத் தூங்க விடாமல் இருக்க வேண்டும் — ஏ.பி.ஜே. அப்துல் கலாம்.",
    "தன்னம்பிக்கையும் விடாமுயற்சியும் இருந்தால் எந்த இலக்கையும் வெல்லலாம் சார்.",
]

TAMIL_FACTS = [
    "தேன் ஆயிரம் ஆண்டுகள் ஆனாலும் கெட்டுப் போகாத ஒரே இயற்கை உணவு சார்.",
    "ஆக்டோபஸ் உயிரினத்திற்கு மூன்று இதயங்களும் ஒன்பது மூளைகளும் உள்ளன சார்.",
    "தமிழ் உலகின் மிகப் பழமையான வாழும் செம்மொழிகளில் ஒன்றாகும் சார்.",
]

ENGLISH_JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs, Sir.",
    "I told my computer I needed a break, and now it won't stop sending me KitKat ads.",
    "Why did the AI go to school? To improve its neural net-work, Sir.",
]

ENGLISH_QUOTES = [
    "The best way to predict the future is to invent it.",
    "Stay hungry, stay foolish, and keep building, Sir.",
    "Small consistent steps every day create extraordinary results.",
]

ENGLISH_FACTS = [
    "Honey never spoils; archaeologists have found edible honey in ancient tombs.",
    "An octopus has three hearts and blue blood.",
    "Light from the Sun takes about eight minutes and twenty seconds to reach Earth.",
]


def _fetch_online_english(kind: str) -> str:
    if kind == "joke":
        r = requests.get("https://official-joke-api.appspot.com/random_joke", timeout=4)
        r.raise_for_status()
        d = r.json()
        return f"{d['setup']} ... {d['punchline']}"
    if kind == "quote":
        r = requests.get("https://zenquotes.io/api/random", timeout=4)
        r.raise_for_status()
        d = r.json()[0]
        return f"{d['q']} — {d['a']}"
    r = requests.get("https://uselessfacts.jsph.pl/api/v2/facts/random?language=en", timeout=4)
    r.raise_for_status()
    return str(r.json().get("text", "")).strip()


def handle(query: str, context: dict[str, Any]) -> str:
    """Tell a joke, motivational quote, or interesting fact."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("ஜோக்", "நகைச்சுவை", "joke", "funny", "sirippu")):
            kind = "joke"
        elif any(w in lowered for w in ("பொன்மொழி", "மேற்கோள்", "quote", "motivate", "ponmozhi")):
            kind = "quote"
        else:
            kind = "fact"

        if lang == "ta":
            bank = {"joke": TAMIL_JOKES, "quote": TAMIL_QUOTES, "fact": TAMIL_FACTS}[kind]
            return random.choice(bank)

        try:
            online = _fetch_online_english(kind)
            if online:
                return online
        except Exception:
            pass
        bank = {"joke": ENGLISH_JOKES, "quote": ENGLISH_QUOTES, "fact": ENGLISH_FACTS}[kind]
        return random.choice(bank)
    except Exception as exc:
        logger.exception("Jokes/quotes/facts skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register jokes, quotes, and facts plugin."""
    return SkillSpec(
        name="jokes_quotes_facts",
        description="Tell a joke, motivational quote, or interesting fact.",
        keywords={
            "ta": ["ஜோக்", "நகைச்சுவை", "பொன்மொழி", "மேற்கோள்", "ஆச்சரிய தகவல்", "தகவல் சொல்"],
            "tanglish": ["joke sollu", "sirippu", "ponmozhi", "fact sollu"],
            "en": ["tell me a joke", "joke", "quote", "motivate me", "random fact", "fun fact"],
        },
        handler=handle,
        priority=2,
    )
