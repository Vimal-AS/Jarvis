"""Unit tests for key JARVIS skills (time, date, weather, youtube_open, web_search, memory, calculator)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from core.config import load_config, load_responses
from core.memory import Memory
from core.router import Router
from skills import load_skills


def _build_ctx(tmp_path: Path | None = None, lang: str = "ta") -> tuple[dict, dict, Memory | None]:
    cfg = load_config()
    responses = load_responses()
    memory = None
    if tmp_path is not None:
        cfg["database"]["path"] = str(tmp_path / "test_jarvis.db")
        memory = Memory(cfg)
    return cfg, responses, memory


def test_plugin_loader_discovers_all_skills() -> None:
    skills = load_skills()
    names = {s.name for s in skills}
    expected = {"time", "date", "weather", "youtube_open", "web_search", "memory", "calculator"}
    assert expected.issubset(names)


def test_time_and_date_skills() -> None:
    cfg, responses, _ = _build_ctx()
    skills = {s.name: s for s in load_skills()}

    ta_time = skills["time"].handler("மணி என்ன", {"cfg": cfg, "responses": responses, "lang": "ta"})
    assert "இப்போது மணி" in ta_time
    en_time = skills["time"].handler("what time", {"cfg": cfg, "responses": responses, "lang": "en"})
    assert "current time" in en_time.lower()

    ta_date = skills["date"].handler("இன்றைய தேதி", {"cfg": cfg, "responses": responses, "lang": "ta"})
    assert "கிழமை சார்" in ta_date


def test_weather_skill_mocked_open_meteo() -> None:
    cfg, responses, _ = _build_ctx()
    skills = {s.name: s for s in load_skills()}

    geo_resp = MagicMock()
    geo_resp.json.return_value = {
        "results": [{"name": "Chennai", "latitude": 13.08, "longitude": 80.27}]
    }
    wx_resp = MagicMock()
    wx_resp.json.return_value = {
        "current": {"temperature_2m": 31.0, "weather_code": 0, "wind_speed_10m": 12.0}
    }

    with patch("skills.weather.requests.get", side_effect=[geo_resp, wx_resp]):
        reply_ta = skills["weather"].handler(
            "வானிலை எப்படி",
            {"cfg": cfg, "responses": responses, "lang": "ta"},
        )
    assert "Chennai" in reply_ta
    assert "முப்பத்து ஒன்று" in reply_ta
    assert "டிகிரி செல்சியஸ்" in reply_ta


def test_youtube_open_skill_mocked_browser() -> None:
    cfg, responses, _ = _build_ctx()
    skills = {s.name: s for s in load_skills()}

    with patch("skills.youtube_open.webbrowser.open") as mock_open:
        reply_home = skills["youtube_open"].handler(
            "யூடியூப் திற",
            {"cfg": cfg, "responses": responses, "lang": "ta"},
        )
        assert "யூடியூப் திறக்கிறேன்" in reply_home
        mock_open.assert_called_with("https://www.youtube.com")

        reply_search = skills["youtube_open"].handler(
            "open youtube Ilaiyaraaja hits",
            {"cfg": cfg, "responses": responses, "lang": "en"},
        )
        assert "Ilaiyaraaja hits" in reply_search
        assert "search_query=" in mock_open.call_args[0][0]


def test_web_search_skill_mocked_ddgs() -> None:
    cfg, responses, _ = _build_ctx()
    skills = {s.name: s for s in load_skills()}

    mock_ddgs_instance = MagicMock()
    mock_ddgs_instance.__enter__.return_value = mock_ddgs_instance
    mock_ddgs_instance.text.return_value = [
        {"title": "Tamil Language", "body": "Tamil is a classical Dravidian language."}
    ]

    with patch("skills.web_search.DDGS", return_value=mock_ddgs_instance):
        reply = skills["web_search"].handler(
            "தேடு தமிழ் மொழி",
            {"cfg": cfg, "responses": responses, "lang": "ta"},
        )
    assert "Tamil Language" in reply
    assert "தேடல் முடிவு" in reply


def test_memory_persistence_and_recall(tmp_path: Path) -> None:
    cfg, responses, memory = _build_ctx(tmp_path=tmp_path)
    assert memory is not None
    skills = load_skills()
    router = Router(skills=skills, cfg=cfg, responses=responses, memory=memory)

    save_res = router.route("remember that my bike key is in the drawer")
    assert "remember" in save_res.reply.lower()

    # Re-open Memory on the same SQLite path to verify persistence across restarts
    memory_reloaded = Memory(cfg)
    router2 = Router(skills=skills, cfg=cfg, responses=responses, memory=memory_reloaded)
    recall_res = router2.route("bike key enga irukku")
    assert recall_res.reply_lang == "ta"
    assert "my bike key is in the drawer" in recall_res.reply

    forget_res = router2.route("forget my bike key")
    assert "forgotten" in forget_res.reply.lower()


def test_calculator_skill() -> None:
    cfg, responses, _ = _build_ctx()
    skills = {s.name: s for s in load_skills()}

    res = skills["calculator"].handler(
        "12 times 5",
        {"cfg": cfg, "responses": responses, "lang": "en"},
    )
    assert "60" in res

    zero_res = skills["calculator"].handler(
        "10 divided by 0",
        {"cfg": cfg, "responses": responses, "lang": "en"},
    )
    assert "zero" in zero_res.lower()


def test_agent_tasks_file_and_command_confirmation(tmp_path: Path) -> None:
    cfg, responses, _ = _build_ctx(tmp_path=tmp_path)
    skills = load_skills()
    router = Router(skills=skills, cfg=cfg, responses=responses)

    with patch("skills.agent_tasks.NOTES_DIR", tmp_path), patch.dict(
        "skills.agent_tasks._BASE_LOCATIONS", {"notes": tmp_path}
    ):
        res_create = router.route("create file in notes demo.txt with hello jarvis")
        assert res_create.skill_name == "agent_tasks"
        assert (tmp_path / "demo.txt").read_text(encoding="utf-8") == "hello jarvis"

    # Command execution must ask for confirmation first
    res_cmd = router.route("run command echo hi")
    assert res_cmd.skill_name == "agent_tasks"
    assert "echo hi" in res_cmd.reply
    res_cancel = router.route("வேண்டாம்")
    assert res_cancel.control_action == "cancelled"


def test_system_apps_open_close_folder_and_app(tmp_path: Path) -> None:
    cfg, responses, _ = _build_ctx(tmp_path=tmp_path)
    skills = load_skills()
    router = Router(skills=skills, cfg=cfg, responses=responses)

    sample_dir = tmp_path / "MyProjects"
    sample_dir.mkdir()

    with patch("skills.system_apps._open_path") as mock_open:
        with patch.dict("skills.system_apps.FOLDER_MAP", {"myprojects": sample_dir}):
            res_open = router.route("myprojects folder open pannu")
            assert res_open.skill_name == "system_apps"
            assert res_open.reply_lang == "ta"
            mock_open.assert_called_once_with(sample_dir)

    with patch("skills.system_apps._close_folder_window", return_value=1) as mock_close:
        res_close = router.route("close downloads folder")
        assert res_close.skill_name == "system_apps"
        assert "closed" in res_close.reply.lower()
        mock_close.assert_called_once()

    with patch("skills.system_apps.subprocess.Popen") as mock_popen:
        res_known = router.route("open spotify")
        assert res_known.skill_name == "system_apps"
        assert "spotify" in res_known.reply.lower()
        mock_popen.assert_called_once()

    with patch("skills.system_apps._open_dynamic_app", return_value=True) as mock_dyn_open:
        res_app = router.route("open blender")
        assert res_app.skill_name == "system_apps"
        assert "blender" in res_app.reply.lower()
        mock_dyn_open.assert_called_once_with("blender")

    # Ensure YouTube route still wins over generic 'open'
    with patch("skills.youtube_open.webbrowser.open"):
        res_yt = router.route("open youtube")
        assert res_yt.skill_name == "youtube_open"
