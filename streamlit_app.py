from __future__ import annotations

import json
import os
from datetime import datetime
from typing import List, Optional

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from backend.air_data import (
    fetch_live_google_aq,
    fetch_live_open_meteo,
    get_city_presets,
    get_persona_schedules,
    reverse_geocode_location,
    search_locations,
)
from backend.dose_engine import (
    VENTILATION_RATES_M3_HR,
    evaluate_daily_air_budget,
    format_hour_label,
)
from backend.gemini_coach import (
    COACH_RESPONSE_SCHEMA,
    COACH_SYSTEM_PROMPT,
    ask_gemini_coach,
)
from backend.home_advisor import evaluate_home_advisor
from backend.models import (
    ActivityCategory,
    CoachContextPayload,
    CoachContextSwap,
    HomeAdvisorConfig,
    HourlyForecastPoint,
    NotificationSlot,
    ProtectionMode,
    PurifierTier,
    RoomPresetId,
    ScheduleBlock,
)
from backend.notifications import build_slot_message, generate_ics_calendar

st.set_page_config(
    page_title="AirBudget · Personal Air Budget & Schedule Optimizer",
    page_icon="🌬️",
    layout="wide",
    initial_sidebar_state="expanded",
)

PROTECTION_LABELS: dict[ProtectionMode, str] = {
    "none": "Unmasked Outdoors",
    "n95": "Well-Fitted N95 Mask",
    "indoors_open": "Indoors (Windows Open)",
    "indoors_closed": "Indoors (Windows Closed)",
    "indoors_basic_purifier": "Indoors + Basic Purifier",
    "indoors_hepa": "Indoors + HEPA Purifier",
}

