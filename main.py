"""JARVIS Tamil-First Voice Assistant — Entry Point."""

from __future__ import annotations

import argparse
import logging
import threading

from core.brain import Brain
from core.config import ensure_utf8_environment, load_config, load_responses, setup_logging
from core.lang_utils import get_response
from core.listener import Listener
from core.memory import Memory
from core.monitor import ProactiveMonitor
from core.router import Router
from core.speaker import Speaker
from skills import load_skills


def build_runtime(lang_override: str | None = None) -> tuple[dict, dict, Speaker, Listener, Router]:
    """Initialize config, logging, memory, brain, speaker, listener, skills, and router."""
    ensure_utf8_environment()
    cfg = load_config()
    if lang_override in ("ta", "en"):
        cfg.setdefault("language", {})["default"] = lang_override
    responses = load_responses()
    setup_logging(cfg)

    memory = Memory(cfg)
    brain = Brain(cfg, responses, memory)

    speaker = Speaker(cfg, responses)
    listener = Listener(cfg)
    speaker.set_interrupt_watcher_factory(
        listener.create_barge_in_watcher(speaker.interrupt_words)
    )

    monitor = ProactiveMonitor(cfg, responses, speaker=speaker)
    skills = load_skills()
    router = Router(
        skills=skills,
        cfg=cfg,
        responses=responses,
        brain=brain,
        memory=memory,
        speaker=speaker,
        listener=listener,
        monitor=monitor,
    )
    return cfg, responses, speaker, listener, router


