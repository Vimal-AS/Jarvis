"""System hardware skill: volume, brightness, screenshot, battery, CPU/RAM/disk, wifi/BT, webcam."""

from __future__ import annotations

from datetime import datetime
import logging
import os
import re
import subprocess
import sys
from typing import Any

from PIL import ImageGrab
import psutil

from core.config import NOTES_DIR
from core.lang_utils import get_response, number_to_tamil
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.system_hardware")


def _adjust_volume(query: str, lang: str, responses: dict[str, Any]) -> str:
    lowered = query.lower()
    if sys.platform == "win32":
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = interface.QueryInterface(IAudioEndpointVolume)

        if "unmute" in lowered or "அன்மியூட்" in lowered:
            vol.SetMute(0, None)
            return get_response(responses, "hardware.unmuted", lang)
        if "mute" in lowered or "மியூட்" in lowered:
            vol.SetMute(1, None)
            return get_response(responses, "hardware.muted", lang)

        pct_match = re.search(r"\b(\d{1,3})\b", lowered)
        if pct_match:
            level = max(0, min(100, int(pct_match.group(1))))
            vol.SetMasterVolumeLevelScalar(level / 100.0, None)
        else:
            cur = vol.GetMasterVolumeLevelScalar()
            delta = 0.15 if any(w in lowered for w in ("up", "increase", "அதிகரி", "ஏற்று", "kootu")) else -0.15
            level = int(round(max(0.0, min(1.0, cur + delta)) * 100))
            vol.SetMasterVolumeLevelScalar(level / 100.0, None)

        return get_response(
            responses,
            "hardware.volume_set",
            lang,
            level=number_to_tamil(level) if lang == "ta" else str(level),
        )
    return get_response(responses, "system.error_generic", lang)


def _adjust_brightness(query: str, lang: str, responses: dict[str, Any]) -> str:
    import screen_brightness_control as sbc

    lowered = query.lower()
    pct_match = re.search(r"\b(\d{1,3})\b", lowered)
    if pct_match:
        level = max(5, min(100, int(pct_match.group(1))))
    else:
        cur_list = sbc.get_brightness()
        cur = int(cur_list[0]) if isinstance(cur_list, list) and cur_list else 50
        delta = 15 if any(w in lowered for w in ("up", "increase", "அதிகரி", "ஏற்று", "kootu")) else -15
        level = max(5, min(100, cur + delta))
    sbc.set_brightness(level)
    return get_response(
        responses,
        "hardware.brightness_set",
        lang,
        level=number_to_tamil(level) if lang == "ta" else str(level),
    )


def _take_screenshot(lang: str, responses: dict[str, Any]) -> str:
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = NOTES_DIR / f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    img = ImageGrab.grab()
    img.save(str(out_path))
    return get_response(responses, "hardware.screenshot_saved", lang, path=str(out_path))


def _take_webcam_photo(lang: str, responses: dict[str, Any]) -> str:
    import cv2

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return get_response(responses, "hardware.camera_unavailable", lang)
    try:
        ret, frame = cap.read()
        if not ret or frame is None:
            return get_response(responses, "hardware.camera_unavailable", lang)
        NOTES_DIR.mkdir(parents=True, exist_ok=True)
        out_path = NOTES_DIR / f"cam_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        cv2.imwrite(str(out_path), frame)
        return get_response(responses, "hardware.photo_saved", lang, path=str(out_path))
    finally:
        cap.release()


def _connectivity_status(query: str, lang: str, responses: dict[str, Any]) -> str:
    lowered = query.lower()
    if "bluetooth" in lowered or "ப்ளூடூத்" in lowered:
        if sys.platform == "win32":
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(Get-PnpDevice -Class Bluetooth | Where-Object {$_.Status -eq 'OK'}).Count"],
                capture_output=True,
                text=True,
                timeout=6,
            )
            count = (proc.stdout or "0").strip()
            enabled = count.isdigit() and int(count) > 0
            state = ("இயக்கத்தில் உள்ளது" if lang == "ta" else "enabled") if enabled else ("முடக்கப்பட்டுள்ளது" if lang == "ta" else "disabled or unavailable")
            return get_response(responses, "hardware.bluetooth_status", lang, state=state)
    if sys.platform == "win32":
        proc = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True,
            text=True,
            timeout=6,
        )
        out = proc.stdout or ""
        ssid_match = re.search(r"^\s*SSID\s*:\s*(.+)$", out, flags=re.MULTILINE)
        if ssid_match:
            return get_response(responses, "hardware.wifi_connected", lang, ssid=ssid_match.group(1).strip())
        return get_response(responses, "hardware.wifi_disconnected", lang)
    return get_response(responses, "system.error_generic", lang)