QUICK_LIVE_CITIES = [
    {"label": "Delhi (Live)", "name": "Delhi NCR", "lat": 28.6139, "lon": 77.2090},
    {"label": "Gurugram", "name": "Gurugram, Haryana", "lat": 28.4595, "lon": 77.0266},
    {"label": "Mumbai (Live)", "name": "Mumbai, Maharashtra", "lat": 19.0760, "lon": 72.8777},
    {"label": "Bengaluru (Live)", "name": "Bengaluru, Karnataka", "lat": 12.9716, "lon": 77.5946},
    {"label": "Pune", "name": "Pune, Maharashtra", "lat": 18.5204, "lon": 73.8567},
    {"label": "Kolkata", "name": "Kolkata, West Bengal", "lat": 22.5726, "lon": 88.3639},
    {"label": "London", "name": "London, UK", "lat": 51.5072, "lon": -0.1276},
]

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
.coach-card {
  background: #f8fafc;
  border-left: 4px solid #0d9488;
  padding: 12px 16px;
  border-radius: 0 8px 8px 0;
  margin-bottom: 10px;
}
</style>
""",
    unsafe_allow_html=True,
)


def _get_secret_or_env(key_name: str) -> str:
    env_val = os.environ.get(key_name, "").strip()
    if env_val:
        return env_val
    try:
        return str(st.secrets.get(key_name, "")).strip()
    except Exception:
        return ""


@st.cache_data(ttl=600, show_spinner=False)
def cached_live_air_data(
    lat: float,
    lon: float,
    google_key: str = "",
) -> tuple[Optional[list[dict]], str]:
    """Fetch and cache 24h live air quality for 10 minutes per coordinate."""
    if google_key:
        g_pts = fetch_live_google_aq(lat, lon, google_key)
        if g_pts:
            return [p.model_dump() for p in g_pts], "Live Google AQ 24h"
    om_pts = fetch_live_open_meteo(lat, lon)
    if om_pts:
        return [p.model_dump() for p in om_pts], "Live Open-Meteo 24h"
    return None, "Unavailable"


@st.cache_data(ttl=3600, show_spinner=False)
def cached_reverse_geocode(lat: float, lon: float) -> dict:
    return reverse_geocode_location(lat, lon)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_search_locations(query: str) -> list[dict]:
    return search_locations(query)


def _apply_live_location(lat: float, lon: float, display_name: str, source_tag: str = "") -> bool:
    g_key = st.session_state.get("google_aq_key", "") or _get_secret_or_env("GOOGLE_MAPS_AQ_KEY")
    raw_pts, src_label = cached_live_air_data(round(lat, 3), round(lon, 3), g_key)
    if not raw_pts:
        return False
    st.session_state.live_hourly = [HourlyForecastPoint(**p) for p in raw_pts]
    st.session_state.custom_city_name = display_name
    st.session_state.active_lat = lat
    st.session_state.active_lon = lon
    st.session_state.live_source = f"{src_label}{source_tag}"
    st.session_state.last_synced = datetime.now().strftime("%I:%M %p")
    return True


def _compute_cumulative_series(
    hourly: List[HourlyForecastPoint],
    blocks: list,
) -> list[int]:
    by_hour = {((pt.hour % 24) + 24) % 24: pt for pt in hourly}
    hourly_dose = [0.0] * 24
    for b in blocks:
        steps = max(1, round(b.durationHours * 4))
        step_size = b.durationHours / steps
        for i in range(steps):
            t = b.startHour + (i + 0.5) * step_size
            h = int((t % 24 + 24) % 24)
            pm25 = by_hour.get(h, hourly[0]).pm25 if hourly else 0.0
            hourly_dose[h] += pm25 * b.ventilationRateM3Hr * step_size * b.protectionFactor

    cum: list[int] = []
    running = 0.0
    for h in range(24):
        running += hourly_dose[h]
        cum.append(round(running))
    return cum


def _speak_browser_tts(text: str, lang: str) -> None:
    bcp47 = "hi-IN" if lang in ("hi", "hinglish") else "en-IN"
    safe_text = json.dumps(text)
    components.html(
        f"""
        <script>
        try {{
          if ('speechSynthesis' in window) {{
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance({safe_text});
            u.lang = "{bcp47}";
            u.rate = 1.02;
            window.speechSynthesis.speak(u);
          }}
        }} catch (e) {{}}
        </script>
        """,
        height=0,
    )


def _render_voice_mic_widget() -> None:
    """Browser Web Speech API microphone button that captures spoken EN/HI/Hinglish and reloads with ?voice_q=..."""
    components.html(
        """
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-family:system-ui,-apple-system,sans-serif;">
          <button id="micBtn" type="button" style="
            background:#0f172a;color:#ffffff;border:none;border-radius:8px;
            padding:6px 12px;font-size:12.5px;font-weight:600;cursor:pointer;
            display:inline-flex;align-items:center;gap:6px;
          ">
            🎙️ Speak Question (Voice)
          </button>
          <span id="micStatus" style="font-size:12px;color:#475569;"></span>
        </div>
        <script>
          const micBtn = document.getElementById('micBtn');
          const micStatus = document.getElementById('micStatus');
          const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
          if (!SpeechRec) {
            micBtn.style.display = 'none';
            micStatus.textContent = 'Type your question below (Voice Mic works in Chrome/Edge).';
          } else {
            micBtn.addEventListener('click', () => {
              const rec = new SpeechRec();
              rec.lang = 'en-IN';
              rec.interimResults = false;
              rec.maxAlternatives = 1;
              micBtn.disabled = true;
              micBtn.textContent = '🔴 Listening...';
              micStatus.textContent = 'Speak in English, Hindi, or Hinglish...';
              rec.onresult = (event) => {
                const transcript = event.results?.[0]?.[0]?.transcript || '';
                if (!transcript) return;
                micStatus.textContent = 'Heard: "' + transcript + '"';
                try {
                  const u = new URL(window.parent.location.href);
                  u.searchParams.set('voice_q', transcript);
                  window.parent.location.assign(u.toString());
                  return;
                } catch (e) {}
                try {
                  const u = new URL(window.top.location.href);
                  u.searchParams.set('voice_q', transcript);
                  window.top.location.assign(u.toString());
                } catch (e) {}
              };
              rec.onerror = () => {
                micBtn.disabled = false;
                micBtn.textContent = '🎙️ Speak Question (Voice)';
                micStatus.textContent = 'Mic error or permission denied — type below instead.';
              };
              rec.onend = () => {
                micBtn.disabled = false;
                micBtn.textContent = '🎙️ Speak Question (Voice)';
              };
              rec.start();
            });
          }
        </script>
        """,
        height=40,
    )


def _render_gps_locator_button() -> None:
    """
    Browser-native GPS geolocation button with automatic browser-IP fallback.
    Navigates top/parent URL with ?lat=...&lon=...&locsrc=gps|ip so Streamlit loads live local AQI.
    """
    components.html(
        """
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-family:system-ui,-apple-system,sans-serif;">
          <button id="gpsBtn" type="button" style="
            background:#0d9488;color:#ffffff;border:none;border-radius:8px;
            padding:8px 14px;font-size:13.5px;font-weight:600;cursor:pointer;
            display:inline-flex;align-items:center;gap:6px;box-shadow:0 1px 2px rgba(0,0,0,0.08);
          ">
            📍 Use My Live GPS Location
          </button>
          <span id="gpsStatus" style="font-size:12.5px;color:#475569;"></span>
        </div>
        <script>
          const btn = document.getElementById('gpsBtn');
          const status = document.getElementById('gpsStatus');

          function applyCoords(lat, lon, src) {
            const latStr = Number(lat).toFixed(4);
            const lonStr = Number(lon).toFixed(4);
            let targetUrl = '';
            try {
              const u = new URL(window.parent.location.href);
              u.searchParams.set('lat', latStr);
              u.searchParams.set('lon', lonStr);
              u.searchParams.set('locsrc', src);
              targetUrl = u.toString();
              window.parent.location.assign(targetUrl);
              return;
            } catch (e) {}
            try {
              const u = new URL(window.top.location.href);
              u.searchParams.set('lat', latStr);
              u.searchParams.set('lon', lonStr);
              u.searchParams.set('locsrc', src);
              targetUrl = u.toString();
              window.top.location.assign(targetUrl);
              return;
            } catch (e) {}
            const fallbackHref = '?lat=' + encodeURIComponent(latStr) + '&lon=' + encodeURIComponent(lonStr) + '&locsrc=' + encodeURIComponent(src);
            status.innerHTML = '<a target="_top" href="' + fallbackHref + '" style="color:#0d9488;font-weight:600;">Click to load detected location (' + latStr + ', ' + lonStr + ') →</a>';
          }

          async function fallbackIpLocation() {
            status.textContent = 'GPS unavailable in frame — checking browser IP city...';
            try {
              const resp = await fetch('https://get.geojs.io/v1/ip/geo.json');
              const d = await resp.json();
              if (d && d.latitude && d.longitude) {
                status.textContent = 'Detected ' + (d.city || 'your area') + ' — loading live AQI...';
                applyCoords(d.latitude, d.longitude, 'ip');
                return;
              }
            } catch (err) {}
            status.textContent = 'Could not auto-detect. Use city search or quick-city buttons.';
            btn.disabled = false;
          }

          btn.addEventListener('click', () => {
            btn.disabled = true;
            status.textContent = 'Requesting browser GPS...';
            if (!('geolocation' in navigator)) {
              fallbackIpLocation();
              return;
            }
            navigator.geolocation.getCurrentPosition(
              (pos) => {
                status.textContent = 'GPS locked — fetching live 24h AQI...';
                applyCoords(pos.coords.latitude, pos.coords.longitude, 'gps');
              },
              () => {
                fallbackIpLocation();
              },
              { enableHighAccuracy: false, timeout: 6000, maximumAge: 300000 }
            );
          });
        </script>
        """,
        height=44,
    )


# Load presets
city_presets = get_city_presets()
city_map = {c.id: c for c in city_presets}
persona_map = get_persona_schedules()

# Session state initialization
if "city_id" not in st.session_state:
    st.session_state.city_id = "delhi"
if "persona_id" not in st.session_state:
    st.session_state.persona_id = "commuter"
if "blocks" not in st.session_state:
    st.session_state.blocks = [b.model_copy() for b in persona_map["commuter"]["blocks"]]
if "daily_target" not in st.session_state:
    st.session_state.daily_target = persona_map["commuter"]["dailyBudgetTargetUg"]
if "swaps_applied" not in st.session_state:
    st.session_state.swaps_applied = False
if "disabled_swaps" not in st.session_state:
    st.session_state.disabled_swaps = set()
if "live_hourly" not in st.session_state:
    st.session_state.live_hourly = None
if "live_source" not in st.session_state:
    st.session_state.live_source = "Reference Demo Day"
if "custom_city_name" not in st.session_state:
    st.session_state.custom_city_name = None
if "active_lat" not in st.session_state:
    st.session_state.active_lat = city_map["delhi"].lat
if "active_lon" not in st.session_state:
    st.session_state.active_lon = city_map["delhi"].lon
if "last_synced" not in st.session_state:
    st.session_state.last_synced = None
if "handled_qp_key" not in st.session_state:
    st.session_state.handled_qp_key = None
if "handled_voice_q" not in st.session_state:
    st.session_state.handled_voice_q = None
if "coach_history" not in st.session_state:
    st.session_state.coach_history = []
if "pending_coach_q" not in st.session_state:
    st.session_state.pending_coach_q = None
if "home_room_preset" not in st.session_state:
    st.session_state.home_room_preset = "bedroom"
if "home_purifier_tier" not in st.session_state:
    st.session_state.home_purifier_tier = "hepa"
if "home_area_sqft" not in st.session_state:
    st.session_state.home_area_sqft = 120.0
if "home_ceiling_ft" not in st.session_state:
    st.session_state.home_ceiling_ft = 9.5
if "tour_step" not in st.session_state:
    st.session_state.tour_step = None

# Handle live ?lat=...&lon=... and ?voice_q=... URL query params
qp = st.query_params
if "voice_q" in qp:
    vq = str(qp["voice_q"]).strip()
    if vq and st.session_state.handled_voice_q != vq:
        st.session_state.handled_voice_q = vq
        st.session_state.pending_coach_q = vq
if "lat" in qp and "lon" in qp:
    try:
        q_lat = float(qp["lat"])
        q_lon = float(qp["lon"])
        q_src = str(qp.get("locsrc", "gps"))
        qp_sig = f"{q_lat:.4f},{q_lon:.4f},{q_src}"
        if st.session_state.handled_qp_key != qp_sig:
            st.session_state.handled_qp_key = qp_sig
            geo = cached_reverse_geocode(round(q_lat, 3), round(q_lon, 3))
            tag = " · Browser GPS" if q_src == "gps" else " · Browser Location"
            _apply_live_location(q_lat, q_lon, geo["displayName"], tag)
    except Exception:
        pass

# Sidebar controls
with st.sidebar:
    st.markdown("### 🌬️ AirBudget Settings")
    st.caption("Deterministic PM2.5 dose engine + live Open-Meteo + grounded Gemini coach")

    city_options = ["delhi", "bengaluru", "mumbai", "severe"]
    selected_city = st.selectbox(
        "Reference Scenario Preset",
        options=city_options,
        index=city_options.index(st.session_state.city_id)
        if st.session_state.city_id in city_options
        else 0,
        format_func=lambda cid: f"{city_map[cid].name} — {city_map[cid].regionLabel}",
    )
    if selected_city != st.session_state.city_id:
        st.session_state.city_id = selected_city
        st.session_state.live_hourly = None
        st.session_state.custom_city_name = None
        st.session_state.active_lat = city_map[selected_city].lat
        st.session_state.active_lon = city_map[selected_city].lon
        st.session_state.live_source = "Reference Demo Day"
        st.session_state.last_synced = None
        st.rerun()

    persona_options = ["commuter", "runner", "senior"]
    selected_persona = st.selectbox(
        "Daily Persona",
        options=persona_options,
        index=persona_options.index(st.session_state.persona_id),
        format_func=lambda pid: persona_map[pid]["name"],
    )
    if selected_persona != st.session_state.persona_id:
        st.session_state.persona_id = selected_persona
        st.session_state.blocks = [b.model_copy() for b in persona_map[selected_persona]["blocks"]]
        st.session_state.daily_target = persona_map[selected_persona]["dailyBudgetTargetUg"]
        st.session_state.swaps_applied = False
        st.session_state.disabled_swaps = set()
        for k in list(st.session_state.keys()):
            if str(k).startswith("chk-"):
                del st.session_state[k]
        st.rerun()

    st.session_state.daily_target = st.number_input(
        "Daily PM2.5 Cap (µg)",
        min_value=180,
        max_value=1500,
        step=25,
        value=int(st.session_state.daily_target),
    )

    st.divider()
    with st.expander("Optional API Keys (Zero-key fallback built-in)"):
        gemini_key_input = st.text_input(
            "Gemini API Key",
            type="password",
            value=_get_secret_or_env("GEMINI_API_KEY"),
            help="Optional: powers Gemini 2.5 Flash structured JSON coach replies; works offline via deterministic grounded coach if blank.",
        )
        google_aq_key_input = st.text_input(
            "Google Maps Air Quality Key",
            type="password",
            key="google_aq_key",
            help="Optional: uses Google Air Quality API before Open-Meteo.",
        )

# Resolve active hourly & location name
active_preset = city_map[st.session_state.city_id]
active_hourly = st.session_state.live_hourly if st.session_state.live_hourly else active_preset.hourly
active_location_name = st.session_state.custom_city_name or active_preset.name
active_lat = float(st.session_state.active_lat)
active_lon = float(st.session_state.active_lon)

# Run deterministic engines
budget_result = evaluate_daily_air_budget(
    blocks=st.session_state.blocks,
    hourly=active_hourly,
    daily_budget_target_ug=int(st.session_state.daily_target),
)

# Top Header
hdr_left, hdr_right = st.columns([3, 1.4])
with hdr_left:
    st.title("Personal Air Budget & Schedule Optimizer")
    coach_mode_badge = "Gemini 2.5 Flash Structured JSON" if gemini_key_input.strip() else "Grounded Deterministic Coach (Zero-Key Ready)"
    aq_mode_badge = "Google Maps AQ + Open-Meteo" if google_aq_key_input.strip() else "Live Open-Meteo + GPS"
    st.markdown(
        f"""
        <div style="margin-bottom:6px;">
          <span class="air-pill">🧠 {coach_mode_badge}</span>
          <span class="air-pill amber">🌍 {aq_mode_badge}</span>
          <span class="air-pill">⚙️ Python Deterministic Dose Engine</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(
        "Turn static AQI into an actionable microgram (µg) daily budget — built for Google / Hack2skill PromptWars."
    )
