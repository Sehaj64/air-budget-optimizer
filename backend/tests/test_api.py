from __future__ import annotations

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_api_health_and_presets():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["runtime"] == "python-fastapi"

    presets_res = client.get("/api/presets")
    assert presets_res.status_code == 200
    data = presets_res.json()
    assert len(data["cities"]) == 4
    assert set(data["personas"].keys()) == {"commuter", "runner", "senior"}


def test_api_evaluate_and_home_advisor():
    presets = client.get("/api/presets").json()
    delhi_hourly = presets["cities"][0]["hourly"]
    commuter_blocks = presets["personas"]["commuter"]["blocks"]

    eval_res = client.post(
        "/api/evaluate",
        json={
            "blocks": commuter_blocks,
            "hourly": delhi_hourly,
            "dailyBudgetTargetUg": 650,
        },
    )
    assert eval_res.status_code == 200
    body = eval_res.json()
    assert body["baselineDoseUg"] == 1270
    assert body["optimizedDoseUg"] == 620
    assert body["savingsPercent"] == 51

    home_res = client.post(
        "/api/home-advisor",
        json={
            "config": {
                "roomPreset": "bedroom",
                "areaSqFt": 120,
                "ceilingFt": 9.5,
                "purifierTier": "hepa",
            },
            "hourly": delhi_hourly,
        },
    )
    assert home_res.status_code == 200
    home_body = home_res.json()
    assert home_body["roomVolumeM3"] == 32
    assert home_body["minutesToHalveIndoorPm25"] is not None


def test_api_coach_and_ics_and_location_search():
    presets = client.get("/api/presets").json()
    delhi_hourly = presets["cities"][0]["hourly"]
    commuter_blocks = presets["personas"]["commuter"]["blocks"]
    eval_body = client.post(
        "/api/evaluate",
        json={
            "blocks": commuter_blocks,
            "hourly": delhi_hourly,
            "dailyBudgetTargetUg": 650,
        },
    ).json()

    coach_res = client.post(
        "/api/coach",
        json={
            "question": "Kya main shaam ko balcony khol sakta hoon?",
            "context": {
                "cityName": "Delhi NCR",
                "personaName": "Two-Wheeler Commuter",
                "baselineDoseUg": eval_body["baselineDoseUg"],
                "optimizedDoseUg": eval_body["optimizedDoseUg"],
                "savingsUg": eval_body["savingsUg"],
                "savingsPercent": eval_body["savingsPercent"],
                "dailyBudgetTargetUg": 650,
                "isAllDaySevere": False,
                "cleanestWindow": eval_body["cleanestWindow"],
                "peakHour": eval_body["peakHour"],
                "homeVentWindowLabel": "1:00 PM – 1:30 PM",
                "purifierSummary": "12.5 ACH (HEPA)",
                "swapOptions": [],
            },
        },
    )
    assert coach_res.status_code == 200
    coach_body = coach_res.json()
    assert coach_body["language"] == "hinglish"
    assert coach_body["source"] == "deterministic-grounded"

    ics_res = client.post(
        "/api/notifications/ics",
        json={
            "cityName": "Delhi NCR",
            "slots": [
                {"id": "morning", "label": "Morning Check-In", "time24": "07:00", "enabled": True},
                {"id": "evening", "label": "Evening Peak", "time24": "18:00", "enabled": True},
            ],
            "hourly": delhi_hourly,
            "cleanestWindowLabel": "1:00 PM – 2:00 PM",
        },
    )
    assert ics_res.status_code == 200
    assert "text/calendar" in ics_res.headers["content-type"]
    assert "BEGIN:VCALENDAR" in ics_res.text

    loc_res = client.get("/api/locations/search?q=Gurugram")
    assert loc_res.status_code == 200
    assert len(loc_res.json()["results"]) >= 1


def test_security_headers_and_input_validation():
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "SAMEORIGIN"

    bad_lat = client.get("/api/locations/reverse?lat=999&lon=77")
    assert bad_lat.status_code == 422

    presets = client.get("/api/presets").json()
    delhi_hourly = presets["cities"][0]["hourly"]
    ics_injected = client.post(
        "/api/notifications/ics",
        json={
            "cityName": "Delhi\r\nMETHOD:CANCEL",
            "slots": [
                {"id": "morning", "label": "Morning", "time24": "07:00", "enabled": True}
            ],
            "hourly": delhi_hourly,
            "cleanestWindowLabel": "1:00 PM\nBAD:LINE",
        },
    )
    assert ics_injected.status_code == 200
    assert "\r\nMETHOD:CANCEL" not in ics_injected.text
    assert "\nBAD:LINE" not in ics_injected.text


def test_empty_forecast_is_rejected_before_evaluation():
    payloads = {
        "/api/evaluate": {"blocks": []},
        "/api/home-advisor": {"config": {}},
        "/api/notifications/ics": {"cityName": "Delhi", "slots": [], "cleanestWindowLabel": "1 PM"},
    }
    for path, payload in payloads.items():
        response = client.post(path, json={**payload, "hourly": []})
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "hourly"]
