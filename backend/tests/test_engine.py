from __future__ import annotations

from backend.air_data import get_city_presets, get_persona_schedules, search_locations
from backend.dose_engine import (
    compute_block_dose,
    evaluate_daily_air_budget,
    is_all_day_severe_smog,
)
from backend.gemini_coach import ask_gemini_coach, detect_language
from backend.home_advisor import evaluate_home_advisor
from backend.models import CoachContextPayload, CoachContextSwap, HomeAdvisorConfig, NotificationSlot
from backend.notifications import generate_ics_calendar


def test_delhi_commuter_reference_budget():
    presets = {c.id: c for c in get_city_presets()}
    delhi = presets["delhi"]
    commuter = get_persona_schedules()["commuter"]

    result = evaluate_daily_air_budget(
        blocks=commuter["blocks"],
        hourly=delhi.hourly,
        daily_budget_target_ug=commuter["dailyBudgetTargetUg"],
    )

    # Exact verification: baseline & optimized equal sum of blocks
    assert result.baselineDoseUg == sum(b.doseUg for b in result.baselineBlocks)
    assert result.optimizedDoseUg == sum(b.doseUg for b in result.optimizedBlocks)

    # Exact reference winter-day scenario numbers (1,270 µg -> 620 µg, -51%)
    assert result.baselineDoseUg == 1270
    assert result.optimizedDoseUg == 620
    assert result.savingsPercent == 51
    assert result.baselineStatus == "over"
    assert result.optimizedStatus == "within"
    assert result.cleanestWindow.startHour == 13.0
    assert result.cleanestWindow.avgPm25 == 95


def test_run_dose_formula_matches_441_ug():
    presets = {c.id: c for c in get_city_presets()}
    delhi = presets["delhi"]
    commuter = get_persona_schedules()["commuter"]
    run_block = [b for b in commuter["blocks"] if b.id == "run"][0]
    computed = compute_block_dose(run_block, delhi.hourly)
    # 210 * 2.8 * 0.75 * 1.0 = 441
    assert computed.doseUg == 441


def test_all_day_severe_smog_triggers_indoor_substitution():
    presets = {c.id: c for c in get_city_presets()}
    severe = presets["severe"]
    commuter = get_persona_schedules()["commuter"]

    assert is_all_day_severe_smog(severe.hourly) is True
    result = evaluate_daily_air_budget(commuter["blocks"], severe.hourly, 650)
    assert result.isAllDaySevere is True
    indoor_swaps = [s for s in result.swapOptions if s.swapType == "indoor_substitute"]
    assert len(indoor_swaps) == 1
    assert result.optimizedDoseUg < result.baselineDoseUg * 0.4


def test_home_advisor_cadr_and_vent_window():
    presets = {c.id: c for c in get_city_presets()}
    delhi = presets["delhi"]
    res = evaluate_home_advisor(
        HomeAdvisorConfig(roomPreset="bedroom", areaSqFt=120, ceilingFt=9.5, purifierTier="hepa"),
        delhi.hourly,
    )
    assert res.roomVolumeM3 == 32
    assert res.safestVentWindow.avgPm25 == 95
    assert res.minutesToHalveIndoorPm25 is not None and res.minutesToHalveIndoorPm25 < 15
    assert res.optimizedIndoorEveningPm25 < res.baselineIndoorEveningPm25


def test_multilingual_grounded_coach_hinglish_and_hindi():
    presets = {c.id: c for c in get_city_presets()}
    delhi = presets["delhi"]
    commuter = get_persona_schedules()["commuter"]
    budget = evaluate_daily_air_budget(commuter["blocks"], delhi.hourly, 650)

    ctx = CoachContextPayload(
        cityName=delhi.name,
        personaName=commuter["name"],
        baselineDoseUg=budget.baselineDoseUg,
        optimizedDoseUg=budget.optimizedDoseUg,
        savingsUg=budget.savingsUg,
        savingsPercent=budget.savingsPercent,
        dailyBudgetTargetUg=budget.dailyBudgetTargetUg,
        isAllDaySevere=budget.isAllDaySevere,
        cleanestWindow=budget.cleanestWindow,
        peakHour=budget.peakHour,
        homeVentWindowLabel="1:00 PM – 1:30 PM",
        purifierSummary="12.5 ACH HEPA",
        swapOptions=[
            CoachContextSwap(
                activityId=s.activityId,
                activityTitle=s.activityTitle,
                suggestedHourLabel="1:00 PM",
                maskAction=s.suggestedProtectionMode,
                estimatedSavingsUg=s.estimatedSavingsUg,
                plainReason=s.plainReason,
            )
            for s in budget.swapOptions
        ],
    )

    hinglish = ask_gemini_coach("Kya main shaam ko balcony khol sakta hoon?", ctx)
    assert hinglish.language == "hinglish"
    assert "balcony" in hinglish.spokenReply.lower()
    assert str(budget.peakHour.pm25) in hinglish.spokenReply

    assert detect_language("क्या मैं बाहर दौड़ सकता हूँ?") == "hi"

    cig_reply = ask_gemini_coach("How many cigarettes is my exposure equal to?", ctx)
    assert cig_reply.language == "en"
    assert "cigarettes" in cig_reply.spokenReply.lower()
    assert str(budget.baselineDoseUg) in cig_reply.spokenReply