def handle(query: str, context: dict[str, Any]) -> str:
    """Handle volume, brightness, screenshot, battery, CPU/RAM/disk, wifi/BT, and webcam photo."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("volume", "mute", "unmute", "சத்தம்", "வால்யூம்", "மியூட்")):
            return _adjust_volume(query, lang, responses)

        if any(w in lowered for w in ("brightness", "வெளிச்சம்", "பிரகாசம்")):
            return _adjust_brightness(query, lang, responses)

        if any(w in lowered for w in ("screenshot", "ஸ்கிரீன்ஷாட்", "திரை படம்")):
            return _take_screenshot(lang, responses)

        if any(w in lowered for w in ("webcam", "camera photo", "take a photo", "take photo", "கேமரா படம்", "புகைப்படம் எடு", "செல்ஃபி")):
            return _take_webcam_photo(lang, responses)

        if any(w in lowered for w in ("wifi", "wi-fi", "bluetooth", "வைஃபை", "ப்ளூடூத்")):
            return _connectivity_status(query, lang, responses)

        if any(w in lowered for w in ("battery", "பேட்டரி", "சார்ஜ்")):
            bat = psutil.sensors_battery()
            if bat is None:
                return get_response(responses, "hardware.no_battery", lang)
            pct = int(round(bat.percent))
            plugged = ("சார்ஜ் ஆகிறது" if lang == "ta" else "charging") if bat.power_plugged else ("சார்ஜரில் இல்லை" if lang == "ta" else "on battery")
            return get_response(
                responses,
                "hardware.battery",
                lang,
                percent=number_to_tamil(pct) if lang == "ta" else str(pct),
                status=plugged,
            )

        # CPU / RAM / Disk stats
        cpu = int(round(psutil.cpu_percent(interval=0.3)))
        ram = int(round(psutil.virtual_memory().percent))
        disk_root = "C:\\" if os.name == "nt" else "/"
        disk = int(round(psutil.disk_usage(disk_root).percent))
        return get_response(
            responses,
            "hardware.stats",
            lang,
            cpu=number_to_tamil(cpu) if lang == "ta" else str(cpu),
            ram=number_to_tamil(ram) if lang == "ta" else str(ram),
            disk=number_to_tamil(disk) if lang == "ta" else str(disk),
        )
    except Exception as exc:
        logger.exception("Hardware skill failed: %s", exc)
        return get_response(responses, "system.error_generic", lang)


def register() -> SkillSpec:
    """Register system hardware control and stats plugin."""
    return SkillSpec(
        name="system_hardware",
        description="Control volume/brightness, take screenshots or webcam photos, check battery, CPU/RAM/disk, Wi-Fi/Bluetooth.",
        keywords={
            "ta": [
                "சத்தம் அதிகரி", "சத்தம் குறை", "வால்யூம்", "மியூட்", "வெளிச்சம்",
                "ஸ்கிரீன்ஷாட்", "பேட்டரி", "சிபியு", "ரேம்", "வைஃபை", "ப்ளூடூத்", "புகைப்படம் எடு",
            ],
            "tanglish": ["volume kootu", "volume korai", "screenshot edu", "battery evlo", "wifi status"],
            "en": [
                "volume up", "volume down", "set volume", "mute", "unmute",
                "brightness", "take screenshot", "screenshot", "battery",
                "cpu usage", "ram usage", "disk usage", "system stats",
                "wifi status", "bluetooth status", "webcam photo", "take a photo",
            ],
        },
        handler=handle,
        priority=2,
    )
