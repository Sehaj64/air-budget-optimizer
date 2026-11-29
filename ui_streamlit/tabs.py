from __future__ import annotations

from typing import List

import pandas as pd
import streamlit as st

from backend.dose_engine import VENTILATION_RATES_M3_HR, format_hour_label
from backend.gemini_coach import COACH_RESPONSE_SCHEMA, COACH_SYSTEM_PROMPT
from backend.models import (
    ActivityCategory,
    CoachContextPayload,
    ComputedBlockDose,
    DailyBudgetResult,
    HomeAdvisorResult,
    HourlyForecastPoint,
    NotificationSlot,
    PurifierTier,
    RoomPresetId,
    ScheduleBlock,
)
from backend.notifications import build_slot_message, generate_ics_calendar
from .styles import PROTECTION_LABELS


def render_senior_care_playbook(budget_result: DailyBudgetResult) -> None:
    """Render practical asthma & senior care guidance when Senior Parent persona is active."""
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


def render_schedule_tab(effective_blocks: list[ComputedBlockDose]) -> None:
    """Render editable daily schedule blocks with exact dose formula math."""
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


def render_home_and_alerts_tab(
    *,
    active_location_name: str,
    active_hourly: List[HourlyForecastPoint],
    budget_result: DailyBudgetResult,
    home_result: HomeAdvisorResult,
) -> None:
    """Render Zero-Hardware Home Advisor controls alongside Opt-in AQI Alerts and .ICS export."""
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
            new_area = rc1.number_input(
                "Area (sq ft)",
                min_value=50.0,
                max_value=3000.0,
                value=float(st.session_state.home_area_sqft),
            )
            new_ceil = rc2.number_input(
                "Ceiling Height (ft)",
                min_value=7.0,
                max_value=18.0,
                value=float(st.session_state.home_ceiling_ft),
            )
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
        m1.metric(
            "30-Min Vent Window",
            home_result.safestVentWindow.label,
            f"~{home_result.safestVentWindow.avgPm25} µg/m³",
        )
        m2.metric(
            "Evening Indoor PM2.5",
            f"{home_result.optimizedIndoorEveningPm25} µg/m³",
            f"vs {home_result.baselineIndoorEveningPm25} unpurified",
        )
        m3.metric(
            "Purifier Clean Rate",
            f"{home_result.achPurifier} ACH",
            (
                f"Halves in ~{home_result.minutesToHalveIndoorPm25}m"
                if home_result.minutesToHalveIndoorPm25
                else f"{home_result.roomVolumeM3} m³ room"
            ),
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


def render_telemetry_map_tab(
    *,
    active_location_name: str,
    active_lat: float,
    active_lon: float,
    live_source: str,
    now_pt: HourlyForecastPoint,
    budget_result: DailyBudgetResult,
) -> None:
    """Render live pollutant telemetry metrics and pinned coordinate map."""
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
        f"Coordinates: {active_lat:.4f}°N, {active_lon:.4f}°E · Source: {live_source}. "
        "Click 'Use My Live GPS Location' above or search any city worldwide to update live local air telemetry."
    )


def render_guardrails_tab(
    *,
    active_location_name: str,
    persona_name: str,
    budget_result: DailyBudgetResult,
    displayed_dose: int,
    effective_savings_pct: int,
    disp_cigs: float,
    coach_ctx: CoachContextPayload,
) -> None:
    """Render Google AI architecture diagram, prompt guardrails, and copyable summary."""
    st.subheader("Google AI Architecture & Four Prompt Engineering Guardrails")
    st.caption(
        "Built for Hack2skill PromptWars — separating deterministic environmental physics from grounded Gemini language generation."
    )

    arch_cols = st.columns(4)
    arch_cols[0].info(
        "**1. Air APIs & GPS**\n\nGoogle Maps Air Quality API (`forecast:lookup`) + zero-key Open-Meteo 24h + browser GPS/IP."
    )
    arch_cols[1].success(
        "**2. Python Dose Engine**\n\n`PM2.5 × Ventilation × Duration × PF` computes exact µg intake & swaps."
    )
    arch_cols[2].info(
        "**3. Gemini 2.5 Flash**\n\nReceives ONLY pre-computed JSON; strict `response_schema` in EN / HI / Hinglish."
    )
    arch_cols[3].warning(
        "**4. Swaps & .ICS Alerts**\n\nOne-click schedule swaps, Home CADR advisor, and recurring `.ICS` reminders."
    )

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
            f"AirBudget Plan · {active_location_name} ({persona_name})",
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