def test_senior_asthma_open_window_daytime_swap():
    presets = {c.id: c for c in get_city_presets()}
    delhi = presets["delhi"]
    senior = get_persona_schedules()["senior"]
    result = evaluate_daily_air_budget(senior["blocks"], delhi.hourly, senior["dailyBudgetTargetUg"])
    assert any(s.activityId == "day-home" for s in result.swapOptions)
    clinic_swap = next((s for s in result.swapOptions if s.activityId == "clinic"), None)
    assert clinic_swap is not None
    assert clinic_swap.swapType == "reschedule"
    assert 12.0 <= clinic_swap.suggestedStartHour <= 15.0
    assert result.optimizedDoseUg < result.baselineDoseUg


def test_ics_generation_contains_enabled_slots_and_valarm():
    presets = {c.id: c for c in get_city_presets()}
    delhi = presets["delhi"]
    slots = [
        NotificationSlot(id="morning", label="Morning Check-In", time24="07:00", enabled=True),
        NotificationSlot(id="afternoon", label="Afternoon Window", time24="13:30", enabled=False),
        NotificationSlot(id="evening", label="Evening Peak", time24="18:00", enabled=True),
    ]
    ics = generate_ics_calendar("Delhi NCR", slots, delhi.hourly, "1:00 PM – 2:00 PM")
    assert "BEGIN:VCALENDAR" in ics
    assert ics.count("BEGIN:VEVENT") == 2
    assert ics.count("BEGIN:VALARM") == 2
    assert "RRULE:FREQ=DAILY" in ics


def test_location_search_returns_coordinates():
    results = search_locations("Pune")
    assert len(results) >= 1
    assert "Pune" in results[0]["name"] or any("Pune" in r["name"] for r in results)
    first = results[0]
    assert -90 <= first["lat"] <= 90
    assert -180 <= first["lon"] <= 180


def test_clean_air_commute_does_not_force_n95():
    presets = {c.id: c for c in get_city_presets()}
    # Bengaluru has clean/moderate air; test a clean 40 µg/m³ day
    clean_hourly = [
        pt.model_copy(update={"pm25": 40.0, "aqi": 67}) for pt in presets["bengaluru"].hourly
    ]
    commute = [b for b in get_persona_schedules()["commuter"]["blocks"] if b.id == "commute"]
    result = evaluate_daily_air_budget(commute, clean_hourly, 650)
    assert len(result.swapOptions) == 0


def test_night_commute_preserves_departure_when_shift_window_is_empty():
    delhi = get_city_presets()[0]
    commute = next(b for b in get_persona_schedules()["commuter"]["blocks"] if b.category == "commute")
    night = commute.model_copy(update={"startHour": 1.0, "flexible": True})
    result = evaluate_daily_air_budget([night], delhi.hourly, 650)
    assert result.optimizedBlocks[0].startHour == 1.0
    assert result.swapOptions[0].swapType == "mask"
    assert result.savingsUg > 0


def test_outdoor_activity_longer_than_daytime_window_stays_in_place():
    run = next(b for b in get_persona_schedules()["commuter"]["blocks"] if b.id == "run")
    long_run = run.model_copy(update={"durationHours": 15.0})
    result = evaluate_daily_air_budget([long_run], get_city_presets()[0].hourly, 650)
    assert result.optimizedBlocks == result.baselineBlocks
    assert result.swapOptions == []