with hdr_right:
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    if st.button("✨ Start 60-Second Judge Tour", type="primary", width="stretch"):
        st.query_params.clear()
        st.session_state.handled_qp_key = None
        st.session_state.city_id = "delhi"
        st.session_state.persona_id = "commuter"
        st.session_state.blocks = [b.model_copy() for b in persona_map["commuter"]["blocks"]]
        st.session_state.daily_target = persona_map["commuter"]["dailyBudgetTargetUg"]
        st.session_state.live_hourly = None
        st.session_state.custom_city_name = None
        st.session_state.active_lat = city_map["delhi"].lat
        st.session_state.active_lon = city_map["delhi"].lon
        st.session_state.live_source = "Reference Demo Day"
        st.session_state.last_synced = None
        st.session_state.swaps_applied = False
        st.session_state.disabled_swaps = set()
        st.session_state.tour_step = 1
        st.rerun()

# Live Location & Real-Time Air Quality Control Strip (Main Canvas)
with st.container(border=True):
    loc_top_l, loc_top_r = st.columns([1.4, 2.2])
    with loc_top_l:
        st.markdown("**Live Location & Real-Time AQI**")
        _render_gps_locator_button()
    with loc_top_r:
        search_col, btn_col = st.columns([2.4, 1.2])
        with search_col:
            city_query = st.text_input(
                "Search any city worldwide",
                placeholder="Search any city (e.g. Gurugram, Pune, Jaipur, Tokyo)...",
                label_visibility="collapsed",
            )
        with btn_col:
            if st.button("🔄 Refresh Live AQI", width="stretch"):
                ok = _apply_live_location(active_lat, active_lon, active_location_name, " · Refreshed")
                if ok:
                    st.rerun()
                else:
                    st.warning("Live API unavailable right now; keeping current forecast.")

        if city_query.strip() and len(city_query.strip()) >= 2:
            matches = cached_search_locations(city_query.strip())
            if matches:
                m_cols = st.columns([3, 1.3])
                chosen_idx = m_cols[0].selectbox(
                    "Matching cities",
                    options=list(range(len(matches))),
                    format_func=lambda i: f"{matches[i]['displayName']} ({matches[i]['lat']:.2f}°, {matches[i]['lon']:.2f}°)",
                    label_visibility="collapsed",
                )
                if m_cols[1].button("Load City Live", type="primary", width="stretch"):
                    loc = matches[chosen_idx]
                    if _apply_live_location(loc["lat"], loc["lon"], loc["displayName"]):
                        st.rerun()
                    else:
                        st.warning("Could not fetch Open-Meteo data for that city.")

    # Quick one-click Live Metro Chips + Severe Edge Case button (4x2 clean grid)
    row1_cols = st.columns(4)
    row2_cols = st.columns(4)
    all_chip_cols = row1_cols + row2_cols
    for idx, city_item in enumerate(QUICK_LIVE_CITIES):
        if all_chip_cols[idx].button(city_item["label"], key=f"qlive-{idx}", width="stretch"):
            if _apply_live_location(city_item["lat"], city_item["lon"], city_item["name"]):
                st.rerun()
            else:
                st.warning(f"Could not reach Open-Meteo for {city_item['name']}.")
    if all_chip_cols[7].button("⚠️ Severe >250", key="q-severe", width="stretch"):
        st.query_params.clear()
        st.session_state.city_id = "severe"
        st.session_state.live_hourly = None
        st.session_state.custom_city_name = None
        st.session_state.active_lat = city_map["severe"].lat
        st.session_state.active_lon = city_map["severe"].lon
        st.session_state.live_source = "Edge Case Preset (>250 µg/m³)"
        st.session_state.last_synced = None
        st.rerun()

