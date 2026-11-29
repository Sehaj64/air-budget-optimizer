from __future__ import annotations

from typing import List

import altair as alt
import pandas as pd
import streamlit as st

from backend.models import ComputedBlockDose, DailyBudgetResult, HourlyForecastPoint


def compute_cumulative_series(
    hourly: List[HourlyForecastPoint],
    blocks: list[ComputedBlockDose],
) -> list[int]:
    """Compute cumulative hourly PM2.5 (µg) progression across 24 hours."""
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


def render_charts_tab(
    *,
    active_hourly: List[HourlyForecastPoint],
    budget_result: DailyBudgetResult,
    effective_blocks: list[ComputedBlockDose],
    swaps_applied: bool,
    cur_hour: int,
    now_label: str,
) -> None:
    """Render the interactive 24h PM2.5 curve, cumulative budget trajectory, and comparison bars."""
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
                x1=1,
                x2=1,
                y1=1,
                y2=0,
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

        now_rule = (
            alt.Chart(pd.DataFrame({"x": [cur_hour]}))
            .mark_rule(strokeDash=[3, 3], color="#0d9488", strokeWidth=2)
            .encode(x="x:Q")
        )
        layers.append(now_rule)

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
            blk_color = "#0d9488" if swaps_applied else "#d97706"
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

        severe_rule = (
            alt.Chart(pd.DataFrame({"y": [250]}))
            .mark_rule(strokeDash=[5, 4], color="#dc2626")
            .encode(y="y:Q")
        )
        layers.append(severe_rule)

        st.altair_chart(alt.layer(*layers).properties(height=320), width="stretch")
        if not budget_result.isAllDaySevere:
            st.caption(
                f"Shaded teal band = cleanest daytime window ({budget_result.cleanestWindow.label}, "
                f"{budget_result.cleanestWindow.avgPm25} µg/m³). Teal vertical line = current hour ({now_label}). "
                "Red dashed line = Severe smog threshold (250 µg/m³)."
            )

    elif chart_mode == "Cumulative Budget Curve (µg)":
        base_cum = compute_cumulative_series(active_hourly, budget_result.baselineBlocks)
        opt_cum = compute_cumulative_series(active_hourly, effective_blocks)
        cum_rows = []
        for hr in range(24):
            cum_rows.append(
                {"Hour": hr, "Trajectory": "Baseline (Unoptimized)", "Cumulative PM2.5 (µg)": base_cum[hr]}
            )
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
