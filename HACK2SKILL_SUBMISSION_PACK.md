# Hack2skill PromptWars — Submission Pack (Copy-Paste Ready)

## 1. Challenges
`[Challenge 6] Urban Air Quality Assistant`

## 2. Public GitHub Repository Link
`https://github.com/Sehaj64/air-budget-optimizer`

## 3. Project Deployed Link
`https://air-budget-optimizer-yci2remlczofv9kmnsl36c.streamlit.app/`

*(Note: Verify in Streamlit Cloud -> Manage app -> Settings -> Sharing that the app is set to **Public** so judges can open it without logging in.)*

## 4. Project Demo Video Submission
Local MP4 ready to upload to YouTube (Unlisted) / Google Drive / LinkedIn:
`C:\Users\Preet\.gemini\antigravity\scratch\air-budget-optimizer\demo\airbudget_hackathon_demo.mp4`

---

## 5. Describe the changes/updates made in the deployed version (Under 1024 chars)

```text
Upgraded from static AQI into a Personal Air Budget & Schedule Optimizer live on Streamlit Cloud (streamlit_app.py) + FastAPI/React:
1. Deterministic Dose Engine: Models PM2.5 × Ventilation × Duration × Protection Factor, cutting a Delhi NCR commuter day from 1,270 µg to 620 µg (−51%) with cigarette-eq. (~2.9 → ~1.4/day) & top-driver badges.
2. Live Location & Maps: Added browser GPS + IP geolocation, global city search, quick live metros (Open-Meteo + Google Maps AQ API), and live map.
3. Always-Visible Voice/Text Chatbot: Moved the EN/HI/Hinglish assistant onto the main workspace with Web Speech voice I/O & JSON grounding.
4. Senior Asthma Mode & Home Advisor: Added midday clinic/walk rescheduling, indoor care playbook, room CADR/ACH math, Cumulative Budget chart, 60s Judge Tour, and .ICS alerts.
```

---

## 6. Mention the Gen AI services utilized in the submission, and where did you utilize it? (Under 1024 chars)

```text
1. Google Gemini 2.5 Flash (google-genai SDK) in backend/gemini_coach.py: Powers the always-visible multilingual AirBudget Assistant Chatbot across Streamlit (streamlit_app.py) and FastAPI (backend/main.py).
Where & How Utilized: All PM2.5 doses, cleanest windows, and room CADR metrics are computed deterministically in Python first (dose_engine.py, home_advisor.py). Gemini receives ONLY that pre-computed JSON summary (zero LLM arithmetic) using response_mime_type="application/json" and strict response_schema enforcement to return spokenReply, summaryPoints, and groundedNumbersCited in English, Hindi, or Hinglish—with automatic deterministic fallback if offline or without an API key.
2. Google Maps Air Quality API (v1/forecast:lookup) in backend/air_data.py: Optionally provides live 24-hour hourly pollutant forecasts (PM2.5, PM10, NO2, O3, AQI) when a Google Maps AQ key is supplied, paired with zero-key Open-Meteo fallback.
```

---

## 7. LinkedIn Post Content (Attach `airbudget_hackathon_demo.mp4`)

```text
Most air quality apps stop at a single scary number: "AQI 377 — Very Poor."
That doesn't tell a commuter, runner, or parent with asthma WHAT to change today.

For Google & Hack2skill PromptWars (Challenge 6: Urban Air Quality Assistant), I built and deployed the Personal Air Budget & Schedule Optimizer — turning static AQI into an actionable daily microgram (µg) exposure budget!

What it does in 60 seconds:
✅ Deterministic PM2.5 Dose Engine: Models PM2.5 × Ventilation Rate × Duration × Protection Factor. On a Delhi NCR winter day, three practical habit swaps (shifting an evening run to the 1:00 PM clean window, wearing an N95 on commute, and midday cross-ventilation + HEPA) cut inhaled exposure from 1,270 µg down to 620 µg (−51% | ~2.9 → ~1.4 cigarettes/day eq.).
✅ Always-Visible Multilingual AI Coach: Powered by Google Gemini 2.5 Flash with strict structured JSON schemas — answers in English, Hindi, or Hinglish using browser voice input/output while citing ONLY pre-computed Python JSON numbers (zero LLM math hallucinations).
✅ Practical Senior Parent with Asthma Mode: Automatically reschedules morning walks & clinic/temple visits to warmer midday sunshine, avoids suffocating mask fatigue, and flags zero-hardware indoor triggers (wet mopping, avoiding incense during sealed hours).
✅ Live GPS & Real-Time City AQI: Instant browser GPS + global city search via Open-Meteo & Google Maps Air Quality API, plus Zero-Hardware Home CADR Advisor and downloadable recurring .ICS phone reminders.

🔗 Try the Live App: https://air-budget-optimizer-yci2remlczofv9kmnsl36c.streamlit.app/
💻 GitHub Repo: https://github.com/Sehaj64/air-budget-optimizer

Would love your feedback on the demo video below! 👇

#PromptWars #Hack2skill #GoogleAI #Gemini #AirQuality #Sustainability #Python #Streamlit #GenAI #BuildInPublic
```

## 8. LinkedIn Post Field (in Hack2skill Form)
After publishing the LinkedIn post above with `airbudget_hackathon_demo.mp4` attached, copy the post's URL (`https://www.linkedin.com/posts/...`) and paste it into the **LinkedIn Post** field on Hack2skill.
