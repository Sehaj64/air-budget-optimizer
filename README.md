# Personal Air Budget & Schedule Optimizer

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://air-budget-optimizer-yci2remlczofv9kmnsl36c.streamlit.app/)

- **Live Demo (Streamlit Cloud)**: https://air-budget-optimizer-yci2remlczofv9kmnsl36c.streamlit.app/
- **GitHub Repository**: https://github.com/Sehaj64/air-budget-optimizer

An urban air quality decision assistant built with **Python 3.11 (FastAPI + Pydantic + Streamlit + pytest)** and **React + TypeScript + Vite**, featuring deterministic inhaled-PM2.5 exposure modeling, one-click smart schedule swaps, zero-hardware home ventilation guidance, opt-in time-of-day phone/browser AQI check-ins, and browser-native multilingual voice Q&A (English, Hindi, Hinglish).

## Architecture

1. **Python Backend (`backend/`)**
   - `backend/dose_engine.py`: Deterministic inhaled PM2.5 formula (`PM2.5 × Ventilation Rate × Duration × Protection Factor`), cleanest-window scanner, and all-day severe smog (`PM2.5 > 250 µg/m³`) indoor substitution handler.
   - `backend/home_advisor.py`: Room volume + purifier CADR (ACH & halving-time) estimator and 30-minute cross-ventilation window detector.
   - `backend/air_data.py`: Zero-key 24-hour presets (Delhi NCR, Bengaluru, Mumbai, Severe Smog Day) + live Open-Meteo Air Quality API fetcher with automatic preset fallback.
   - `backend/gemini_coach.py`: Grounded Gemini API structured-JSON coach with automatic English / Hindi / Hinglish detection and deterministic grounded fallback (zero LLM arithmetic).
   - `backend/notifications.py`: Time-of-day AQI alert composer and RFC-5545 recurring `.ics` phone calendar reminder generator.
   - `backend/main.py` & `app.py`: FastAPI REST API (`/api/health`, `/api/presets`, `/api/air-data/live`, `/api/evaluate`, `/api/home-advisor`, `/api/coach`, `/api/notifications/ics`) that also serves the compiled Vite frontend bundle.

2. **Interactive Frontend (`src/`)**
   - Mirrors the deterministic engines client-side as a graceful fallback while connecting automatically to the Python FastAPI runtime.
   - Includes a 24-hour interactive PM2.5 curve + Cumulative Daily Air Budget (µg) curve + before/after bar comparison chart, Berkeley Earth cigarette-equivalent & top-driver badges, editable daily schedule builder, Zero-Hardware Home Advisor, multi-turn multilingual Web Speech Voice Coach, Opt-in Phone/Browser AQI Notifications, and an interactive 4-step Guided Judge Tour.

## Quick Start (Python Single-Server Mode)

```bash
# 1. Install Python & Node dependencies
pip install -r requirements.txt
npm install

# 2. Build the frontend bundle
npm run build

# 3. Run the Python FastAPI app (serves API + UI on http://127.0.0.1:8000)
python app.py
```

## Running Tests

```bash
# Run Python pytest suite (unit + FastAPI integration tests)
python -m pytest -v backend/tests

# Run TypeScript Vitest suite
npm test
```

## Deploying Live Preview (Hackathon Submission)

- **Streamlit Community Cloud (Live)**: https://air-budget-optimizer-yci2remlczofv9kmnsl36c.streamlit.app/ — Entry point `streamlit_app.py` (uses `requirements.txt` + `backend/` deterministic engines, Altair charts, live GPS/Open-Meteo, Home Advisor, `.ICS` download, and Grounded Multilingual Coach).
- **Docker / Google Cloud Run / Railway / Hugging Face Spaces**: Uses the multi-stage [Dockerfile](Dockerfile) (`npm run build` + `python app.py` binding `0.0.0.0:$PORT`).
- **Render**: Connect this repository and deploy with [render.yaml](render.yaml) (Docker runtime, health check `/api/health`).
- **Vercel (Static Client-Side Fallback)**: Deploy directly with [vercel.json](vercel.json) — all deterministic math, city presets, live Open-Meteo location search/GPS, and grounded voice Q&A also work client-side without a backend.

See [SUBMISSION_BLOG.md](SUBMISSION_BLOG.md) for the Build-in-Public blog narrative and 60-second judge demo script.
