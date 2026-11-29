from __future__ import annotations

import json
import os
from datetime import datetime
from typing import List

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from backend.air_data import (
    fetch_live_google_aq,
    fetch_live_open_meteo,
    get_city_presets,
    get_persona_schedules,
    search_locations,
)
from backend.dose_engine import (
    VENTILATION_RATES_M3_HR,
    evaluate_daily_air_budget,
    format_hour_label,
)
from backend.gemini_coach import ask_gemini_coach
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
if "coach_history" not in st.session_state:
    st.session_state.coach_history = []
if "tour_step" not in st.session_state:
    st.session_state.tour_step = None

# Sidebar controls
with st.sidebar:
    st.markdown("### 🌬️ AirBudget Controls")
    st.caption("Deterministic PM2.5 dose engine + live Open-Meteo + grounded Gemini coach")

    city_options = ["delhi", "bengaluru", "mumbai", "severe"]
    selected_city = st.selectbox(
        "1. Air Quality Scenario",
        options=city_options,
        index=city_options.index(st.session_state.city_id)
        if st.session_state.city_id in city_options
        else 0,
        format_func=lambda cid: f"{city_map[cid].name} — {city_map[cid].regionLabel}",
    )
    if selected_city != st.session_state.city_id and st.session_state.custom_city_name is None:
        st.session_state.city_id = selected_city
        st.session_state.live_hourly = None
        st.session_state.live_source = "Reference Demo Day"

    col_live1, col_live2 = st.columns(2)
    with col_live1:
        if st.button("Fetch Live AQI", width="stretch", disabled=selected_city == "severe"):
            preset_city = city_map[selected_city]
            g_key = st.session_state.get("google_aq_key", "") or _get_secret_or_env("GOOGLE_MAPS_AQ_KEY")
            live = fetch_live_google_aq(preset_city.lat, preset_city.lon, g_key) if g_key else None
            if live:
                st.session_state.live_hourly = live
                st.session_state.live_source = f"Live Google AQ · {preset_city.name}"
                st.session_state.custom_city_name = None
            else:
                live_om = fetch_live_open_meteo(preset_city.lat, preset_city.lon)
                if live_om:
                    st.session_state.live_hourly = live_om
                    st.session_state.live_source = f"Live Open-Meteo · {preset_city.name}"
                    st.session_state.custom_city_name = None
                else:
                    st.warning("Live API unreachable — using reference preset.")
    with col_live2:
        if st.button("Use Preset Day", width="stretch"):
            st.session_state.live_hourly = None
            st.session_state.custom_city_name = None
            st.session_state.live_source = "Reference Demo Day"

    # Global city search
    search_q = st.text_input("Search Any Global City (Live Open-Meteo)", placeholder="e.g. Pune, Gurugram, London")
    if search_q.strip() and len(search_q.strip()) >= 2:
        matches = search_locations(search_q.strip())
        if matches:
            chosen_idx = st.selectbox(
                "Select city match",
                options=list(range(len(matches))),
                format_func=lambda i: f"{matches[i]['displayName']} ({matches[i]['lat']:.2f}, {matches[i]['lon']:.2f})",
            )
            if st.button("Load City Live Forecast", width="stretch"):
                loc = matches[chosen_idx]
                live_om = fetch_live_open_meteo(loc["lat"], loc["lon"])
                if live_om:
                    st.session_state.live_hourly = live_om
                    st.session_state.custom_city_name = loc["displayName"]
                    st.session_state.live_source = f"Live Open-Meteo · {loc['name']}"
                    st.rerun()
                else:
                    st.warning("Could not fetch Open-Meteo data for that location right now.")

    st.divider()

    persona_options = ["commuter", "runner", "senior"]
    selected_persona = st.selectbox(
        "2. Daily Persona",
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
        st.rerun()

    st.session_state.daily_target = st.number_input(
        "3. Daily PM2.5 Cap (µg)",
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
    st.caption(
        "Deterministic PM2.5 inhaled-dose math · One-click schedule swaps · Zero-hardware home advisor · Multilingual grounded voice coach"
    )
with hdr_right:
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    if st.button("✨ Start 60-Second Judge Tour", type="primary", width="stretch"):
        st.session_state.city_id = "delhi"
        st.session_state.persona_id = "commuter"
        st.session_state.blocks = [b.model_copy() for b in persona_map["commuter"]["blocks"]]
        st.session_state.daily_target = persona_map["commuter"]["dailyBudgetTargetUg"]
        st.session_state.live_hourly = None
        st.session_state.custom_city_name = None
        st.session_state.live_source = "Reference Demo Day"
        st.session_state.swaps_applied = False
        st.session_state.disabled_swaps = set()
        st.session_state.tour_step = 1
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
                    st.session_state.swaps_applied = st.session_state.tour_step >= 2
                    st.rerun()
            with b2:
                if step < 4:
                    if st.button("Next →", type="primary", width="stretch"):
                        next_step = step + 1
                        st.session_state.tour_step = next_step
                        st.session_state.swaps_applied = next_step >= 2
                        if next_step == 3:
                            ctx_tour = CoachContextPayload(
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
                                homeVentWindowLabel="1:00 PM – 1:30 PM",
                                purifierSummary="12.5 ACH (HEPA)",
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
                            tour_reply = ask_gemini_coach(
                                "Kya main shaam ko balcony khol sakta hoon?",
                                ctx_tour,
                                gemini_key_input or None,
                            )
                            st.session_state.coach_history = [
                                {"q": "Kya main shaam ko balcony khol sakta hoon?", "r": tour_reply}
                            ] + st.session_state.coach_history[:2]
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

    st.markdown(
        f"""
        <div class="air-hero-card {'over' if is_over else ''}">
          <div style="margin-bottom:8px;">
            <span class="air-pill">{active_location_name}</span>
            <span class="air-pill amber">{st.session_state.live_source}</span>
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
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    progress_ratio = min(1.0, displayed_dose / max(budget_result.baselineDoseUg * 1.15, budget_result.dailyBudgetTargetUg * 1.4, 1))
    st.progress(
        progress_ratio,
        text=(
            f"All-day severe smog (> 250 µg/m³ every hour) — indoor substitution active."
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
        else:
            st.session_state.swaps_applied = True
            st.session_state.disabled_swaps = set()
        st.rerun()

with hero_right:
    st.subheader(f"Recommended Schedule Swaps ({len(budget_result.swapOptions)})")
    if not budget_result.swapOptions:
        st.info(
            f"Your schedule is already well protected for {active_location_name}. "
            "Switch to Delhi NCR or Severe Smog Day to test swaps."
        )
    else:
        for swap in budget_result.swapOptions:
            checked = st.session_state.swaps_applied and (swap.id not in st.session_state.disabled_swaps)
            new_checked = st.checkbox(
                f"**{swap.activityTitle}** · {swap.baselineDoseUg} → {swap.optimizedDoseUg} µg (−{swap.estimatedSavingsUg} µg)",
                value=checked,
                key=f"chk-{swap.id}",
            )
            st.caption(swap.plainReason)
            if new_checked != checked:
                if new_checked:
                    st.session_state.swaps_applied = True
                    st.session_state.disabled_swaps.discard(swap.id)
                else:
                    st.session_state.disabled_swaps.add(swap.id)
                    if len(st.session_state.disabled_swaps) >= len(budget_result.swapOptions):
                        st.session_state.swaps_applied = False
                        st.session_state.disabled_swaps = set()
                st.rerun()

st.divider()

# Home Advisor Config in main panel or tab
tab_charts, tab_schedule, tab_coach, tab_home_alerts = st.tabs(
    [
        "📈 24h Curve & Budget Trajectory",
        "🗓️ Daily Schedule & Formula Math",
        "🎙️ Grounded Multilingual Voice Coach",
        "🏠 Home Advisor & Phone .ICS Alerts",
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

        severe_rule = alt.Chart(pd.DataFrame({"y": [250]})).mark_rule(
            strokeDash=[5, 4], color="#dc2626"
        ).encode(y="y:Q")
        layers.append(severe_rule)

        st.altair_chart(alt.layer(*layers).properties(height=320), width="stretch")
        if not budget_result.isAllDaySevere:
            st.caption(
                f"Shaded teal band = cleanest daytime window ({budget_result.cleanestWindow.label}, "
                f"{budget_result.cleanestWindow.avgPm25} µg/m³). Dashed red line = Severe smog threshold (250 µg/m³)."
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

# Home Advisor & Coach Context
with tab_home_alerts:
    ha_col, alert_col = st.columns(2)
    with ha_col:
        st.subheader("Zero-Hardware Home Advisor")
        room_preset: RoomPresetId = st.selectbox(
            "Room Preset",
            options=["bedroom", "living", "studio", "custom"],
            format_func=lambda r: {
                "bedroom": "Bedroom (120 sq ft)",
                "living": "Living Room (280 sq ft)",
                "studio": "Studio / 1BHK (450 sq ft)",
                "custom": "Custom Area",
            }[r],
        )
        defaults = {"bedroom": (120.0, 9.5), "living": (280.0, 10.0), "studio": (450.0, 10.0), "custom": (160.0, 9.5)}
        area_sq_ft, ceiling_ft = defaults[room_preset]
        if room_preset == "custom":
            rc1, rc2 = st.columns(2)
            area_sq_ft = rc1.number_input("Area (sq ft)", min_value=50.0, max_value=3000.0, value=160.0)
            ceiling_ft = rc2.number_input("Ceiling Height (ft)", min_value=7.0, max_value=18.0, value=9.5)
        purifier_tier: PurifierTier = st.selectbox(
            "Purifier Tier",
            options=["hepa", "basic", "none"],
            format_func=lambda p: {
                "none": "No Purifier",
                "basic": "Basic (CADR 200 m³/h)",
                "hepa": "HEPA (CADR 400 m³/h)",
            }[p],
        )
        home_config = HomeAdvisorConfig(
            roomPreset=room_preset,
            areaSqFt=area_sq_ft,
            ceilingFt=ceiling_ft,
            purifierTier=purifier_tier,
        )
        home_result = evaluate_home_advisor(home_config, active_hourly)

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

# Voice Coach Tab
with tab_coach:
    st.subheader("Grounded Multilingual Voice & Schedule Coach")
    st.caption("Ask in English, Hindi, or Hinglish — cites only pre-computed JSON numbers (zero LLM arithmetic).")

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
        purifierSummary=f"{home_result.achPurifier} ACH ({purifier_tier.upper()})",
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

    sample_prompts = [
        "Kya main shaam ko balcony khol sakta hoon?",
        "When is the safest time for my run today?",
        "How many cigarettes is my exposure equal to?",
        "क्या मैं बाहर दौड़ सकता हूँ?",
    ]
    chip_cols = st.columns(len(sample_prompts))
    selected_chip_q = None
    for idx, prompt in enumerate(sample_prompts):
        if chip_cols[idx].button(prompt, key=f"chip-{idx}", width="stretch"):
            selected_chip_q = prompt

    with st.form("coach_form"):
        fc1, fc2 = st.columns([4, 1])
        user_q = fc1.text_input(
            "Ask a question",
            value=selected_chip_q or "Kya main shaam ko balcony khol sakta hoon?",
            label_visibility="collapsed",
        )
        ask_clicked = fc2.form_submit_button("Ask Coach", type="primary", width="stretch")

    tts_on = st.checkbox("Speak response aloud in browser (Web Speech API)", value=True)

    query_to_run = selected_chip_q or (user_q if ask_clicked else None)
    if query_to_run and query_to_run.strip():
        reply = ask_gemini_coach(query_to_run.strip(), coach_ctx, gemini_key_input or None)
        st.session_state.coach_history = [{"q": query_to_run.strip(), "r": reply}] + st.session_state.coach_history[:2]
        if tts_on:
            _speak_browser_tts(reply.spokenReply, reply.language)

    for turn in st.session_state.coach_history:
        rep = turn["r"]
        lang_label = {"hi": "Hindi", "hinglish": "Hinglish", "en": "English"}[rep.language]
        src_label = "Gemini Structured JSON" if rep.source == "gemini" else "Grounded Deterministic"
        st.markdown(
            f"""
            <div class="coach-card">
              <div style="font-size:12px;color:#475569;margin-bottom:4px;">
                <em>“{turn['q']}”</em> &nbsp;·&nbsp; <span class="air-pill">{lang_label}</span>
                <span class="air-pill amber">{src_label}</span>
              </div>
              <div style="font-size:15px;font-weight:600;color:#0f172a;margin-bottom:6px;">
                {rep.spokenReply}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for pt in rep.summaryPoints:
            st.write(f"• {pt}")
        st.caption("Cited from JSON: " + " | ".join(rep.groundedNumbersCited))

    with st.expander("Inspect Pre-Computed JSON Passed to Coach (Zero LLM Arithmetic)"):
        st.json(coach_ctx.model_dump())