def run_loop(
    mode: str,
    lang_override: str | None = None,
    once: bool = False,
    with_gui: bool = False,
    open_browser: bool = True,
    app_window: bool = False,
    port_override: int | None = None,
) -> int:
    """Run the JARVIS core interaction loop (with optional HUD GUI and system tray)."""
    logger = logging.getLogger("jarvis.main")
    cfg, responses, speaker, listener, router = build_runtime(lang_override)

    if port_override:
        cfg.setdefault("gui", {})["port"] = port_override

    stop_event = threading.Event()
    hud_server = None
    tray = None
    if router.monitor is not None and not once:
        router.monitor.start()
        try:
            from skills.clipboard_history import start_clipboard_watcher

            start_clipboard_watcher(cfg)
        except Exception:
            pass

    if with_gui:
        import time
        import webbrowser
        from gui.server import JarvisHUDServer
        from gui.tray import JarvisTray

        hud_server = JarvisHUDServer(cfg, responses, speaker, listener, router)
        hud_server.start_background()
        hud_url = f"http://{hud_server.host}:{hud_server.port}"
        if cfg.get("gui", {}).get("tray_enabled", True):
            tray = JarvisTray(
                hud_url=hud_url,
                listener=listener,
                speaker=speaker,
                router=router,
                hud_server=hud_server,
                on_exit=stop_event.set,
            )
            tray.start_background()
        if open_browser and cfg.get("gui", {}).get("open_browser", True):
            time.sleep(0.15)
            if app_window:
                from gui.app_window import open_app_window

                open_app_window(hud_url)
            else:
                webbrowser.open(hud_url)
        print(f"[HUD] Iron Man HUD running at {hud_url}")

    assistant_name = cfg.get("assistant", {}).get("name", "JARVIS")
    print("=" * 60)
    print(f"{assistant_name} (Tamil-First) | Mode: {mode} | Default Lang: {router.active_lang}")
    print(f"Loaded skills: {', '.join(s.name for s in router.skills) or 'none'}")
    print("Say 'நிறுத்து' / 'stop' or press Esc to interrupt speech. Ctrl+C to exit.")
    print("=" * 60)

    greeting = get_response(responses, "system.startup", router.active_lang)
    print(f"[JARVIS] {greeting}")
    if hud_server is not None:
        hud_server.add_transcript("jarvis", greeting, lang=router.active_lang)
    threading.Thread(
        target=speaker.speak,
        args=(greeting, router.active_lang),
        daemon=True,
    ).start()

    try:
        while not stop_event.is_set():
            user_text = ""
            backend = "text"

            if mode == "text":
                try:
                    user_text = input("\n[YOU] > ").strip()
                except EOFError:
                    if with_gui:
                        stop_event.wait(0.5)
                        continue
                    break
            elif mode == "wake":
                print(f"\n[WAITING] Say '{cfg.get('wake_word', {}).get('phrase', 'hey_jarvis')}' (or Ctrl+C)...")
                if not listener.wait_for_wake_word(stop_event=stop_event):
                    break
                ack = get_response(responses, "system.listening", router.active_lang)
                print(f"[JARVIS] {ack}")
                speaker.speak(ack, lang=router.active_lang)
                user_text, backend = listener.listen_once(lang=router.active_lang)
            elif mode == "ptt":
                hotkey = cfg.get("wake_word", {}).get("ptt_hotkey", "ctrl+space")
                print(f"\n[PTT] Press {hotkey.upper()} and speak...")
                if not listener.wait_for_ptt(stop_event=stop_event):
                    break
                print("[MIC] Listening...")
                user_text, backend = listener.listen_once(lang=router.active_lang)
            else:  # "always"
                print("\n[MIC] Listening...")
                user_text, backend = listener.listen_once(lang=router.active_lang)

            if not user_text:
                if mode in ("wake", "ptt") and not stop_event.is_set():
                    msg = get_response(responses, "system.not_understood", router.active_lang)
                    print(f"[JARVIS] {msg}")
                    speaker.speak(msg, lang=router.active_lang)
                if once:
                    break
                continue

            print(f"[YOU ({backend})] {user_text}")
            logger.info("User (%s): %s", backend, user_text)
            if hud_server is not None:
                hud_server.add_transcript("user", user_text, lang=router.active_lang)
                hud_server.set_state("thinking")

            result = router.route(user_text)
            print(f"[JARVIS ({result.reply_lang})] {result.reply}")
            logger.info("JARVIS (%s/%s): %s", result.skill_name, result.reply_lang, result.reply)
            if hud_server is not None:
                hud_server.add_transcript("jarvis", result.reply, lang=result.reply_lang, skill=result.skill_name)
            speaker.speak(result.reply, lang=result.reply_lang)

            if result.should_exit or once:
                break
    except KeyboardInterrupt:
        print()
        bye = get_response(responses, "system.goodbye", router.active_lang)
        print(f"[JARVIS] {bye}")
        speaker.speak(bye, lang=router.active_lang)
    finally:
        if router.monitor is not None:
            router.monitor.stop()
        if hud_server is not None:
            hud_server.stop()
        if tray is not None:
            tray.stop()

    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="JARVIS Tamil-First Voice Assistant")
    parser.add_argument(
        "--mode",
        choices=("wake", "ptt", "always", "text"),
        default=None,
        help="Input trigger mode (defaults to config.yaml wake_word.mode).",
    )
    parser.add_argument(
        "--lang",
        choices=("ta", "en"),
        default=None,
        help="Initial language ('ta' or 'en').",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Process a single command and exit.",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch Iron Man HUD web UI and system tray icon.",
    )
    parser.add_argument(
        "--app-window",
        action="store_true",
        help="Open HUD as a standalone desktop app window (Edge/Chrome --app mode).",
    )
    parser.add_argument(
        "--create-shortcut",
        action="store_true",
        help="Create a JARVIS desktop shortcut with Arc Reactor icon.",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open browser automatically when starting --gui.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Override HUD server port (default 5050).",
    )
    parser.add_argument(
        "--install-autostart",
        action="store_true",
        help="Register JARVIS to start automatically on login.",
    )
    parser.add_argument(
        "--remove-autostart",
        action="store_true",
        help="Remove JARVIS auto-start registration.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.install_autostart:
        from gui.autostart import enable_autostart

        ok, msg = enable_autostart()
        print(msg)
        return 0 if ok else 1
    if args.remove_autostart:
        from gui.autostart import disable_autostart

        ok, msg = disable_autostart()
        print(msg)
        return 0 if ok else 1

    if args.create_shortcut:
        from gui.create_shortcut import create_desktop_shortcut

        ok, msg = create_desktop_shortcut()
        print(msg)
        return 0 if ok else 1

    cfg = load_config()
    mode = args.mode or cfg.get("wake_word", {}).get("mode", "wake")
    return run_loop(
        mode=mode,
        lang_override=args.lang,
        once=args.once,
        with_gui=args.gui,
        open_browser=not args.no_browser,
        app_window=args.app_window,
        port_override=args.port,
    )


if __name__ == "__main__":
    raise SystemExit(main())
