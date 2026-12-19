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


def test_new_seven_features(tmp_path: Path) -> None:
    from core.monitor import ProactiveMonitor
    from skills.offline_voice import detect_piper_setup

    cfg, responses, _ = _build_ctx(tmp_path=tmp_path)
    skills = load_skills()
    monitor = ProactiveMonitor(cfg, responses)
    router = Router(skills=skills, cfg=cfg, responses=responses, monitor=monitor)

    # 1. Document / PDF skill
    doc_file = tmp_path / "project_plan.txt"
    doc_file.write_text("JARVIS is a Tamil-first voice assistant built in Python.", encoding="utf-8")
    with patch("skills.document_skill._search_roots", return_value=[tmp_path]):
        doc_res = router.route("summarize document project_plan")
        assert doc_res.skill_name == "document"
        assert "JARVIS" in doc_res.reply

    # 2. Browser automation skill
    with patch("skills.browser_auto._fetch_rendered_text", return_value=("Example", "Python 3.12 features")):
        br_res = router.route("extract from https://example.com")
        assert br_res.skill_name == "browser_auto"
        assert "Python 3.12" in br_res.reply

    # 3. Proactive monitor
    low_bat = MagicMock(percent=15, power_plugged=False)
    with patch("core.monitor.psutil.sensors_battery", return_value=low_bat), patch(
        "core.monitor.psutil.cpu_percent", return_value=10.0
    ), patch("core.monitor.ProactiveMonitor.check_internet", return_value=True):
        alerts = monitor.check_once(lang="ta")
        assert len(alerts) == 1 and "பேட்டரி" in alerts[0]
    mon_off = router.route("disable monitor")
    assert mon_off.skill_name == "monitor" and monitor.enabled is False

    # 4. Routines / macros
    with patch("skills.routines.apps_handle") as mock_apps, patch("skills.routines.hw_handle") as mock_hw:
        rt_res = router.route("coding mode on pannu")
        assert rt_res.skill_name == "routines"
        assert mock_apps.call_count == 2
        mock_hw.assert_called_once()

    # 5. Email reader + confirmed smart reply
    cfg["api_keys"]["gmail_address"] = "test@gmail.com"
    cfg["api_keys"]["gmail_app_password"] = "abcd efgh ijkl mnop"
    unread_mock = [{"from_name": "Ravi", "from_addr": "ravi@example.com", "subject": "Meeting"}]
    with patch("skills.email_reader._fetch_unread", return_value=unread_mock):
        em_res = router.route("check my emails")
        assert em_res.skill_name == "email_reader"
        assert "Ravi" in em_res.reply
        rep_res = router.route("reply to latest email saying I will join at 5")
        assert "ravi@example.com" in rep_res.reply
        cancel_res = router.route("no")
        assert cancel_res.control_action == "cancelled"

    # 6. Offline Tamil Piper voice auto-discovery
    voices_dir = tmp_path / "voices"
    voices_dir.mkdir()
    (voices_dir / "piper.exe").write_text("", encoding="utf-8")
    (voices_dir / "ta_IN-valluvar.onnx").write_text("", encoding="utf-8")
    with patch("skills.offline_voice.VOICES_DIR", voices_dir):
        exe, model = detect_piper_setup(cfg)
        assert exe.endswith("piper.exe") and model.endswith("ta_IN-valluvar.onnx")
        ov_res = router.route("check offline voice")
        assert ov_res.skill_name == "offline_voice"
        assert "ta_IN-valluvar.onnx" in ov_res.reply

    # 7. YouTube transcript summarizer
    with patch("skills.youtube_summary._fetch_transcript_text", return_value="Today we learn Tamil NLP in Python."):
        yt_sum = router.route("summarize youtube video https://youtu.be/dQw4w9WgXcQ")
        assert yt_sum.skill_name == "youtube_summary"
        assert "Tamil NLP" in yt_sum.reply


