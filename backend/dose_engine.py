from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .models import (
    ActivityCategory,
    AqiBand,
    CleanestWindow,
    ComputedBlockDose,
    DailyBudgetResult,
    HourlyForecastPoint,
    PeakHourInfo,
    ProtectionMode,
    ScheduleBlock,
    SwapOption,
)

VENTILATION_RATES_M3_HR: Dict[ActivityCategory, float] = {
    "sleep": 0.4,
    "home_evening": 0.4,
    "indoor_work": 0.45,
    "commute": 1.3,
    "errand": 1.15,
    "outdoor_exercise": 2.8,
}

PROTECTION_FACTORS: Dict[ProtectionMode, float] = {
    "none": 1.0,
    "n95": 0.25,
    "indoors_open": 0.85,
    "indoors_closed": 0.362,
    "indoors_basic_purifier": 0.22,
    "indoors_hepa": 0.1333,
}


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def get_protection_factor(mode: ProtectionMode) -> float:
    return PROTECTION_FACTORS.get(mode, 1.0)


def get_aqi_band(aqi: float) -> AqiBand:
    if aqi <= 50:
        return AqiBand(label="Good", shortLabel="Good", tone="good")
    if aqi <= 100:
        return AqiBand(label="Satisfactory", shortLabel="Moderate", tone="moderate")
    if aqi <= 200:
        return AqiBand(label="Moderate", shortLabel="Moderate", tone="moderate")
    if aqi <= 300:
        return AqiBand(label="Poor", shortLabel="Poor", tone="poor")
    if aqi <= 400:
        return AqiBand(label="Very Poor", shortLabel="Very Poor", tone="verypoor")
    return AqiBand(label="Severe", shortLabel="Severe", tone="severe")


def pm25_to_indian_aqi(pm25: float) -> int:
    c = max(0.0, float(pm25))
    breakpoints: List[Tuple[float, float, float, float]] = [
        (0, 30, 0, 50),
        (30, 60, 51, 100),
        (60, 90, 101, 200),
        (90, 120, 201, 300),
        (120, 250, 301, 400),
        (250, 500, 401, 500),
    ]
    for clo, chi, ilo, ihi in breakpoints:
        if c <= chi:
            return round(((ihi - ilo) / (chi - clo)) * (c - clo) + ilo)
    return 500


def format_hour_label(hour_float: float) -> str:
    normalized = ((hour_float % 24) + 24) % 24
    h = math.floor(normalized)
    m = round((normalized - h) * 60)
    if m == 60:
        h = (h + 1) % 24
        m = 0
    period = "PM" if h >= 12 else "AM"
    h12 = 12 if h % 12 == 0 else h % 12
    if m == 0:
        return f"{h12}:00 {period}"
    return f"{h12}:{m:02d} {period}"


def sample_window_air(
    hourly: List[HourlyForecastPoint],
    start_hour: float,
    duration_hours: float,
) -> Tuple[float, float]:
    if not hourly or duration_hours <= 0:
        return 0.0, 0.0
    by_hour = {((pt.hour % 24) + 24) % 24: pt for pt in hourly}
    steps = max(1, round(duration_hours * 4))
    step_size = duration_hours / steps
    sum_pm25 = 0.0
    sum_aqi = 0.0
    for i in range(steps):
        t = start_hour + (i + 0.5) * step_size
        h = math.floor(((t % 24) + 24) % 24)
        pt = by_hour.get(h, hourly[0])
        sum_pm25 += pt.pm25
        sum_aqi += pt.aqi
    return sum_pm25 / steps, sum_aqi / steps


def compute_block_dose(
    block: ScheduleBlock,
    hourly: List[HourlyForecastPoint],
) -> ComputedBlockDose:
    avg_pm25, avg_aqi = sample_window_air(hourly, block.startHour, block.durationHours)
    pf = get_protection_factor(block.protectionMode)
    raw_dose = avg_pm25 * block.ventilationRateM3Hr * block.durationHours * pf
    return ComputedBlockDose(
        **block.model_dump(),
        avgPm25=round_half_up(avg_pm25),
        avgAqi=round_half_up(avg_aqi),
        protectionFactor=pf,
        doseUg=round_half_up(raw_dose),
        aqiCategory=get_aqi_band(avg_aqi),
    )