# Interactive 60-Second Judge Tour Banner
if st.session_state.tour_step is not None:
    step = st.session_state.tour_step
    tour_info = {
        1: ("0–15s · Baseline Problem", "Delhi NCR Two-Wheeler Commuter breathes 1,270 µg/day (~2.9 cig-eq.) — Over the 650 µg budget."),
        2: ("15–30s · Smart Swaps (−51%)", "Midday 1:00 PM run + N95 commute + midday vent & HEPA cuts intake to 620 µg (Within Budget)."),
        3: ("30–45s · Hinglish Grounded Coach", "Grounded coach answered in Hinglish citing exact peak (240 µg/m³) & 1:00 PM window from JSON."),
        4: ("45–60s · Opt-In Phone/Calendar Alerts", "Evening peak alert preview + downloadable recurring .ICS phone calendar reminders ready."),
    }[step]
    with st.container(border=True):
        tc1, tc2 = st.columns([3.5, 1.5])
        with tc1:
            st.markdown(f"**Step {step}/4 — {tour_info[0]}**")
            st.write(tour_info[1])
        with tc2:
            b1, b2, b3 = st.columns(3)
            with b1:
                if st.button("Prev", disabled=step == 1, width="stretch"):
                    st.session_state.tour_step = step - 1
                    sw_on = st.session_state.tour_step >= 2
                    st.session_state.swaps_applied = sw_on
                    st.session_state.disabled_swaps = set()
                    for s in budget_result.swapOptions:
                        st.session_state[f"chk-{s.id}"] = sw_on
                    st.rerun()
            with b2:
                if step < 4:
                    if st.button("Next →", type="primary", width="stretch"):
                        next_step = step + 1
                        st.session_state.tour_step = next_step
                        sw_on = next_step >= 2
                        st.session_state.swaps_applied = sw_on
                        st.session_state.disabled_swaps = set()
                        for s in budget_result.swapOptions:
                            st.session_state[f"chk-{s.id}"] = sw_on
                        if next_step == 3:
                            st.session_state.pending_coach_q = "Kya main shaam ko balcony khol sakta hoon?"
                        st.rerun()
                else:
                    if st.button("Done ✓", type="primary", width="stretch"):
                        st.session_state.tour_step = None
                        st.rerun()
            with b3:
                if st.button("✕", width="stretch"):
                    st.session_state.tour_step = None
                    st.rerun()

# Compute effective blocks based on swap toggles
if st.session_state.swaps_applied:
    effective_blocks = []
    for idx, base_b in enumerate(budget_result.baselineBlocks):
        matching_swap = next((s for s in budget_result.swapOptions if s.activityId == base_b.id), None)
        if matching_swap and matching_swap.id not in st.session_state.disabled_swaps:
            effective_blocks.append(budget_result.optimizedBlocks[idx])
        else:
            effective_blocks.append(base_b)
else:
    effective_blocks = budget_result.baselineBlocks

displayed_dose = sum(b.doseUg for b in effective_blocks)
effective_savings_ug = max(0, budget_result.baselineDoseUg - displayed_dose)
effective_savings_pct = (
    round((effective_savings_ug / budget_result.baselineDoseUg) * 100)
    if budget_result.baselineDoseUg > 0
    else 0
)
is_over = displayed_dose > budget_result.dailyBudgetTargetUg
base_cigs = budget_result.baselineDoseUg / 440.0
disp_cigs = displayed_dose / 440.0
top_driver = max(effective_blocks, key=lambda b: b.doseUg) if effective_blocks else None
cur_hour = datetime.now().hour
now_pt = next((h for h in active_hourly if h.hour == cur_hour), active_hourly[0])
avg_pm25_day = round(sum(h.pm25 for h in active_hourly) / max(1, len(active_hourly)))

# Hero Row
hero_left, hero_right = st.columns([1.35, 1])

