"""Unit tests for multilingual intent routing (Tamil, English, Tanglish) and language helpers."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

from core.config import load_config, load_responses
from core.lang_utils import (
    date_to_tamil,
    detect_language,
    normalize_tanglish,
    number_to_tamil,
    time_to_tamil,
    verbalize_tamil_numbers,
)
from core.router import Router
from skills import load_skills


def _make_router() -> Router:
    cfg = load_config()
    responses = load_responses()
    skills = load_skills()
    return Router(skills=skills, cfg=cfg, responses=responses)


def test_language_detection_tamil_english_tanglish() -> None:
    assert detect_language("மணி என்ன சார்?") == "ta"
    assert detect_language("What is the weather today, sir?") == "en"
    assert detect_language("vanakkam epdi irukka") == "tanglish"
    assert normalize_tanglish("vanakam epdi irukka nyabagam vechiko") == "vanakkam eppadi irukka ninaivu vai"


def test_tamil_number_and_time_formatting() -> None:
    assert number_to_tamil(0) == "பூஜ்ஜியம்"
    assert number_to_tamil(42) == "நாற்பத்து இரண்டு"
    assert number_to_tamil(2026) == "இரண்டாயிரத்து இருபத்து ஆறு"
    dt = datetime(2026, 12, 18, 17, 30)
    assert time_to_tamil(dt) == "மாலை ஐந்து முப்பது"
    date_ta, weekday_ta = date_to_tamil(dt)
    assert date_ta == "இரண்டாயிரத்து இருபத்து ஆறு டிசம்பர் பதினெட்டு"
    assert weekday_ta == "வெள்ளி"
    assert "ஐந்து முப்பது" in verbalize_tamil_numbers("இப்போது மணி 5:30")


def test_router_tamil_phrases() -> None:
    router = _make_router()
    res_time = router.route("மணி என்ன")
    assert res_time.skill_name == "time"
    assert res_time.reply_lang == "ta"
    assert "இப்போது மணி" in res_time.reply

    res_date = router.route("இன்றைய தேதி என்ன")
    assert res_date.skill_name == "date"
    assert res_date.reply_lang == "ta"

    res_calc = router.route("25 கூட்டல் 17")
    assert res_calc.skill_name == "calculator"
    assert "நாற்பத்து இரண்டு" in res_calc.reply


def test_router_english_phrases() -> None:
    router = _make_router()
    res_time = router.route("what time is it")
    assert res_time.skill_name == "time"
    assert res_time.reply_lang == "en"
    assert "current time" in res_time.reply.lower()

    res_fun = router.route("status report")
    assert res_fun.skill_name == "fun"
    assert res_fun.reply_lang == "en"


def test_router_tanglish_phrases() -> None:
    router = _make_router()
    res_time = router.route("ippo mani enna")
    assert res_time.skill_name == "time"
    assert res_time.reply_lang == "ta"

    res_date = router.route("innaiku enna naal")
    assert res_date.skill_name == "date"
    assert res_date.reply_lang == "ta"


def test_router_language_switching_and_controls() -> None:
    router = _make_router()
    sw_en = router.route("speak in English")
    assert sw_en.control_action == "lang_en"
    assert router.active_lang == "en"

    sw_ta = router.route("தமிழில் பேசு")
    assert sw_ta.control_action == "lang_ta"
    assert router.active_lang == "ta"

    stop_res = router.route("நிறுத்து")
    assert stop_res.control_action == "stop"

    bye_res = router.route("exit")
    assert bye_res.should_exit is True


def test_router_confirmation_gate() -> None:
    router = _make_router()
    r1 = router.route("shutdown computer")
    assert r1.skill_name == "system_power"
    assert "shut down" in r1.reply.lower()

    r2 = router.route("no")
    assert r2.control_action == "cancelled"
    assert "cancelled" in r2.reply.lower()


def test_router_falls_back_to_brain_when_unmatched() -> None:
    cfg = load_config()
    responses = load_responses()
    skills = load_skills()
    mock_brain = MagicMock()
    mock_brain.respond.return_value = ("வணக்கம் சார், நலமாக இருக்கிறேன்.", None)

    router = Router(skills=skills, cfg=cfg, responses=responses, brain=mock_brain)
    res = router.route("வணக்கம் நண்பா எப்படி இருக்கிறாய்")
    assert res.skill_name == "brain"
    assert "வணக்கம் சார்" in res.reply
    mock_brain.respond.assert_called_once()


def test_brain_multi_step_agent_loop_mocked(tmp_path: object) -> None:
    from pathlib import Path
    from core.brain import Brain
    from core.memory import Memory

    cfg = load_config()
    cfg["database"]["path"] = str(Path(str(tmp_path)) / "agent_test.db")
    responses = load_responses()
    mem = Memory(cfg)
    brain = Brain(cfg, responses, mem)
    skills = load_skills()

    step1 = {
        "message": {
            "role": "assistant",
            "tool_calls": [
                {"function": {"name": "calculator", "arguments": {"query": "10 plus 5"}}}
            ],
        }
    }
    step2 = {
        "message": {
            "role": "assistant",
            "content": "கணக்கீடு முடிந்தது சார், விடை பதினைந்து.",
        }
    }

    with patch_brain_ollama(brain, [step1, step2]):
        reply, used = brain.respond(
            "10 plus 5 and then summarize",
            lang="ta",
            skills=skills,
        )
    assert used == "calculator"
    assert "பதினைந்து" in reply


def patch_brain_ollama(brain: object, responses: list[dict]) -> object:
    from unittest.mock import patch

    return patch.object(brain, "_call_ollama", side_effect=responses)