def find_cleanest_window(
    hourly: List[HourlyForecastPoint],
    duration_hours: float = 1.0,
    min_hour: float = 6.0,
    max_hour: float = 21.0,
) -> CleanestWindow:
    best_start = min_hour
    best_pm25 = float("inf")
    best_aqi = float("inf")

    h = min_hour
    while h <= max_hour - duration_hours + 0.001:
        avg_pm25, avg_aqi = sample_window_air(hourly, h, duration_hours)
        if avg_pm25 < best_pm25:
            best_pm25 = avg_pm25
            best_aqi = avg_aqi
            best_start = h
        h += 0.5

    end_hour = best_start + duration_hours
    return CleanestWindow(
        startHour=best_start,
        endHour=end_hour,
        avgPm25=round(best_pm25),
        avgAqi=round(best_aqi),
        label=f"{format_hour_label(best_start)} – {format_hour_label(end_hour)}",
    )


def is_all_day_severe_smog(hourly: List[HourlyForecastPoint]) -> bool:
    if not hourly:
        return False
    return all(pt.pm25 > 250 for pt in hourly)


def find_peak_hour(hourly: List[HourlyForecastPoint]) -> PeakHourInfo:
    peak = max(hourly, key=lambda pt: pt.pm25)
    return PeakHourInfo(
        hour=peak.hour,
        pm25=round(peak.pm25),
        aqi=round(peak.aqi),
        label=format_hour_label(peak.hour),
    )


