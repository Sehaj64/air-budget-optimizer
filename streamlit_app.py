from __future__ import annotations

from datetime import datetime
import streamlit as st

from backend.air_data import get_city_presets, get_persona_schedules
from backend.dose_engine import evaluate_daily_air_budget, format_hour_label
from backend.home_advisor import evaluate_home_advisor
from backend.models import CoachContextPayload, CoachContextSwap, HomeAdvisorConfig
from ui_streamlit.charts import render_charts_tab
from ui_streamlit.chatbot import render_assistant_chatbot
from ui_streamlit.live_location import (
    get_secret_or_env,
    handle_url_query_params,
    render_live_location_bar,
)
from ui_streamlit.styles import (
    PROTECTION_LABELS,
    TOUR_STEPS,
    inject_custom_styles,
    render_header_badges,
    render_hero_card,
)
from ui_streamlit.tabs import (
    render_guardrails_tab,
    render_home_and_alerts_tab,
    render_schedule_tab,
    render_senior_care_playbook,
    render_telemetry_map_tab,
)

st.set_page_config(
    page_title="AirBudget · Personal Air Budget & Schedule Optimizer",
    page_icon="🌬️",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_styles()


def _init_session_state(city_map: dict, persona_map: dict) -> None:
    """Initialize Streamlit session defaults cleanly."""
    defaults = {
        "city_id": "delhi",
        "persona_id": "commuter",
        "blocks": [b.model_copy() for b in persona_map["commuter"]["blocks"]],
        "daily_target": persona_map["commuter"]["dailyBudgetTargetUg"],
        "swaps_applied": False,
        "disabled_swaps": set(),
        "live_hourly": None,
        "live_source": "Reference Demo Day",
        "custom_city_name": None,
        "active_lat": city_map["delhi"].lat,
        "active_lon": city_map["delhi"].lon,
        "last_synced": None,
        "handled_qp_key": None,
        "handled_voice_q": None,
        "coach_history": [],
        "pending_coach_q": None,
        "home_room_preset": "bedroom",
        "home_purifier_tier": "hepa",
        "home_area_sqft": 120.0,
        "home_ceiling_ft": 9.5,
        "tour_step": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _sync_swap_checkboxes(swap_ids: list[str], enabled: bool) -> None:
    """Keep individual swap checkbox widget states aligned with master toggle."""
    for sid in swap_ids:
        st.session_state[f"chk-{sid}"] = enabled


def _on_swap_checkbox_toggle(swap_id: str, all_swap_ids: list[str]) -> None:
    """Handle toggling a single recommended schedule swap checkbox."""
    is_on = bool(st.session_state.get(f"chk-{swap_id}", False))
    if is_on:
        st.session_state.swaps_applied = True
        st.session_state.disabled_swaps.discard(swap_id)
    else:
        st.session_state.disabled_swaps.add(swap_id)
        if len(st.session_state.disabled_swaps) >= len(all_swap_ids):
            st.session_state.swaps_applied = False
            st.session_state.disabled_swaps = set()


def _render_sidebar(city_map: dict, persona_map: dict) -> tuple[str, str]:
    """Render sidebar controls and return optional Gemini and Google AQ keys."""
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
            gemini_key = st.text_input(
                "Gemini API Key",
                type="password",
                value=get_secret_or_env("GEMINI_API_KEY"),
                help="Optional: powers Gemini 2.5 Flash structured JSON coach; falls back cleanly if blank.",
            )
            google_aq_key = st.text_input(
                "Google Maps Air Quality Key",
                type="password",
                key="google_aq_key",
                help="Optional: uses Google Air Quality API before Open-Meteo.",
            )
        return gemini_key, google_aq_key


def _render_judge_tour_banner(swap_ids: list[str]) -> None:
    """Render interactive 4-step 60-Second Judge Tour banner when active."""
    step = st.session_state.tour_step
    if step is None:
        return
    title, desc = TOUR_STEPS[step]
    with st.container(border=True):
        tc1, tc2 = st.columns([3.5, 1.5])
        with tc1:
            st.markdown(f"**Step {step}/4 — {title}**")
            st.write(desc)
        with tc2:
            b1, b2, b3 = st.columns(3)
            with b1:
                if st.button("Prev", disabled=step == 1, width="stretch"):
                    st.session_state.tour_step = step - 1
                    sw_on = st.session_state.tour_step >= 2
                    st.session_state.swaps_applied = sw_on
                    st.session_state.disabled_swaps = set()
                    _sync_swap_checkboxes(swap_ids, sw_on)
                    st.rerun()
            with b2:
                if step < 4:
                    if st.button("Next →", type="primary", width="stretch"):
                        next_step = step + 1
                        st.session_state.tour_step = next_step
                        sw_on = next_step >= 2
                        st.session_state.swaps_applied = sw_on
                        st.session_state.disabled_swaps = set()
                        _sync_swap_checkboxes(swap_ids, sw_on)
                        if next_step == 3:
                            st.session_state.pending_coach_q = "Kya main shaam ko balcony khol sakta hoon?"
                        st.rerun()
                elif st.button("Done ✓", type="primary", width="stretch"):
                    st.session_state.tour_step = None
                    st.rerun()
            with b3:
                if st.button("✕", width="stretch"):
                    st.session_state.tour_step = None
                    st.rerun()


def main() -> None:
    """Main Streamlit application entrypoint."""
    city_presets = get_city_presets()
    city_map = {c.id: c for c in city_presets}
    persona_map = get_persona_schedules()

    _init_session_state(city_map, persona_map)
    handle_url_query_params()
    gemini_key, google_aq_key = _render_sidebar(city_map, persona_map)

    active_preset = city_map[st.session_state.city_id]
    active_hourly = st.session_state.live_hourly if st.session_state.live_hourly else active_preset.hourly
    active_location_name = st.session_state.custom_city_name or active_preset.name
    active_lat = float(st.session_state.active_lat)
    active_lon = float(st.session_state.active_lon)

    budget_result = evaluate_daily_air_budget(
        blocks=st.session_state.blocks,
        hourly=active_hourly,
        daily_budget_target_ug=int(st.session_state.daily_target),
    )
    all_swap_ids = [s.id for s in budget_result.swapOptions]

    # Top Header
    hdr_left, hdr_right = st.columns([3, 1.4])
    with hdr_left:
        st.title("Personal Air Budget & Schedule Optimizer")
        coach_badge = (
            "Gemini 2.5 Flash Structured JSON"
            if gemini_key.strip()
            else "Grounded Deterministic Coach (Zero-Key Ready)"
        )
        aq_badge = "Google Maps AQ + Open-Meteo" if google_aq_key.strip() else "Live Open-Meteo + GPS"
        render_header_badges(coach_badge, aq_badge)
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
            _sync_swap_checkboxes(all_swap_ids, False)
            st.session_state.tour_step = 1
            st.rerun()

    render_live_location_bar(
        active_lat=active_lat,
        active_lon=active_lon,
        active_location_name=active_location_name,
        city_map=city_map,
    )
    _render_judge_tour_banner(all_swap_ids)

    # Effective schedule calculation
    if st.session_state.swaps_applied:
        effective_blocks = [
            budget_result.optimizedBlocks[idx]
            if (
                (m := next((s for s in budget_result.swapOptions if s.activityId == base_b.id), None))
                and m.id not in st.session_state.disabled_swaps
            )
            else base_b
            for idx, base_b in enumerate(budget_result.baselineBlocks)
        ]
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

    # Hero KPI + Recommended Swaps
    hero_left, hero_right = st.columns([1.35, 1])
    with hero_left:
        cig_text = (
            f"~{base_cigs:.1f} → ~{disp_cigs:.1f} cig-eq./day"
            if st.session_state.swaps_applied and effective_savings_ug > 0
            else f"~{disp_cigs:.1f} cigarettes/day eq."
        )
        driver_text = f"Top driver: {top_driver.title} ({top_driver.doseUg} µg)" if top_driver else ""
        sync_text = f" · Synced {st.session_state.last_synced}" if st.session_state.last_synced else ""
        render_hero_card(
            location_name=active_location_name,
            lat=active_lat,
            lon=active_lon,
            live_source=st.session_state.live_source,
            sync_text=sync_text,
            now_label=now_pt.label,
            now_aqi=now_pt.aqi,
            now_pm25=now_pt.pm25,
            displayed_dose=displayed_dose,
            daily_target_ug=budget_result.dailyBudgetTargetUg,
            is_over=is_over,
            swaps_applied=st.session_state.swaps_applied,
            savings_pct=effective_savings_pct,
            savings_ug=effective_savings_ug,
            cig_text=cig_text,
            driver_text=driver_text,
            avg_pm25_day=avg_pm25_day,
        )
        progress_ratio = min(
            1.0,
            displayed_dose
            / max(budget_result.baselineDoseUg * 1.15, budget_result.dailyBudgetTargetUg * 1.4, 1),
        )
        st.progress(
            progress_ratio,
            text=(
                "All-day severe smog (> 250 µg/m³ every hour) — indoor substitution active."
                if budget_result.isAllDaySevere
                else f"Cleanest window today: {budget_result.cleanestWindow.label} "
                f"({budget_result.cleanestWindow.avgPm25} µg/m³) · Baseline: {budget_result.baselineDoseUg:,} µg"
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
            next_state = not st.session_state.swaps_applied
            st.session_state.swaps_applied = next_state
            st.session_state.disabled_swaps = set()
            _sync_swap_checkboxes(all_swap_ids, next_state)
            st.rerun()

    with hero_right:
        st.subheader(f"Recommended Schedule Swaps ({len(budget_result.swapOptions)})")
        if not budget_result.swapOptions:
            st.info(
                f"Your schedule is already well protected for {active_location_name}. "
                "Switch to Delhi (Live) or Severe >250 to test swaps."
            )
        else:
            for swap in budget_result.swapOptions:
                chk_key = f"chk-{swap.id}"
                if chk_key not in st.session_state:
                    st.session_state[chk_key] = st.session_state.swaps_applied and (
                        swap.id not in st.session_state.disabled_swaps
                    )
                st.checkbox(
                    f"**{swap.activityTitle}** · {swap.baselineDoseUg} → {swap.optimizedDoseUg} µg "
                    f"(−{swap.estimatedSavingsUg} µg)",
                    key=chk_key,
                    on_change=_on_swap_checkbox_toggle,
                    args=(swap.id, all_swap_ids),
                )
                st.caption(swap.plainReason)

    st.divider()

    # Home Advisor + Grounded Coach Context
    defaults_map = {"bedroom": (120.0, 9.5), "living": (280.0, 10.0), "studio": (450.0, 10.0)}
    eff_area, eff_ceil = defaults_map.get(
        st.session_state.home_room_preset,
        (float(st.session_state.home_area_sqft), float(st.session_state.home_ceiling_ft)),
    )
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

    # 2-Column Main Workspace
    ws_left, ws_right = st.columns([1.35, 0.95], gap="large")
    with ws_left:
        if st.session_state.persona_id == "senior":
            render_senior_care_playbook(budget_result)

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
            render_charts_tab(
                active_hourly=active_hourly,
                budget_result=budget_result,
                effective_blocks=effective_blocks,
                swaps_applied=st.session_state.swaps_applied,
                cur_hour=cur_hour,
                now_label=now_pt.label,
            )
        with tab_schedule:
            render_schedule_tab(effective_blocks)
        with tab_home_alerts:
            render_home_and_alerts_tab(
                active_location_name=active_location_name,
                active_hourly=active_hourly,
                budget_result=budget_result,
                home_result=home_result,
            )
        with tab_map:
            render_telemetry_map_tab(
                active_location_name=active_location_name,
                active_lat=active_lat,
                active_lon=active_lon,
                live_source=st.session_state.live_source,
                now_pt=now_pt,
                budget_result=budget_result,
            )
        with tab_arch:
            render_guardrails_tab(
                active_location_name=active_location_name,
                persona_name=persona_map[st.session_state.persona_id]["name"],
                budget_result=budget_result,
                displayed_dose=displayed_dose,
                effective_savings_pct=effective_savings_pct,
                disp_cigs=disp_cigs,
                coach_ctx=coach_ctx,
            )

    with ws_right:
        render_assistant_chatbot(
            active_location_name=active_location_name,
            persona_name=persona_map[st.session_state.persona_id]["name"],
            budget_result=budget_result,
            coach_ctx=coach_ctx,
            gemini_key=gemini_key,
        )


main()