with hero_left:
    status_pill = (
        f"<span class='air-pill red'>⚠️ Over Daily Limit ({budget_result.dailyBudgetTargetUg} µg)</span>"
        if is_over
        else f"<span class='air-pill'>✅ Within Daily Budget ({budget_result.dailyBudgetTargetUg} µg)</span>"
    )
    savings_pill = (
        f"<span class='air-pill'>−{effective_savings_pct}% (−{effective_savings_ug} µg saved)</span>"
        if st.session_state.swaps_applied and effective_savings_ug > 0
        else ""
    )
    cig_text = (
        f"~{base_cigs:.1f} → ~{disp_cigs:.1f} cig-eq./day"
        if st.session_state.swaps_applied and effective_savings_ug > 0
        else f"~{disp_cigs:.1f} cigarettes/day eq."
    )
    driver_text = f"Top driver: {top_driver.title} ({top_driver.doseUg} µg)" if top_driver else ""
    sync_text = f" · Synced {st.session_state.last_synced}" if st.session_state.last_synced else ""

    st.markdown(
        f"""
        <div class="air-hero-card {'over' if is_over else ''}">
          <div style="margin-bottom:8px;">
            <span class="air-pill">📍 {active_location_name} ({active_lat:.2f}°, {active_lon:.2f}°)</span>
            <span class="air-pill amber">{st.session_state.live_source}{sync_text}</span>
            <span class="air-pill amber">Now ({now_pt.label}): AQI {now_pt.aqi} · {now_pt.pm25} µg/m³</span>
            {status_pill}
          </div>
          <div style="font-size:44px;font-weight:700;line-height:1.1;color:{'#92400e' if is_over else '#115e59'};margin:6px 0;">
            {displayed_dose:,} µg
            <span style="font-size:15px;font-weight:600;vertical-align:middle;margin-left:8px;">{savings_pill}</span>
          </div>
          <div style="margin-top:8px;">
            <span class="air-pill {'amber' if is_over else ''}">🔥 {cig_text}</span>
            <span class="air-pill">{driver_text}</span>
            <span class="air-pill">24h Avg PM2.5: {avg_pm25_day} µg/m³</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    progress_ratio = min(
        1.0,
        displayed_dose / max(budget_result.baselineDoseUg * 1.15, budget_result.dailyBudgetTargetUg * 1.4, 1),
    )
    st.progress(
        progress_ratio,
        text=(
            "All-day severe smog (> 250 µg/m³ every hour) — indoor substitution active."
            if budget_result.isAllDaySevere
            else f"Cleanest window today: {budget_result.cleanestWindow.label} ({budget_result.cleanestWindow.avgPm25} µg/m³) · Baseline: {budget_result.baselineDoseUg:,} µg"
        ),
    )

    btn_label = (
        "Show Unoptimized Baseline"
        if st.session_state.swaps_applied
        else f"⚡ Apply Smart Swaps (−{budget_result.savingsPercent}%)"
    )
    if st.button(
        btn_label,
        type="primary" if not st.session_state.swaps_applied else "secondary",
        disabled=len(budget_result.swapOptions) == 0,
        width="stretch",
    ):
        if st.session_state.swaps_applied:
            st.session_state.swaps_applied = False
            st.session_state.disabled_swaps = set()
            for s in budget_result.swapOptions:
                st.session_state[f"chk-{s.id}"] = False
        else:
            st.session_state.swaps_applied = True
            st.session_state.disabled_swaps = set()
            for s in budget_result.swapOptions:
                st.session_state[f"chk-{s.id}"] = True
        st.rerun()


def _on_swap_checkbox_toggle(swap_id: str, all_swap_ids: list[str]) -> None:
    is_on = bool(st.session_state.get(f"chk-{swap_id}", False))
    if is_on:
        st.session_state.swaps_applied = True
        st.session_state.disabled_swaps.discard(swap_id)
    else:
        st.session_state.disabled_swaps.add(swap_id)
        if len(st.session_state.disabled_swaps) >= len(all_swap_ids):
            st.session_state.swaps_applied = False
            st.session_state.disabled_swaps = set()


with hero_right:
    st.subheader(f"Recommended Schedule Swaps ({len(budget_result.swapOptions)})")
    if not budget_result.swapOptions:
        st.info(
            f"Your schedule is already well protected for {active_location_name}. "
            "Switch to Delhi (Live) or Severe >250 to test swaps."
        )
    else:
        all_swap_ids = [s.id for s in budget_result.swapOptions]
        for swap in budget_result.swapOptions:
            chk_key = f"chk-{swap.id}"
            if chk_key not in st.session_state:
                st.session_state[chk_key] = st.session_state.swaps_applied and (
                    swap.id not in st.session_state.disabled_swaps
                )
            st.checkbox(
                f"**{swap.activityTitle}** · {swap.baselineDoseUg} → {swap.optimizedDoseUg} µg (−{swap.estimatedSavingsUg} µg)",
                key=chk_key,
                on_change=_on_swap_checkbox_toggle,
                args=(swap.id, all_swap_ids),
            )
            st.caption(swap.plainReason)

st.divider()

# Evaluate Home Advisor up front so Chatbot Assistant always has live room/ventilation context
defaults_map = {"bedroom": (120.0, 9.5), "living": (280.0, 10.0), "studio": (450.0, 10.0)}
if st.session_state.home_room_preset in defaults_map:
    eff_area, eff_ceil = defaults_map[st.session_state.home_room_preset]
else:
    eff_area = float(st.session_state.home_area_sqft)
    eff_ceil = float(st.session_state.home_ceiling_ft)

home_config = HomeAdvisorConfig(
    roomPreset=st.session_state.home_room_preset,
    areaSqFt=eff_area,
    ceilingFt=eff_ceil,
    purifierTier=st.session_state.home_purifier_tier,
)
home_result = evaluate_home_advisor(home_config, active_hourly)

coach_ctx = CoachContextPayload(
    cityName=active_location_name,
    personaName=persona_map[st.session_state.persona_id]["name"],
    baselineDoseUg=budget_result.baselineDoseUg,
    optimizedDoseUg=budget_result.optimizedDoseUg,
    savingsUg=budget_result.savingsUg,
    savingsPercent=budget_result.savingsPercent,
    dailyBudgetTargetUg=budget_result.dailyBudgetTargetUg,
    isAllDaySevere=budget_result.isAllDaySevere,
    cleanestWindow=budget_result.cleanestWindow,
    peakHour=budget_result.peakHour,
    homeVentWindowLabel=home_result.safestVentWindow.label,
    purifierSummary=f"{home_result.achPurifier} ACH ({st.session_state.home_purifier_tier.upper()})",
    swapOptions=[
        CoachContextSwap(
            activityId=s.activityId,
            activityTitle=s.activityTitle,
            suggestedHourLabel=format_hour_label(s.suggestedStartHour),
            maskAction=PROTECTION_LABELS[s.suggestedProtectionMode],
            estimatedSavingsUg=s.estimatedSavingsUg,
            plainReason=s.plainReason,
        )
        for s in budget_result.swapOptions
    ],
)

# 2-Column Main Workspace: Left = Charts/Schedule/Home/Map/Guardrails, Right = Always-Visible Assistant Chatbot
ws_left, ws_right = st.columns([1.35, 0.95], gap="large")

with ws_left:
    # Practical Senior Asthma Care Playbook (shown automatically when Senior persona is active)
    if st.session_state.persona_id == "senior":
        with st.container(border=True):
            sc_l, sc_r = st.columns([2.6, 1.2])
            sc_l.markdown("#### 🩺 Senior Parent with Asthma — Practical Daily Care Playbook")
            if sc_r.button("💬 Ask Coach Senior Tips", width="stretch"):
                st.session_state.pending_coach_q = "What should a senior with asthma do today?"
                st.rerun()
            st.markdown(
                f"""
                - **Midday Sunshine Walk & Clinic (`{budget_result.cleanestWindow.label}` · `{budget_result.cleanestWindow.avgPm25} µg/m³`):** Avoid cold 7:00 AM smog and 6:00 PM peak ({budget_result.peakHour.pm25} µg/m³); shift walks and temple/clinic errands to warmer midday dispersion.
                - **Breathable Mask Rule:** Tight N95s can feel suffocating for seniors over 45 min — prefer the midday clean window or switch to **indoor hallway stretching & pranayama** when AQI spikes.
                - **Zero-Hardware Home Triggers:** Switch from dry broom sweeping to **wet mopping**, skip agarbatti/dhoop/mosquito coils while windows are sealed, and keep reliever inhaler + warm water ready before stepping out.
                """
            )

    tab_charts, tab_schedule, tab_home_alerts, tab_map, tab_arch = st.tabs(
        [
            "📈 24h Curve & Budget",
            "🗓️ Schedule & Math",
            "🏠 Home Advisor & .ICS",
            "🗺️ Live Telemetry & Map",
            "🛡️ Google AI Guardrails",
        ]
    )

with tab_charts:
    chart_mode = st.radio(
        "Chart View",
        options=["24-Hour PM2.5 Curve", "Cumulative Budget Curve (µg)", "Before vs. After Bars"],
        horizontal=True,
    )

    if chart_mode == "24-Hour PM2.5 Curve":
        df_hourly = pd.DataFrame(
            [
                {
                    "Hour": h.hour,
                    "Time": h.label,
                    "PM2.5 (µg/m³)": h.pm25,
                    "PM10": h.pm10,
                    "NO2": h.no2,
                    "O3": h.o3,
                    "AQI": h.aqi,
                }
                for h in active_hourly
            ]
        )
        base_chart = alt.Chart(df_hourly).encode(
            x=alt.X("Hour:Q", scale=alt.Scale(domain=[0, 23]), axis=alt.Axis(title="Hour of Day (0–23)")),
            tooltip=["Time", "PM2.5 (µg/m³)", "AQI", "PM10", "NO2", "O3"],
        )
        area = base_chart.mark_area(
            line={"color": "#0f172a", "width": 2.5},
            color=alt.Gradient(
                gradient="linear",
                stops=[
                    alt.GradientStop(color="rgba(217, 119, 6, 0.25)", offset=1),
                    alt.GradientStop(color="rgba(13, 148, 136, 0.05)", offset=0),
                ],
                x1=1, x2=1, y1=1, y2=0,
            ),
        ).encode(y=alt.Y("PM2.5 (µg/m³):Q"))
        points = base_chart.mark_circle(size=55, color="#0f172a").encode(y="PM2.5 (µg/m³):Q")

        layers = [area, points]
        if not budget_result.isAllDaySevere:
            cw_df = pd.DataFrame(
                [
                    {
                        "x": budget_result.cleanestWindow.startHour,
                        "x2": budget_result.cleanestWindow.endHour,
                    }
                ]
            )
            cw_band = alt.Chart(cw_df).mark_rect(opacity=0.16, color="#0d9488").encode(x="x:Q", x2="x2:Q")
            layers.insert(0, cw_band)

        now_rule = alt.Chart(pd.DataFrame({"x": [cur_hour]})).mark_rule(
            strokeDash=[3, 3], color="#0d9488", strokeWidth=2
        ).encode(x="x:Q")
        layers.append(now_rule)

        # Overlay active outdoor/commute blocks so judges see schedule timing shifts on the curve
        outdoor_rows = []
        for b in effective_blocks:
            if b.category in ("outdoor_exercise", "commute", "errand"):
                s_hr = max(0.0, min(23.0, b.startHour))
                e_hr = min(23.0, s_hr + b.durationHours)
                tag = "Run" if b.category == "outdoor_exercise" else "Ride" if b.category == "commute" else "Walk"
                outdoor_rows.append(
                    {
                        "x": s_hr,
                        "x2": max(s_hr + 0.45, e_hr),
                        "y": 0,
                        "y2": 28,
                        "Activity": f"{tag}: {b.title} ({b.doseUg} µg)",
                    }
                )
        if outdoor_rows:
            df_out = pd.DataFrame(outdoor_rows)
            blk_color = "#0d9488" if st.session_state.swaps_applied else "#d97706"
            blk_rects = (
                alt.Chart(df_out)
                .mark_rect(opacity=0.88, color=blk_color, cornerRadius=3)
                .encode(
                    x="x:Q",
                    x2="x2:Q",
                    y=alt.Y("y:Q", title="PM2.5 (µg/m³)"),
                    y2="y2:Q",
                    tooltip=["Activity"],
                )
            )
            layers.append(blk_rects)

        severe_rule = alt.Chart(pd.DataFrame({"y": [250]})).mark_rule(
            strokeDash=[5, 4], color="#dc2626"
        ).encode(y="y:Q")
        layers.append(severe_rule)

        st.altair_chart(alt.layer(*layers).properties(height=320), width="stretch")
        if not budget_result.isAllDaySevere:
            st.caption(
                f"Shaded teal band = cleanest daytime window ({budget_result.cleanestWindow.label}, "
                f"{budget_result.cleanestWindow.avgPm25} µg/m³). Teal vertical dashed line = current hour ({now_pt.label}). "
                "Red dashed line = Severe smog threshold (250 µg/m³)."
            )

    elif chart_mode == "Cumulative Budget Curve (µg)":
        base_cum = _compute_cumulative_series(active_hourly, budget_result.baselineBlocks)
        opt_cum = _compute_cumulative_series(active_hourly, effective_blocks)
        cum_rows = []
        for hr in range(24):
            cum_rows.append({"Hour": hr, "Trajectory": "Baseline (Unoptimized)", "Cumulative PM2.5 (µg)": base_cum[hr]})
            cum_rows.append({"Hour": hr, "Trajectory": "With Swaps", "Cumulative PM2.5 (µg)": opt_cum[hr]})
        df_cum = pd.DataFrame(cum_rows)
        cum_chart = (
            alt.Chart(df_cum)
            .mark_line(strokeWidth=3)
            .encode(
                x=alt.X("Hour:Q", scale=alt.Scale(domain=[0, 23])),
                y=alt.Y("Cumulative PM2.5 (µg):Q"),
                color=alt.Color(
                    "Trajectory:N",
                    scale=alt.Scale(
                        domain=["Baseline (Unoptimized)", "With Swaps"],
                        range=["#d97706", "#0d9488"],
                    ),
                ),
                tooltip=["Hour", "Trajectory", "Cumulative PM2.5 (µg)"],
            )
        )
        cap_rule = (
            alt.Chart(pd.DataFrame({"y": [budget_result.dailyBudgetTargetUg]}))
            .mark_rule(strokeDash=[5, 4], color="#0f172a")
            .encode(y="y:Q")
        )
        st.altair_chart(alt.layer(cum_chart, cap_rule).properties(height=320), width="stretch")
        st.caption(
            f"Dashed black line = Daily PM2.5 Cap ({budget_result.dailyBudgetTargetUg} µg). "
            f"Baseline ends at {base_cum[-1]:,} µg vs {opt_cum[-1]:,} µg with active swaps."
        )

    else:
        bar_rows = []
        for b, o in zip(budget_result.baselineBlocks, effective_blocks):
            bar_rows.append({"Activity": b.title, "Scenario": "Baseline", "Dose (µg)": b.doseUg})
            bar_rows.append({"Activity": b.title, "Scenario": "Current Plan", "Dose (µg)": o.doseUg})
        df_bar = pd.DataFrame(bar_rows)
        bar_chart = (
            alt.Chart(df_bar)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                y=alt.Y("Activity:N", sort=None),
                x=alt.X("Dose (µg):Q"),
                yOffset="Scenario:N",
                color=alt.Color(
                    "Scenario:N",
                    scale=alt.Scale(
                        domain=["Baseline", "Current Plan"],
                        range=["#d97706", "#0d9488"],
                    ),
                ),
                tooltip=["Activity", "Scenario", "Dose (µg)"],
            )
            .properties(height=280)
        )
        st.altair_chart(bar_chart, width="stretch")

with tab_schedule:
    st.markdown(
        "**Formula:** `Activity Dose (µg) = PM2.5 (µg/m³) × Ventilation Rate (m³/hr) × Duration (hr) × Protection Factor`"
    )
    total_disp = max(1, sum(cb.doseUg for cb in effective_blocks))
    for idx, cb in enumerate(effective_blocks):
        orig = st.session_state.blocks[idx]
        share_pct = round((cb.doseUg / total_disp) * 100)
        with st.expander(
            f"{cb.title} · {format_hour_label(cb.startHour)} ({cb.durationHours}h) · {cb.doseUg} µg ({share_pct}% of day)",
            expanded=(idx == 2),
        ):
            st.code(
                f"{cb.avgPm25} µg/m³ × {cb.ventilationRateM3Hr} m³/hr × {cb.durationHours} hr × {cb.protectionFactor} PF = {cb.doseUg} µg ({cb.aqiCategory.label})"
            )
            if not st.session_state.swaps_applied:
                c1, c2, c3 = st.columns(3)
                with c1:
                    new_start = st.selectbox(
                        "Start Hour",
                        options=[i * 0.5 for i in range(48)],
                        index=int(round(orig.startHour * 2)),
                        format_func=format_hour_label,
                        key=f"start-{orig.id}",
                    )
                with c2:
                    new_dur = st.number_input(
                        "Duration (hr)",
                        min_value=0.25,
                        max_value=16.0,
                        step=0.25,
                        value=float(orig.durationHours),
                        key=f"dur-{orig.id}",
                    )
                with c3:
                    prot_keys = list(PROTECTION_LABELS.keys())
                    new_prot = st.selectbox(
                        "Protection Mode",
                        options=prot_keys,
                        index=prot_keys.index(orig.protectionMode),
                        format_func=lambda k: PROTECTION_LABELS[k],
                        key=f"prot-{orig.id}",
                    )
                if new_start != orig.startHour or new_dur != orig.durationHours or new_prot != orig.protectionMode:
                    st.session_state.blocks[idx] = orig.model_copy(
                        update={
                            "startHour": float(new_start),
                            "durationHours": float(new_dur),
                            "protectionMode": new_prot,
                        }
                    )
                    st.rerun()
            else:
                st.caption("Click **Show Unoptimized Baseline** above to manually edit baseline blocks.")

    with st.expander("➕ Add Custom Activity Block"):
        with st.form("add_block_form"):
            ac1, ac2, ac3, ac4 = st.columns(4)
            new_title = ac1.text_input("Activity Name", value="Evening Errand Walk")
            new_cat: ActivityCategory = ac2.selectbox(
                "Category",
                options=["outdoor_exercise", "commute", "errand", "indoor_work", "home_evening"],
            )
            new_st = ac3.selectbox(
                "Start Time",
                options=[i * 0.5 for i in range(48)],
                index=36,
                format_func=format_hour_label,
            )
            new_dur = ac4.number_input("Hours", min_value=0.25, max_value=12.0, step=0.25, value=0.5)
            if st.form_submit_button("Add Activity"):
                is_outdoor = new_cat in ("outdoor_exercise", "errand", "commute")
                st.session_state.blocks.append(
                    ScheduleBlock(
                        id=f"custom-{len(st.session_state.blocks) + 1}",
                        title=new_title.strip() or "Custom Activity",
                        category=new_cat,
                        startHour=float(new_st),
                        durationHours=float(new_dur),
                        ventilationRateM3Hr=VENTILATION_RATES_M3_HR[new_cat],
                        protectionMode="none" if is_outdoor else "indoors_closed",
                        flexible=True,
                        canSubstituteIndoor=(new_cat == "outdoor_exercise"),
                        indoorSubstituteTitle=f"{new_title.strip()} (Indoors)",
                    )
                )
                st.rerun()

# Home Advisor & Alerts Tab
with tab_home_alerts:
    ha_col, alert_col = st.columns(2)
    with ha_col:
        st.subheader("Zero-Hardware Home Advisor")
        room_opts: list[RoomPresetId] = ["bedroom", "living", "studio", "custom"]
        room_preset = st.selectbox(
            "Room Preset",
            options=room_opts,
            index=room_opts.index(st.session_state.home_room_preset),
            format_func=lambda r: {
                "bedroom": "Bedroom (120 sq ft)",
                "living": "Living Room (280 sq ft)",
                "studio": "Studio / 1BHK (450 sq ft)",
                "custom": "Custom Area",
            }[r],
        )
        if room_preset != st.session_state.home_room_preset:
            st.session_state.home_room_preset = room_preset
            st.rerun()

        if room_preset == "custom":
            rc1, rc2 = st.columns(2)
            new_area = rc1.number_input("Area (sq ft)", min_value=50.0, max_value=3000.0, value=float(st.session_state.home_area_sqft))
            new_ceil = rc2.number_input("Ceiling Height (ft)", min_value=7.0, max_value=18.0, value=float(st.session_state.home_ceiling_ft))
            if new_area != st.session_state.home_area_sqft or new_ceil != st.session_state.home_ceiling_ft:
                st.session_state.home_area_sqft = new_area
                st.session_state.home_ceiling_ft = new_ceil
                st.rerun()

        purifier_opts: list[PurifierTier] = ["hepa", "basic", "none"]
        purifier_tier = st.selectbox(
            "Purifier Tier",
            options=purifier_opts,
            index=purifier_opts.index(st.session_state.home_purifier_tier),
            format_func=lambda p: {
                "none": "No Purifier",
                "basic": "Basic (CADR 200 m³/h)",
                "hepa": "HEPA (CADR 400 m³/h)",
            }[p],
        )
        if purifier_tier != st.session_state.home_purifier_tier:
            st.session_state.home_purifier_tier = purifier_tier
            st.rerun()

        m1, m2, m3 = st.columns(3)
        m1.metric("30-Min Vent Window", home_result.safestVentWindow.label, f"~{home_result.safestVentWindow.avgPm25} µg/m³")
        m2.metric("Evening Indoor PM2.5", f"{home_result.optimizedIndoorEveningPm25} µg/m³", f"vs {home_result.baselineIndoorEveningPm25} unpurified")
        m3.metric(
            "Purifier Clean Rate",
            f"{home_result.achPurifier} ACH",
            f"Halves in ~{home_result.minutesToHalveIndoorPm25}m" if home_result.minutesToHalveIndoorPm25 else f"{home_result.roomVolumeM3} m³ room",
        )
        st.info(f"**Purifier Runtime Plan:** {home_result.recommendedModeSchedule}")
        for tip in home_result.actionChecklist:
            st.write(f"• {tip}")

    with alert_col:
        st.subheader("Opt-In Phone & Calendar AQI Check-Ins")
        slots = [
            NotificationSlot(id="morning", label="Morning Check-In", time24="07:00", enabled=True),
            NotificationSlot(id="afternoon", label="Afternoon Window Check", time24="13:30", enabled=True),
            NotificationSlot(id="evening", label="Evening Peak Update", time24="18:00", enabled=True),
            NotificationSlot(id="night", label="Night Sleep Prep", time24="22:00", enabled=False),
        ]
        enabled_slots = []
        for s in slots:
            en = st.checkbox(f"{s.label} ({s.time24})", value=s.enabled, key=f"notif-{s.id}")
            s_copy = s.model_copy(update={"enabled": en})
            msg = build_slot_message(s_copy, active_hourly, budget_result.cleanestWindow.label)
            st.caption(f"“{msg['body']}”")
            if en:
                enabled_slots.append(s_copy)

        if st.button("🔔 Preview 6:00 PM Lock-Screen Alert"):
            evening_msg = build_slot_message(slots[2], active_hourly, budget_result.cleanestWindow.label)
            st.toast(f"AirBudget ({active_location_name}) · {evening_msg['headline']}: {evening_msg['body']}")
            st.success(f"**{evening_msg['headline']}** — {evening_msg['body']}")

        ics_data = generate_ics_calendar(
            city_name=active_location_name,
            slots=enabled_slots or [slots[0]],
            hourly=active_hourly,
            cleanest_window_label=budget_result.cleanestWindow.label,
        )
        st.download_button(
            label="📅 Download Recurring Phone .ICS Reminders",
            data=ics_data,
            file_name="airbudget-aqi-reminders.ics",
            mime="text/calendar",
            width="stretch",
        )

# Live Location Telemetry & Map Tab
with tab_map:
    st.subheader(f"Live Location Telemetry · {active_location_name}")
    tm1, tm2, tm3, tm4, tm5 = st.columns(5)
    tm1.metric("Current PM2.5", f"{now_pt.pm25} µg/m³", f"AQI {now_pt.aqi}")
    tm2.metric("PM10", f"{now_pt.pm10} µg/m³")
    tm3.metric("NO₂", f"{now_pt.no2} µg/m³")
    tm4.metric("Ozone (O₃)", f"{now_pt.o3} µg/m³")
    tm5.metric("Peak Hour", budget_result.peakHour.label, f"{budget_result.peakHour.pm25} µg/m³")

    map_df = pd.DataFrame([{"lat": active_lat, "lon": active_lon}])
    st.map(map_df, zoom=10)
    st.caption(
        f"Coordinates: {active_lat:.4f}°N, {active_lon:.4f}°E · Source: {st.session_state.live_source}. "
        "Click 'Use My Live GPS Location' above or search any city worldwide to update live local air telemetry."
    )

# Google AI & Prompt Engineering Guardrails Tab
with tab_arch:
    st.subheader("Google AI Architecture & Four Prompt Engineering Guardrails")
    st.caption(
        "Built for Hack2skill PromptWars — separating deterministic environmental physics from grounded Gemini language generation."
    )

    arch_cols = st.columns(4)
    arch_cols[0].info("**1. Air APIs & GPS**\n\nGoogle Maps Air Quality API (`forecast:lookup`) + zero-key Open-Meteo 24h + browser GPS/IP.")
    arch_cols[1].success("**2. Python Dose Engine**\n\n`PM2.5 × Ventilation × Duration × PF` computes exact µg intake & swaps.")
    arch_cols[2].info("**3. Gemini 2.5 Flash**\n\nReceives ONLY pre-computed JSON; strict `response_schema` in EN / HI / Hinglish.")
    arch_cols[3].warning("**4. Swaps & .ICS Alerts**\n\nOne-click schedule swaps, Home CADR advisor, and recurring `.ICS` reminders.")

    g1, g2 = st.columns(2)
    with g1:
        with st.container(border=True):
            st.markdown("**Guardrail 1 · Separate Math From Language**")
            st.write(
                "LLMs never compute PM2.5 doses in prose. `dose_engine.py` calculates `baselineDoseUg`, `optimizedDoseUg`, "
                "`cleanestWindow`, and `swapOptions` deterministically, passing a strict JSON payload to Gemini."
            )
        with st.container(border=True):
            st.markdown("**Guardrail 3 · Grounded Multilingual Voice (EN / HI / Hinglish)**")
            st.write(
                "Detects English, Devanagari Hindi, or Romanized Hinglish (`Kya main shaam ko balcony khol sakta hoon?`) "
                "and replies in 2–3 spoken sentences citing exact JSON numbers."
            )
    with g2:
        with st.container(border=True):
            st.markdown("**Guardrail 2 · Enforce Strict JSON `response_schema`**")
            st.write(
                "Gemini 2.5 Flash uses `response_mime_type='application/json'` and schema validation, with instant "
                "deterministic fallback when offline or without an API key."
            )
        with st.container(border=True):
            st.markdown("**Guardrail 4 · Severe Smog (`>250 µg/m³` All Day) Edge Case**")
            st.write(
                "When every hour exceeds 250 µg/m³, outdoor rescheduling is disabled automatically and swapped to "
                "indoor substitution + HEPA filtration."
            )

    st.markdown("#### Shareable Daily Air Plan Summary (Copy for Judges / WhatsApp)")
    summary_text = "\n".join(
        [
            f"AirBudget Plan · {active_location_name} ({persona_map[st.session_state.persona_id]['name']})",
            f"Baseline: {budget_result.baselineDoseUg} µg → Current Plan: {displayed_dose} µg (−{effective_savings_pct}% | ~{disp_cigs:.1f} cig-eq.)",
            f"Cleanest Window: {budget_result.cleanestWindow.label} ({budget_result.cleanestWindow.avgPm25} µg/m³)",
            *[f"• {s.activityTitle}: {s.plainReason}" for s in budget_result.swapOptions],
            "Live App: https://air-budget-optimizer-yci2remlczofv9kmnsl36c.streamlit.app/",
            "GitHub: https://github.com/Sehaj64/air-budget-optimizer",
        ]
    )
    st.code(summary_text, language="text")

    with st.expander("Inspect Gemini System Instruction, JSON Schema & Live Context"):
        st.markdown("**System Instruction (`COACH_SYSTEM_PROMPT`):**")
        st.code(COACH_SYSTEM_PROMPT, language="text")
        st.markdown("**Structured Output Schema (`COACH_RESPONSE_SCHEMA`):**")
        st.json(COACH_RESPONSE_SCHEMA)
        st.markdown("**Live Pre-Computed Context Passed to Coach:**")
        st.json(coach_ctx.model_dump())

# Always-Visible Right Column: Conversational Assistant Chatbot
with ws_right:
    with st.container(border=True):
        ch_head_l, ch_head_r = st.columns([2.0, 1.1])
        ch_head_l.markdown("### 💬 AirBudget Assistant Chatbot")
        if ch_head_r.button("Clear", width="stretch"):
            st.session_state.coach_history = []
            st.session_state.pending_coach_q = None
            st.rerun()

        st.caption("Talk or type in **English, Hindi, or Hinglish** — cites only verified numbers from your schedule.")

        _render_voice_mic_widget()
        tts_on = st.checkbox("🔊 Speak replies aloud (Voice Output)", value=True)

        # Quick prompt chips (2x2 clean grid)
        quick_prompts = [
            "Kya main shaam ko balcony khol sakta hoon?",
            "When is the safest time for my run today?",
            "What should a senior with asthma do today?",
            "क्या मैं बाहर दौड़ सकता हूँ?",
        ]
        q_row1 = st.columns(2)
        q_row2 = st.columns(2)
        q_cols = q_row1 + q_row2
        for idx, qp_text in enumerate(quick_prompts):
            if q_cols[idx].button(qp_text, key=f"qchat-{idx}", width="stretch"):
                st.session_state.pending_coach_q = qp_text

        # Chat input form right inside the panel
        with st.form("coach_chat_form", clear_on_submit=True):
            fc1, fc2 = st.columns([2.4, 1.1])
            typed_q = fc1.text_input(
                "Ask assistant",
                placeholder="Ask anything (balcony, mask, senior)...",
                label_visibility="collapsed",
            )
            send_clicked = fc2.form_submit_button("Send", type="primary", width="stretch")

        if send_clicked and typed_q.strip():
            st.session_state.pending_coach_q = typed_q.strip()

        # Execute pending question (from form, chip, voice mic, or senior playbook button)
        if st.session_state.pending_coach_q:
            q_run = st.session_state.pending_coach_q
            st.session_state.pending_coach_q = None
            reply = ask_gemini_coach(q_run, coach_ctx, gemini_key_input or None)
            st.session_state.coach_history.append({"q": q_run, "r": reply})
            st.session_state.coach_history = st.session_state.coach_history[-6:]
            if tts_on:
                _speak_browser_tts(reply.spokenReply, reply.language)

        # Initial greeting bubble (always visible so chatbot is unmistakable on first load)
        with st.chat_message("assistant"):
            st.markdown(
                f"Namaste! I'm your grounded **AirBudget Assistant** for **{active_location_name}** "
                f"(*{persona_map[st.session_state.persona_id]['name']}*).\n\n"
                f"• **Today's budget:** `{budget_result.baselineDoseUg} µg` → **`{budget_result.optimizedDoseUg} µg`** (`−{budget_result.savingsPercent}%`)\n"
                f"• **Cleanest window:** `{budget_result.cleanestWindow.label}` (`{budget_result.cleanestWindow.avgPm25} µg/m³`)"
            )

        # Conversation thread (oldest to newest like a real chat)
        for turn in st.session_state.coach_history:
            with st.chat_message("user"):
                st.write(turn["q"])
            rep = turn["r"]
            lang_label = {"hi": "Hindi", "hinglish": "Hinglish", "en": "English"}[rep.language]
            src_label = "Gemini JSON" if rep.source == "gemini" else "Grounded Engine"
            with st.chat_message("assistant"):
                st.markdown(f"**{rep.spokenReply}**")
                for pt in rep.summaryPoints:
                    st.markdown(f"- {pt}")
                st.caption(f"{lang_label} · {src_label} · Cited: " + " | ".join(rep.groundedNumbersCited))

        with st.expander("Inspect Pre-Computed JSON Context"):
            st.json(coach_ctx.model_dump())
