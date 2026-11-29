from __future__ import annotations

import html
import streamlit as st

from backend.models import ProtectionMode

PROTECTION_LABELS: dict[ProtectionMode, str] = {
    "none": "Unmasked Outdoors",
    "n95": "Well-Fitted N95 Mask",
    "indoors_open": "Indoors (Windows Open)",
    "indoors_closed": "Indoors (Windows Closed)",
    "indoors_basic_purifier": "Indoors + Basic Purifier",
    "indoors_hepa": "Indoors + HEPA Purifier",
}

QUICK_LIVE_CITIES: list[dict] = [
    {"label": "Delhi (Live)", "name": "Delhi NCR", "lat": 28.6139, "lon": 77.2090},
    {"label": "Gurugram", "name": "Gurugram, Haryana", "lat": 28.4595, "lon": 77.0266},
    {"label": "Mumbai (Live)", "name": "Mumbai, Maharashtra", "lat": 19.0760, "lon": 72.8777},
    {"label": "Bengaluru (Live)", "name": "Bengaluru, Karnataka", "lat": 12.9716, "lon": 77.5946},
    {"label": "Pune", "name": "Pune, Maharashtra", "lat": 18.5204, "lon": 73.8567},
    {"label": "Kolkata", "name": "Kolkata, West Bengal", "lat": 22.5726, "lon": 88.3639},
    {"label": "London", "name": "London, UK", "lat": 51.5072, "lon": -0.1276},
]

TOUR_STEPS: dict[int, tuple[str, str]] = {
    1: (
        "0–15s · Baseline Problem",
        "Delhi NCR Two-Wheeler Commuter breathes 1,270 µg/day (~2.9 cig-eq.) — Over the 650 µg budget.",
    ),
    2: (
        "15–30s · Smart Swaps (−51%)",
        "Midday 1:00 PM run + N95 commute + midday vent & HEPA cuts intake to 620 µg (Within Budget).",
    ),
    3: (
        "30–45s · Hinglish Grounded Coach",
        "Grounded coach answered in Hinglish citing exact peak (240 µg/m³) & 1:00 PM window from JSON.",
    ),
    4: (
        "45–60s · Opt-In Phone/Calendar Alerts",
        "Evening peak alert preview + downloadable recurring .ICS phone calendar reminders ready.",
    ),
}


def inject_custom_styles() -> None:
    """Inject editorial AirBudget card and pill CSS styles."""
    st.markdown(
        """
<style>
.air-hero-card {
  background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
  border: 1px solid #e2e8f0;
  border-top: 4px solid #0d9488;
  border-radius: 12px;
  padding: 18px 20px;
  margin-bottom: 12px;
}
.air-hero-card.over {
  border-top-color: #d97706;
}
.air-pill {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  background: #f0fdfa;
  color: #115e59;
  border: 1px solid #99f6e4;
  margin-right: 6px;
  margin-bottom: 4px;
}
.air-pill.amber {
  background: #fffbeb;
  color: #92400e;
  border-color: #fde68a;
}
.air-pill.red {
  background: #fef2f2;
  color: #991b1b;
  border-color: #fecaca;
}
</style>
""",
        unsafe_allow_html=True,
    )


def render_header_badges(coach_mode_badge: str, aq_mode_badge: str) -> None:
    """Render escaped architecture status pills under the page title."""
    safe_coach = html.escape(coach_mode_badge)
    safe_aq = html.escape(aq_mode_badge)
    st.markdown(
        f"""
        <div style="margin-bottom:6px;">
          <span class="air-pill">🧠 {safe_coach}</span>
          <span class="air-pill amber">🌍 {safe_aq}</span>
          <span class="air-pill">⚙️ Python Deterministic Dose Engine</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero_card(
    *,
    location_name: str,
    lat: float,
    lon: float,
    live_source: str,
    sync_text: str,
    now_label: str,
    now_aqi: int,
    now_pm25: float,
    displayed_dose: int,
    daily_target_ug: int,
    is_over: bool,
    swaps_applied: bool,
    savings_pct: int,
    savings_ug: int,
    cig_text: str,
    driver_text: str,
    avg_pm25_day: int,
) -> None:
    """Render the escaped Hero PM2.5 Air Budget KPI card."""
    safe_loc = html.escape(location_name)
    safe_src = html.escape(f"{live_source}{sync_text}")
    safe_now = html.escape(now_label)
    safe_cig = html.escape(cig_text)
    safe_driver = html.escape(driver_text)

    status_pill = (
        f"<span class='air-pill red'>⚠️ Over Daily Limit ({daily_target_ug} µg)</span>"
        if is_over
        else f"<span class='air-pill'>✅ Within Daily Budget ({daily_target_ug} µg)</span>"
    )
    savings_pill = (
        f"<span class='air-pill'>−{savings_pct}% (−{savings_ug} µg saved)</span>"
        if swaps_applied and savings_ug > 0
        else ""
    )

    st.markdown(
        f"""
        <div class="air-hero-card {'over' if is_over else ''}">
          <div style="margin-bottom:8px;">
            <span class="air-pill">📍 {safe_loc} ({lat:.2f}°, {lon:.2f}°)</span>
            <span class="air-pill amber">{safe_src}</span>
            <span class="air-pill amber">Now ({safe_now}): AQI {now_aqi} · {now_pm25} µg/m³</span>
            {status_pill}
          </div>
          <div style="font-size:44px;font-weight:700;line-height:1.1;
                      color:{'#92400e' if is_over else '#115e59'};margin:6px 0;">
            {displayed_dose:,} µg
            <span style="font-size:15px;font-weight:600;vertical-align:middle;margin-left:8px;">{savings_pill}</span>
          </div>
          <div style="margin-top:8px;">
            <span class="air-pill {'amber' if is_over else ''}">🔥 {safe_cig}</span>
            <span class="air-pill">{safe_driver}</span>
            <span class="air-pill">24h Avg PM2.5: {avg_pm25_day} µg/m³</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
