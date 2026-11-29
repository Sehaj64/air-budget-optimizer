from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import List

from .dose_engine import format_hour_label, get_aqi_band
from .models import HourlyForecastPoint, NotificationSlot


def _sanitize_ics_text(value: str) -> str:
    """Strip CR/LF and escape RFC-5545 delimiters to prevent iCalendar header injection."""
    cleaned = re.sub(r"[\r\n]+", " ", value).strip()
    return cleaned.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")


def build_slot_message(
    slot: NotificationSlot,
    hourly: List[HourlyForecastPoint],
    cleanest_window_label: str,
) -> dict:
    parts = slot.time24.split(":")
    hour_int = int(parts[0]) % 24 if parts and parts[0].isdigit() else 8
    minute_int = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    time_display = format_hour_label(hour_int + minute_int / 60.0)

    by_hour = {pt.hour: pt for pt in hourly}
    pt = by_hour.get(hour_int, hourly[0])
    band = get_aqi_band(pt.aqi)

    if slot.id == "morning":
        action = (
            "High morning smog. Shift your walk indoors and pack an N95 for your commute."
            if pt.aqi > 200
            else f"Cleanest window today is {cleanest_window_label}. Plan outdoor chores then."
        )
    elif slot.id == "afternoon":
        action = (
            "Cleanest air of the day. Good time to open windows for 30 minutes or run errands."
            if pt.aqi <= 220
            else "Air remains elevated—keep windows closed and limit outdoor exertion."
        )
    elif slot.id == "evening":
        action = (
            "Evening inversion building. Close balcony doors and keep your Air Budget on track."
            if pt.aqi > 180
            else "Evening commute moderate—wear an N95 if riding on arterial roads."
        )
    else:
        action = (
            "Seal bedroom windows and run your purifier on Low/Sleep mode overnight."
            if pt.aqi > 150
            else "Keep bedroom vents filtered for restful recovery sleep."
        )

    return {
        "slotId": slot.id,
        "slotLabel": slot.label,
        "timeDisplay": time_display,
        "hour": hour_int,
        "aqi": pt.aqi,
        "aqiCategory": band.label,
        "pm25": round(pt.pm25),
        "headline": f"{time_display} · AQI {pt.aqi} ({band.label})",
        "body": f"{time_display} · AQI {pt.aqi} ({band.label}) — {action}",
    }


def generate_ics_calendar(
    city_name: str,
    slots: List[NotificationSlot],
    hourly: List[HourlyForecastPoint],
    cleanest_window_label: str,
) -> str:
    """
    Generate RFC-5545 recurring daily .ics reminders with 0-min VALARM triggers
    so phone lock-screens display AQI check-in alerts even when browser tabs are closed.
    """
    now_utc = datetime.now(timezone.utc)
    dtstamp = now_utc.strftime("%Y%m%dT%H%M%SZ")
    today_str = datetime.now().strftime("%Y%m%d")

    safe_city = _sanitize_ics_text(city_name)
    safe_window = _sanitize_ics_text(cleanest_window_label)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AirBudget Optimizer//PromptWars AQI Alerts//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:AirBudget AQI Check-Ins ({safe_city})",
    ]

    for slot in slots:
        if not slot.enabled:
            continue
        msg = build_slot_message(slot, hourly, safe_window)
        hh, mm = (slot.time24.split(":") + ["00"])[:2]
        hh = hh.zfill(2)
        mm = mm.zfill(2)
        dtstart = f"{today_str}T{hh}{mm}00"
        uid = f"airbudget-{slot.id}-{today_str}@promptwars.local"
        escaped_body = _sanitize_ics_text(msg["body"])
        escaped_headline = _sanitize_ics_text(msg["headline"])

        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{dtstamp}",
                f"DTSTART:{dtstart}",
                "DURATION:PT5M",
                "RRULE:FREQ=DAILY",
                f"SUMMARY:AirBudget · {escaped_headline}",
                f"DESCRIPTION:{escaped_body}",
                "BEGIN:VALARM",
                "TRIGGER:PT0M",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{escaped_body}",
                "END:VALARM",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
