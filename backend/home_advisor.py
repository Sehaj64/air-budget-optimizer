from __future__ import annotations

import math
from typing import List

from .dose_engine import (
    find_cleanest_window,
    format_hour_label,
    is_all_day_severe_smog,
    sample_window_air,
)
from .models import HomeAdvisorConfig, HomeAdvisorResult, HourlyForecastPoint, PurifierTier

PURIFIER_CADR_M3_HR: dict[PurifierTier, float] = {
    "none": 0.0,
    "basic": 200.0,
    "hepa": 400.0,
}


def evaluate_home_advisor(
    config: HomeAdvisorConfig,
    hourly: List[HourlyForecastPoint],
) -> HomeAdvisorResult:
    room_volume_m3 = max(12.0, config.areaSqFt * config.ceilingFt * 0.0283168)
    cadr_m3_hr = (
        0.0
        if config.purifierTier == "none"
        else float(
            config.customCadrM3Hr
            if config.customCadrM3Hr is not None
            else PURIFIER_CADR_M3_HR[config.purifierTier]
        )
    )
    ach_purifier = cadr_m3_hr / room_volume_m3
    safest_vent = find_cleanest_window(hourly, 0.5, 9.0, 18.0)
    severe_all_day = is_all_day_severe_smog(hourly)

    evening_outdoor, _ = sample_window_air(hourly, 19.0, 11.0)
    baseline_indoor_pm25 = round(evening_outdoor * 0.36)

    k_infil = 0.35
    k_dep = 0.20
    steady_ratio = (
        (k_infil * 0.6) / (k_infil + ach_purifier * 0.55 + k_dep)
        if cadr_m3_hr > 0
        else 0.36
    )
    optimized_indoor_pm25 = max(8, round(evening_outdoor * min(0.36, steady_ratio)))

    minutes_to_halve = (
        max(6, round((math.log(2.0) / (ach_purifier + k_dep)) * 60.0))
        if ach_purifier > 0
        else None
    )

    if config.purifierTier == "basic":
        rec_hours = 14 if severe_all_day else 9
        rec_schedule = (
            f"High for 45 min after {format_hour_label(safest_vent.endHour)} sealing, "
            f"then Medium/Sleep overnight ({rec_hours}h total)."
        )
    elif config.purifierTier == "hepa":
        rec_hours = 12 if severe_all_day else 8
        rec_schedule = (
            f"Turbo for 25 min at 6:00 PM peak onset, then Whisper/Sleep mode overnight "
            f"({rec_hours}h total)."
        )
    else:
        rec_hours = 0
        rec_schedule = "No purifier selected — focus on timing window seals & damp mopping."

    if severe_all_day:
        checklist = [
            (
                "All-day severe smog (> 250 µg/m³): keep balcony & exterior windows sealed all day; "
                "avoid cross-ventilation."
            ),
            "Use damp microfibre wiping instead of dry sweeping so settled PM2.5 does not resuspend.",
            (
                "Run kitchen exhaust only while cooking and seal door gaps with draft stoppers."
                if config.purifierTier == "none"
                else (
                    f"Run purifier continuously on High/Sleep ({ach_purifier:.1f} ACH); "
                    f"indoor PM2.5 drops by half every ~{minutes_to_halve} min after sealing."
                )
            ),
        ]
    else:
        checklist = [
            (
                f"Open opposite windows for 30 min during {safest_vent.label} "
                f"(outdoor ~{safest_vent.avgPm25} µg/m³) to flush stale indoor CO₂."
            ),
            (
                f"Close & latch windows by {format_hour_label(min(17.5, safest_vent.endHour + 2))} "
                "before evening inversion builds."
            ),
            (
                (
                    "Without a purifier, keeping windows shut during evening peak "
                    "cuts indoor PM2.5 by ~64% vs open windows."
                )
                if config.purifierTier == "none"
                else (
                    f"Your {config.purifierTier.upper()} unit delivers {ach_purifier:.1f} ACH "
                    f"in this {round(room_volume_m3)} m³ room—halving PM2.5 in ~{minutes_to_halve} min."
                )
            ),
        ]

    return HomeAdvisorResult(
        roomVolumeM3=round(room_volume_m3),
        cadrM3Hr=cadr_m3_hr,
        achPurifier=round(ach_purifier, 1),
        safestVentWindow=safest_vent,
        baselineIndoorEveningPm25=baseline_indoor_pm25,
        optimizedIndoorEveningPm25=optimized_indoor_pm25,
        recommendedPurifierHours=rec_hours,
        recommendedModeSchedule=rec_schedule,
        minutesToHalveIndoorPm25=minutes_to_halve,
        actionChecklist=checklist,
    )