def test_new_eight_features(tmp_path: Path) -> None:
    from datetime import datetime
    from skills.clipboard_history import record_clipboard_item
    from skills.duplicate_finder import find_duplicates
    from skills.personal_dates import get_todays_alerts

    cfg, responses, _ = _build_ctx(tmp_path=tmp_path)
    db_path = Path(cfg["database"]["path"])
    skills = load_skills()
    router = Router(skills=skills, cfg=cfg, responses=responses)

    # 1. Screen-Click & Visual Agent
    fake_det = [([(100, 200), (180, 200), (180, 240), (100, 240)], "Save", 0.99)]
    mock_reader = MagicMock()
    mock_reader.readtext.return_value = fake_det
    with patch("skills.screen_agent._get_reader", return_value=mock_reader), patch(
        "skills.screen_agent.ImageGrab.grab", return_value=MagicMock()
    ), patch("skills.screen_agent.pyautogui.click") as mock_click:
        sc_res = router.route("click Save")
        assert sc_res.skill_name == "screen_agent"
        mock_click.assert_called_once_with(140, 220)

    # 2. Telegram remote control (unconfigured prompt + mocked start/stop)
    tg_unconf = router.route("start telegram bot")
    assert tg_unconf.skill_name == "telegram_remote"
    assert "TELEGRAM_BOT_TOKEN" in tg_unconf.reply
    cfg["api_keys"]["telegram_bot_token"] = "dummy-token"
    with patch("skills.telegram_remote.TelegramBotBridge.start") as mock_tg_start:
        tg_start = router.route("start telegram bot")
        assert "started" in tg_start.reply.lower()
        mock_tg_start.assert_called_once()
    tg_stop = router.route("stop telegram bot")
    assert "stopped" in tg_stop.reply.lower()

    # 3. Clipboard history
    assert record_clipboard_item(db_path, "https://example.com/snippet1") is True
    assert record_clipboard_item(db_path, "https://example.com/snippet1") is False
    assert record_clipboard_item(db_path, "second copied item") is True
    with patch("skills.clipboard_history.start_clipboard_watcher"), patch(
        "skills.clipboard_history.pyperclip.paste", return_value=""
    ), patch("skills.clipboard_history.pyperclip.copy") as mock_copy:
        ch_list = router.route("clipboard history")
        assert ch_list.skill_name == "clipboard_history"
        assert "second copied item" in ch_list.reply
        ch_rest = router.route("paste clipboard 2")
        mock_copy.assert_called_with("https://example.com/snippet1")
        assert "restored" in ch_rest.reply.lower()

    # 4. Pomodoro focus timer
    pomo_start = router.route("focus mode 25")
    assert pomo_start.skill_name == "pomodoro"
    assert "25" in pomo_start.reply
    pomo_stat = router.route("pomodoro status")
    assert "focus" in pomo_stat.reply.lower()
    pomo_stop = router.route("stop focus mode")
    assert "stopped" in pomo_stop.reply.lower()

    # 5. Expense & budget tracker
    ex_ta = router.route("இன்று டீக்கு 30 ரூபாய் செலவு")
    assert ex_ta.skill_name == "expense_tracker"
    assert "முப்பது" in ex_ta.reply
    ex_en = router.route("spent 120 on lunch")
    assert "120" in ex_en.reply
    ex_sum = router.route("monthly expenses")
    assert "150" in ex_sum.reply

    # 6. Meeting recorder (mocked audio capture)
    with patch("skills.meeting_notes._RECORDER.start") as mock_rec_start:
        mt_start = router.route("record meeting")
        assert mt_start.skill_name == "meeting_notes"
        mock_rec_start.assert_called_once()

    # 7. Personal dates / birthdays
    today_mmdd = datetime.now().strftime("%m-%d")
    bd_res = router.route(f"add birthday Ravi {today_mmdd}")
    assert bd_res.skill_name == "personal_dates"
    assert "Ravi" in bd_res.reply
    alerts = get_todays_alerts(db_path, lang="ta")
    assert len(alerts) == 1 and "Ravi" in alerts[0]

    # 8. Duplicate file finder + confirmed deletion
    d_root = tmp_path / "dl"
    d_root.mkdir()
    (d_root / "orig.txt").write_text("identical content 12345", encoding="utf-8")
    (d_root / "copy.txt").write_text("identical content 12345", encoding="utf-8")
    dups = find_duplicates([d_root])
    assert len(dups) == 1
    with patch("skills.duplicate_finder._target_roots", return_value=[d_root]):
        df_find = router.route("find duplicate files")
        assert df_find.skill_name == "duplicate_finder"
        assert "1" in df_find.reply
        df_confirm = router.route("clean duplicate files")
        assert "yes" in df_confirm.reply.lower()
        df_cancel = router.route("no")
        assert df_cancel.control_action == "cancelled"
        assert (d_root / "copy.txt").exists()


