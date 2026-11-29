from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .air_data import (
    CITY_COORDS,
    fetch_live_google_aq,
    fetch_live_open_meteo,
    get_city_presets,
    get_persona_schedules,
    reverse_geocode_location,
    search_locations,
)
from .dose_engine import evaluate_daily_air_budget
from .gemini_coach import ask_gemini_coach
from .home_advisor import evaluate_home_advisor
from .models import (
    CoachRequest,
    CoachStructuredResponse,
    DailyBudgetResult,
    EvaluateRequest,
    HomeAdvisorRequest,
    HomeAdvisorResult,
    IcsExportRequest,
)
from .notifications import generate_ics_calendar

app = FastAPI(
    title="Personal Air Budget & Schedule Optimizer API",
    version="1.0.0",
    description=(
        "Deterministic inhaled-PM2.5 engine, Home Advisor, live Open-Meteo integration, "
        "and grounded Gemini Voice Coach."
    ),
)

_raw_origins = os.environ.get("ALLOWED_ORIGINS", "*").strip()
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()] or ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach baseline defensive HTTP security headers to all API and static responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "runtime": "python-fastapi", "engine": "deterministic-v1"}


@app.get("/api/presets")
def presets() -> dict:
    cities = [c.model_dump() for c in get_city_presets()]
    personas = {
        k: {**v, "blocks": [b.model_dump() for b in v["blocks"]]}
        for k, v in get_persona_schedules().items()
    }
    return {"cities": cities, "personas": personas}


@app.get("/api/locations/search")
def locations_search(q: str = Query(default="", min_length=2, max_length=100)) -> dict:
    return {"results": search_locations(q)}


@app.get("/api/locations/reverse")
def locations_reverse(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
) -> dict:
    return reverse_geocode_location(lat, lon)


@app.get("/api/air-data/live")
def live_air_data(
    city: str = Query(default="delhi", max_length=40),
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lon: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    label: Optional[str] = Query(default=None, max_length=100),
    googleApiKey: Optional[str] = Query(default=None, max_length=256),
) -> dict:
    if lat is not None and lon is not None:
        coords = (lat, lon, label or f"Location ({lat:.2f}, {lon:.2f})", "Live Open-Meteo coordinates")
    else:
        coords = CITY_COORDS.get(city, CITY_COORDS["delhi"])

    if googleApiKey:
        google_hourly = fetch_live_google_aq(coords[0], coords[1], googleApiKey)
        if google_hourly is not None:
            return {
                "status": "live",
                "source": "google-aq",
                "cityName": coords[2],
                "lat": coords[0],
                "lon": coords[1],
                "hourly": [h.model_dump() for h in google_hourly],
            }

    live_hourly = fetch_live_open_meteo(coords[0], coords[1])
    if live_hourly is not None:
        return {
            "status": "live",
            "source": "open-meteo",
            "cityName": coords[2],
            "lat": coords[0],
            "lon": coords[1],
            "hourly": [h.model_dump() for h in live_hourly],
        }

    # Graceful preset fallback
    preset_map = {c.id: c for c in get_city_presets()}
    fallback = preset_map.get(city, preset_map["delhi"])  # type: ignore[arg-type]
    return {
        "status": "fallback",
        "source": "preset",
        "cityName": label or fallback.name,
        "lat": coords[0],
        "lon": coords[1],
        "hourly": [h.model_dump() for h in fallback.hourly],
    }


@app.post("/api/evaluate", response_model=DailyBudgetResult)
def evaluate(req: EvaluateRequest) -> DailyBudgetResult:
    return evaluate_daily_air_budget(
        blocks=req.blocks,
        hourly=req.hourly,
        daily_budget_target_ug=req.dailyBudgetTargetUg,
    )


@app.post("/api/home-advisor", response_model=HomeAdvisorResult)
def home_advisor(req: HomeAdvisorRequest) -> HomeAdvisorResult:
    return evaluate_home_advisor(config=req.config, hourly=req.hourly)


@app.post("/api/coach", response_model=CoachStructuredResponse)
def coach(req: CoachRequest) -> CoachStructuredResponse:
    return ask_gemini_coach(
        question=req.question,
        ctx=req.context,
        gemini_api_key=req.geminiApiKey,
    )


@app.post("/api/notifications/ics")
def export_ics(req: IcsExportRequest) -> PlainTextResponse:
    ics_text = generate_ics_calendar(
        city_name=req.cityName,
        slots=req.slots,
        hourly=req.hourly,
        cleanest_window_label=req.cleanestWindowLabel,
    )
    return PlainTextResponse(
        content=ics_text,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="airbudget-aqi-reminders.ics"'},
    )


# Serve Vite production bundle when built
DIST_DIR = Path(__file__).resolve().parent.parent / "dist"
if DIST_DIR.exists():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        dist_root = DIST_DIR.resolve()
        candidate = (dist_root / full_path).resolve()
        if (
            full_path
            and candidate.is_relative_to(dist_root)
            and candidate.exists()
            and candidate.is_file()
        ):
            return FileResponse(str(candidate))
        return FileResponse(str(dist_root / "index.html"))
