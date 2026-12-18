"""Fun skill: stories, riddles, trivia quiz, coin flip, dice roll, and Iron Man easter eggs."""

from __future__ import annotations

import logging
import random
from typing import Any

import psutil

from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.fun")

TAMIL_STORIES = [
    "ஒரு காட்டில் இருந்த சிறிய எறும்பு தினமும் ஒரு தானியம் சேகரித்து பெரிய மழையிலும் தன் குடும்பத்தைக் காப்பாற்றியது. சிறு முயற்சியும் விடாமுயற்சியும் பெரிய வெற்றி தரும் சார்.",
    "அறிவாளி காகம் ஒன்று பானையின் அடியில் இருந்த தண்ணீரைச் சிறு கற்கள் போட்டு மேலே கொண்டு வந்து தாகம் தணித்தது. புத்திசாலித்தனம் எப்போதும் வழி காட்டும் சார்.",
]
ENGLISH_STORIES = [
    "Long ago, a tiny ant gathered grain all summer while others rested, teaching the forest that quiet preparation beats last-minute panic, Sir.",
    "A clever crow dropped pebbles one by one into a pitcher until the water rose high enough to drink—proof that patience solves stubborn problems.",
]

TAMIL_RIDDLES = [
    "விடுகதை: கண் இல்லாமல் அழும், வாய் இல்லாமல் சிரிக்கும், அது என்ன? விடை: மேகம் மற்றும் மின்னல் சார்.",
    "விடுகதை: ஓடும்போது நிற்காது, நின்றால் ஓடாது, அது என்ன? விடை: கடிகாரம் சார்.",
]
ENGLISH_RIDDLES = [
    "Riddle: I speak without a mouth and hear without ears. What am I? Answer: An echo, Sir.",
    "Riddle: What has keys but cannot open locks? Answer: A keyboard, Sir.",
]

TAMIL_TRIVIA = [
    "கேள்வி: சூரிய குடும்பத்தின் மிகப்பெரிய கோள் எது? பதில்: வியாழன் (Jupiter) சார்.",
    "கேள்வி: திருக்குறளில் மொத்தம் எத்தனை அதிகாரங்கள் உள்ளன? பதில்: நூற்று முப்பத்து மூன்று அதிகாரங்கள் சார்.",
]
ENGLISH_TRIVIA = [
    "Trivia: Which planet in our solar system has the most moons? Saturn, Sir.",
    "Trivia: What is the chemical symbol for gold? Au, Sir.",
]


def handle(query: str, context: dict[str, Any]) -> str:
    """Handle stories, riddles, trivia, coin flip, dice roll, and Iron Man easter eggs."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        # Iron Man easter eggs
        if any(w in lowered for w in ("status report", "நிலை அறிக்கை")):
            cpu = int(round(psutil.cpu_percent(interval=0.2)))
            ram = int(round(psutil.virtual_memory().percent))
            return get_response(
                responses,
                "fun.status_report",
                lang,
                cpu=number_to_tamil(cpu) if lang == "ta" else str(cpu),
                ram=number_to_tamil(ram) if lang == "ta" else str(ram),
            )

        if any(w in lowered for w in ("run diagnostics", "diagnostics", "பரிசோதனை செய்")):
            return get_response(responses, "fun.diagnostics", lang)

        if any(w in lowered for w in ("party mode", "பார்ட்டி மோட்")):
            return get_response(responses, "fun.party_mode", lang)

        # Coin flip
        if any(w in lowered for w in ("coin", "toss", "நாணயம்", "டாஸ்")):
            is_heads = random.choice((True, False))
            side = ("தலை" if is_heads else "பூ") if lang == "ta" else ("Heads" if is_heads else "Tails")
            return get_response(responses, "fun.coin", lang, side=side)

        # Dice roll
        if any(w in lowered for w in ("dice", "roll", "பகடை", "தாயம்")):
            val = random.randint(1, 6)
            return get_response(
                responses,
                "fun.dice",
                lang,
                value=number_to_tamil(val) if lang == "ta" else str(val),
            )

        # Riddle
        if any(w in lowered for w in ("riddle", "விடுகதை", "vidukathai")):
            return random.choice(TAMIL_RIDDLES if lang == "ta" else ENGLISH_RIDDLES)

        # Trivia
        if any(w in lowered for w in ("trivia", "quiz", "கேள்வி", "பொது அறிவு")):
            return random.choice(TAMIL_TRIVIA if lang == "ta" else ENGLISH_TRIVIA)

        # Story (use Ollama if available, else local bank)
        brain = context.get("brain")
        if brain is not None:
            prompt = (
                "Tell a very short 2-sentence inspiring Tamil moral story, calling the user 'சார்'."
                if lang == "ta"
                else "Tell a very short 2-sentence inspiring story, calling the user 'Sir'."
            )
            story, used = brain.respond(prompt, lang=lang)
            if story and used != "brain" or (story and "ollama" not in story.lower() and "ஓலாமா" not in story):
                return story
        return random.choice(TAMIL_STORIES if lang == "ta" else ENGLISH_STORIES)
    except Exception as exc:
        logger.exception("Fun skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register stories, riddles, trivia, coin/dice, and Iron Man easter eggs plugin."""
    return SkillSpec(
        name="fun",
        description="Tell stories, riddles, trivia quiz, flip coin, roll dice, and Iron Man easter eggs.",
        keywords={
            "ta": [
                "கதை சொல்", "விடுகதை", "பொது அறிவு", "நாணயம் சுண்டு", "டாஸ் போடு",
                "பகடை உருட்டு", "நிலை அறிக்கை", "பரிசோதனை செய்", "பார்ட்டி மோட்",
            ],
            "tanglish": ["kathai sollu", "vidukathai sollu", "toss podu", "dice roll"],
            "en": [
                "tell me a story", "story", "riddle", "trivia", "quiz",
                "flip a coin", "toss a coin", "roll a dice", "roll dice",
                "status report", "run diagnostics", "party mode",
            ],
        },
        handler=handle,
        priority=2,
    )