def test_contacts_and_name_based_whatsapp_email(tmp_path: Path) -> None:
    cfg, responses, _ = _build_ctx(tmp_path=tmp_path)
    skills = load_skills()
    router = Router(skills=skills, cfg=cfg, responses=responses)

    # Save contact phone & email
    c_phone = router.route("save contact Ravi +919876543210")
    assert c_phone.skill_name == "contacts"
    assert "Ravi" in c_phone.reply
    c_email = router.route("save contact Ravi ravi@example.com")
    assert "ravi@example.com" in c_email.reply

    # Send WhatsApp by name (English & Tanglish) — must ask confirmation with phone & message
    wa_en = router.route("send whatsapp to Ravi saying I will reach at 5")
    assert wa_en.skill_name == "whatsapp"
    assert "+919876543210" in wa_en.reply
    assert "I will reach at 5" in wa_en.reply
    assert router.route("no").control_action == "cancelled"

    wa_tg = router.route("Ravi ku vanakkam nu whatsapp anuppu")
    assert wa_tg.skill_name == "whatsapp"
    assert "+919876543210" in wa_tg.reply
    assert "vanakkam" in wa_tg.reply.lower()
    assert router.route("வேண்டாம்").control_action == "cancelled"

    # Send Email by name — resolves ravi@example.com
    cfg["api_keys"]["gmail_address"] = "me@gmail.com"
    cfg["api_keys"]["gmail_app_password"] = "abcd efgh ijkl mnop"
    em_res = router.route("send email to Ravi saying Meeting at 6")
    assert em_res.skill_name == "email"
    assert "ravi@example.com" in em_res.reply
    assert router.route("no").control_action == "cancelled"


def test_coding_assistant_skill(tmp_path: Path) -> None:
    cfg, responses, _ = _build_ctx(tmp_path=tmp_path)
    skills = load_skills()
    mock_brain = MagicMock()
    mock_brain.respond.return_value = (
        "Fixed missing colon.\n```python\ndef hi():\n    return 1\n```",
        None,
    )
    router = Router(skills=skills, cfg=cfg, responses=responses, brain=mock_brain)

    # 1. Regex instant pattern
    with patch("skills.coding_assistant.pyperclip.copy") as mock_copy:
        rx_res = router.route("regex for email")
        assert rx_res.skill_name == "coding_assistant"
        assert "@" in rx_res.reply
        mock_copy.assert_called_once()

    # 2. Debug code from clipboard
    with patch("skills.coding_assistant.pyperclip.paste", return_value="def hi()\n return 1"), patch(
        "skills.coding_assistant.pyperclip.copy"
    ) as mock_copy:
        dbg_res = router.route("debug code")
        assert dbg_res.skill_name == "coding_assistant"
        mock_copy.assert_called_with("def hi():\n    return 1")

    # 3. Project scaffolder
    with patch("skills.coding_assistant._scaffold_python_project", return_value=tmp_path / "MyApp"):
        sc_res = router.route("create python project MyApp")
        assert sc_res.skill_name == "coding_assistant"
        assert "MyApp" in sc_res.reply

    # 4. Run script confirmation gate
    run_res = router.route("run script demo.py")
    assert run_res.skill_name == "coding_assistant"
    assert "demo.py" in run_res.reply
    assert router.route("no").control_action == "cancelled"
