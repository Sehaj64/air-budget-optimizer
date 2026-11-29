# Building a Personal Air Budget & Schedule Optimizer for Hack2skill PromptWars

- **Live App**: https://air-budget-optimizer-yci2remlczofv9kmnsl36c.streamlit.app/
- **GitHub Repository**: https://github.com/Sehaj64/air-budget-optimizer

## The Problem: Static AQI Tells You the Air Is Bad, Not What to Do Today

Most air quality apps stop at a single number—*"AQI 377 (Very Poor)"*—leaving urban commuters, runners, and families guessing how much pollution they actually breathe across their day or which small schedule shift actually helps. A person resting indoors does not inhale the same PM2.5 mass as someone running at 6:00 PM beside rush-hour traffic.

**Personal Air Budget & Schedule Optimizer** reframes daily air exposure as an actionable **microgram (µg) budget**:

$$\text{Activity Dose (µg)} = \text{PM2.5 (µg/m}^3\text{)} \times \text{Ventilation Rate (m}^3\text{/hr)} \times \text{Duration (hr)} \times \text{Protection Factor}$$

On a reference winter urban day in Delhi NCR, three practical habit swaps—moving an evening run to the 1:00 PM midday dispersion window, wearing a well-fitted N95 mask on a two-wheeler commute, and airing out the home at midday before sealing up with a HEPA purifier—cut simulated daily inhaled PM2.5 from **1,270 µg down to 620 µg (−51%)**, with zero smart-home hardware required.

---

## Architecture: Four Decoupled Layers

1. **Location-Wise Air Data Layer (`backend/air_data.py`)**: Zero-key 24-hour presets (**Delhi NCR**, **Bengaluru**, **Mumbai**, and an **All-Day Severe Smog** edge case), plus live 24-hour forecasts via **GPS geolocation / global city search** (Open-Meteo Air Quality + optional Google Maps Air Quality API).
2. **Deterministic Dose & Home Advisor Engines (`backend/dose_engine.py`, `backend/home_advisor.py`)**: Pure Python (with TypeScript parity) calculating exact per-block µg doses, cleanest daytime windows, room ACH, and PM2.5 halving times.
3. **Grounded Multilingual Gemini Voice Coach (`backend/gemini_coach.py`)**: Detects English, Hindi, or Hinglish via browser Web Speech API and responds in 2–3 spoken sentences citing only pre-computed JSON numbers.
4. **Interactive Dashboard & Opt-In Phone Alerts (`src/`, `backend/notifications.py`)**: Interactive 24h PM2.5 curve (with live "Now" marker), Cumulative Daily Air Budget (µg) trajectory chart, before/after comparison bars, Berkeley Earth cigarette-equivalent context, granular swap toggles, browser `Notification` API previews, recurring `.ics` phone lock-screen calendar reminders, and a 4-step interactive Judge Tour bar.

---

## Prompt Engineering Strategy & Guardrails

Rather than generating the entire app in one mega-prompt, we built in four tight iterations and enforced four runtime guardrails:

1. **Separate Math From Language**: Never ask an LLM to calculate PM2.5 doses in prose. Python computes `baselineDoseUg`, `optimizedDoseUg`, `cleanestWindow`, and `swapOptions`, passing a strict JSON summary to Gemini solely for plain-language explanation.
2. **Enforce Structured JSON Outputs**: Coach replies use `response_schema` JSON enforcement and fall back seamlessly to a deterministic grounded engine when offline or without an API key.
3. **Ground Multilingual Voice Replies**: When asked *"Kya main shaam ko balcony khol sakta hoon?"*, the coach detects Hinglish, cites the exact peak PM2.5 hour to keep doors closed, and points to the day's 30-minute cross-ventilation window.
4. **Handle Edge Cases Explicitly**:
   - *All-day severe smog (`PM2.5 > 250 µg/m³` every hour)*: Automatically disables outdoor rescheduling and recommends indoor workout substitution + HEPA filtration.
   - *Rounding parity bug caught during tests*: Python's `round(214.5)` uses banker's rounding (`214`) while JavaScript `Math.round(214.5)` rounds half-up (`215`). Adding `round_half_up` in `dose_engine.py` guaranteed exact parity across backend and client fallback.

---

## 60-Second Judge Demo Script

1. **0–15s**: Open the live app on the default **Delhi NCR · Two-Wheeler Commuter** preset (**1,270 µg — Over Daily Limit**).
2. **15–30s**: Click **Apply Smart Swaps (−51%)** (or toggle individual swap cards) and watch the gauge drop to **620 µg (Within Daily Budget)**.
3. **30–45s**: Click the Hinglish chip *"Kya main shaam ko balcony khol sakta hoon?"* in the **Grounded Voice Coach** and inspect the pre-computed JSON payload.
4. **45–60s**: Click **Test 6:00 PM Alert** in **Opt-In Phone & Browser AQI Check-Ins**, or click **Use My Location (GPS)** / search any city (e.g., *Pune*, *Gurugram*) for live local air data.