def evaluate_daily_air_budget(
    blocks: List[ScheduleBlock],
    hourly: List[HourlyForecastPoint],
    daily_budget_target_ug: int,
) -> DailyBudgetResult:
    baseline_blocks = [compute_block_dose(b, hourly) for b in blocks]
    all_day_severe = is_all_day_severe_smog(hourly)
    cleanest_window = find_cleanest_window(hourly, 1.0, 6.0, 20.0)
    peak_hour = find_peak_hour(hourly)

    optimized_blocks: List[ComputedBlockDose] = []
    swap_options: List[SwapOption] = []

    for orig, base in zip(blocks, baseline_blocks):
        if orig.category in ("outdoor_exercise", "errand") and orig.flexible:
            if all_day_severe and orig.canSubstituteIndoor:
                sub_block = orig.model_copy(
                    update={
                        "title": orig.indoorSubstituteTitle
                        or f"{orig.title} (Indoor Substitution)",
                        "startHour": cleanest_window.startHour,
                        "ventilationRateM3Hr": round(orig.ventilationRateM3Hr * 0.72, 2),
                        "protectionMode": "indoors_hepa",
                    }
                )
                opt_computed = compute_block_dose(sub_block, hourly)
                optimized_blocks.append(opt_computed)
                savings = max(0, base.doseUg - opt_computed.doseUg)
                if savings > 0:
                    swap_options.append(
                        SwapOption(
                            id=f"swap-{orig.id}",
                            activityId=orig.id,
                            activityTitle=orig.title,
                            swapType="indoor_substitute",
                            suggestedStartHour=sub_block.startHour,
                            suggestedProtectionMode=sub_block.protectionMode,
                            suggestedTitle=sub_block.title,
                            baselineDoseUg=base.doseUg,
                            optimizedDoseUg=opt_computed.doseUg,
                            estimatedSavingsUg=savings,
                            plainReason=(
                                f"All-day severe smog (every hour > 250 µg/m³): no outdoor window is safe. "
                                f"Move workout indoors with HEPA air filtration to save {savings} µg."
                            ),
                        )
                    )
                continue

            best_win = find_cleanest_window(hourly, orig.durationHours, 6.0, 20.0)
            needs_mask = best_win.avgPm25 > 160 and orig.protectionMode == "none"
            next_mode: ProtectionMode = "n95" if needs_mask else orig.protectionMode
            shifted_block = orig.model_copy(
                update={"startHour": best_win.startHour, "protectionMode": next_mode}
            )
            opt_computed = compute_block_dose(shifted_block, hourly)
            savings = max(0, base.doseUg - opt_computed.doseUg)

            if savings >= 10:
                optimized_blocks.append(opt_computed)
                mask_note = " with an N95 mask" if needs_mask else ""
                swap_options.append(
                    SwapOption(
                        id=f"swap-{orig.id}",
                        activityId=orig.id,
                        activityTitle=orig.title,
                        swapType="reschedule",
                        suggestedStartHour=best_win.startHour,
                        suggestedProtectionMode=next_mode,
                        baselineDoseUg=base.doseUg,
                        optimizedDoseUg=opt_computed.doseUg,
                        estimatedSavingsUg=savings,
                        plainReason=(
                            f"Shift from {format_hour_label(orig.startHour)} ({base.avgPm25} µg/m³) "
                            f"to the {format_hour_label(best_win.startHour)} clean window ({opt_computed.avgPm25} µg/m³)"
                            f"{mask_note} to cut {savings} µg."
                        ),
                    )
                )
                continue

        if orig.category == "commute" and orig.protectionMode == "none" and base.avgPm25 >= 65:
            best_start = orig.startHour
            if orig.flexible:
                search_min = max(6.0, orig.startHour - 1.0)
                search_max = min(22.0, orig.startHour + 1.0 + orig.durationHours)
                win = find_cleanest_window(hourly, orig.durationHours, search_min, search_max)
                best_start = win.startHour

            masked_commute = orig.model_copy(
                update={"startHour": best_start, "protectionMode": "n95"}
            )
            opt_computed = compute_block_dose(masked_commute, hourly)
            savings = max(0, base.doseUg - opt_computed.doseUg)
            if savings > 0:
                optimized_blocks.append(opt_computed)
                shifted_note = (
                    f" and nudge departure to {format_hour_label(best_start)}"
                    if best_start != orig.startHour
                    else ""
                )
                swap_options.append(
                    SwapOption(
                        id=f"swap-{orig.id}",
                        activityId=orig.id,
                        activityTitle=orig.title,
                        swapType="mask",
                        suggestedStartHour=best_start,
                        suggestedProtectionMode="n95",
                        baselineDoseUg=base.doseUg,
                        optimizedDoseUg=opt_computed.doseUg,
                        estimatedSavingsUg=savings,
                        plainReason=(
                            f"Wear a well-fitted N95 mask{shifted_note} during commute to drop intake "
                            f"from {base.doseUg} µg to {opt_computed.doseUg} µg."
                        ),
                    )
                )
                continue

        if (
            orig.category in ("home_evening", "sleep")
            and orig.protectionMode in ("indoors_closed", "indoors_open", "indoors_basic_purifier")
        ) or (
            orig.category == "indoor_work"
            and orig.flexible
            and orig.protectionMode == "indoors_open"
        ):
            upgraded = orig.model_copy(update={"protectionMode": "indoors_hepa"})
            opt_computed = compute_block_dose(upgraded, hourly)
            savings = max(0, base.doseUg - opt_computed.doseUg)
            if savings >= 15:
                optimized_blocks.append(opt_computed)
                action_desc = (
                    f"Close windows before {peak_hour.label} peak, cross-ventilate for 30 min at "
                    f"{format_hour_label(cleanest_window.startHour)}, and filter indoor air"
                    if orig.protectionMode == "indoors_open"
                    else f"Ventilate home for 30 min during the {format_hour_label(cleanest_window.startHour)} "
                    f"window, seal windows before {peak_hour.label} peak, and run HEPA purifier overnight"
                )
                swap_options.append(
                    SwapOption(
                        id=f"swap-{orig.id}",
                        activityId=orig.id,
                        activityTitle=orig.title,
                        swapType="ventilation_purifier",
                        suggestedStartHour=orig.startHour,
                        suggestedProtectionMode="indoors_hepa",
                        baselineDoseUg=base.doseUg,
                        optimizedDoseUg=opt_computed.doseUg,
                        estimatedSavingsUg=savings,
                        plainReason=f"{action_desc} to save {savings} µg.",
                    )
                )
                continue

        optimized_blocks.append(base)

    baseline_dose_ug = sum(b.doseUg for b in baseline_blocks)
    optimized_dose_ug = sum(b.doseUg for b in optimized_blocks)
    savings_ug = max(0, baseline_dose_ug - optimized_dose_ug)
    savings_pct = (
        round((savings_ug / baseline_dose_ug) * 100) if baseline_dose_ug > 0 else 0
    )

    def get_status(dose: int) -> str:
        if dose <= daily_budget_target_ug:
            return "within"
        if dose <= daily_budget_target_ug * 1.10:
            return "near"
        return "over"

    return DailyBudgetResult(
        baselineBlocks=baseline_blocks,
        optimizedBlocks=optimized_blocks,
        baselineDoseUg=baseline_dose_ug,
        optimizedDoseUg=optimized_dose_ug,
        savingsUg=savings_ug,
        savingsPercent=savings_pct,
        dailyBudgetTargetUg=daily_budget_target_ug,
        baselineStatus=get_status(baseline_dose_ug),  # type: ignore[arg-type]
        optimizedStatus=get_status(optimized_dose_ug),  # type: ignore[arg-type]
        cleanestWindow=cleanest_window,
        isAllDaySevere=all_day_severe,
        peakHour=peak_hour,
        swapOptions=swap_options,
    )
