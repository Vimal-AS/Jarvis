"""Network info skill: internet speed test (speedtest-cli) & IP/location (ipapi.co)."""

from __future__ import annotations

import logging
from typing import Any

import requests

from core.lang_utils import float_to_tamil, get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.network_info")


def _run_speed_test(lang: str, responses: dict[str, Any]) -> str:
    import speedtest

    st = speedtest.Speedtest(secure=True)
    st.get_best_server()
    dl_mbps = round(st.download() / 1_000_000, 1)
    ul_mbps = round(st.upload() / 1_000_000, 1)
    ping_ms = round(st.results.ping, 0)

    dl_s = str(dl_mbps)
    ul_s = str(ul_mbps)
    ping_s = str(int(ping_ms))
    return get_response(
        responses,
        "network.speed_result",
        lang,
        download=dl_s,
        upload=ul_s,
        ping=ping_s,
        download_ta=float_to_tamil(dl_s),
        upload_ta=float_to_tamil(ul_s),
        ping_ta=float_to_tamil(ping_s),
    )


def _get_ip_location(lang: str, responses: dict[str, Any]) -> str:
    for url in ("https://ipapi.co/json/", "https://ipinfo.io/json"):
        try:
            resp = requests.get(url, timeout=6, headers={"User-Agent": "JARVIS/1.0"})
            resp.raise_for_status()
            data = resp.json()
            ip = data.get("ip", "Unknown")
            city = data.get("city", "Unknown")
            country = data.get("country_name") or data.get("country") or ""
            return get_response(
                responses,
                "network.ip_result",
                lang,
                ip=ip,
                city=city,
                country=country,
            )
        except Exception:
            continue
    return get_response(responses, "network.offline", lang)


def handle(query: str, context: dict[str, Any]) -> str:
    """Run an internet speed test or return public IP and location."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    lowered = query.lower()

    try:
        if any(w in lowered for w in ("speed", "வேகம்", "ஸ்பீட்")):
            return _run_speed_test(lang, responses)
        return _get_ip_location(lang, responses)
    except Exception as exc:
        msg = str(exc).lower()
        if "connect" in msg or "network" in msg or "timeout" in msg:
            return get_response(responses, "network.offline", lang)
        logger.exception("Network info skill failed: %s", exc)
        return get_response(responses, "network.error", lang)


def register() -> SkillSpec:
    """Register internet speed test and IP/location plugin."""
    return SkillSpec(
        name="network_info",
        description="Test internet speed or look up public IP address and location.",
        keywords={
            "ta": ["இணைய வேகம்", "இன்டர்நெட் ஸ்பீட்", "என் ஐபி", "ஐபி முகவரி", "என் இருப்பிடம்"],
            "tanglish": ["internet speed", "speed test", "en ip", "my ip", "ip address"],
            "en": ["internet speed", "speed test", "speedtest", "my ip", "ip address", "my location"],
        },
        handler=handle,
        priority=2,
    )
