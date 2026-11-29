from __future__ import annotations

from datetime import datetime
import json
import logging
from typing import Dict, List, Optional
import urllib.error
import urllib.parse
import urllib.request

from .dose_engine import format_hour_label, pm25_to_indian_aqi
from .models import CityPreset, HourlyForecastPoint, PersonaId, ScheduleBlock

logger = logging.getLogger(__name__)


def _https_json_request(
    url: str,
    *,
    data: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    method: str = "GET",
    timeout: int = 6,
) -> dict:
    """Execute an HTTPS-only JSON request with explicit scheme validation."""
    if not url.startswith("https://"):
        raise ValueError(f"Only HTTPS URLs are permitted: {url}")
    req_headers = {"User-Agent": "AirBudgetOptimizer/1.0", **(headers or {})}
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - scheme verified above
        return json.loads(resp.read().decode("utf-8"))


CITY_COORDS: Dict[str, tuple[float, float, str, str]] = {
    "delhi": (28.6139, 77.2090, "Delhi NCR", "Winter inversion + morning/evening traffic rush"),
    "bengaluru": (12.9716, 77.5946, "Bengaluru", "Moderate corridor traffic + afternoon breeze"),
    "mumbai": (19.0760, 72.8777, "Mumbai", "Coastal sea-breeze dispersion vs evening calm"),
    "severe": (28.6692, 77.4538, "Severe Smog Edge Case", "All-day severe episode (PM2.5 > 250 µg/m³ every hour)"),
}


def _build_hourly(pm_values: List[float], no2_base: float, o3_base: float) -> List[HourlyForecastPoint]:
    points: List[HourlyForecastPoint] = []
    for hour, pm25 in enumerate(pm_values):
        pm10 = round(pm25 * 1.48)
        no2 = round(no2_base + (22 if 8 <= hour <= 10 or 18 <= hour <= 21 else 0))
        o3 = round(o3_base + (26 if 12 <= hour <= 16 else 0))
        points.append(
            HourlyForecastPoint(
                hour=hour,
                label=format_hour_label(hour),
                pm25=round(pm25, 1),
                pm10=pm10,
                no2=no2,
                o3=o3,
                aqi=pm25_to_indian_aqi(pm25),
                source="preset",
            )
        )
    return points


DELHI_PM25 = [
    215, 210, 205, 200, 205, 215,
    225, 225, 220, 220, 190, 160,
    125, 95, 95, 115, 155, 220,
    210, 225, 235, 240, 230, 220,
]

BENGALURU_PM25 = [
    58, 54, 50, 48, 49, 55,
    68, 86, 98, 92, 76, 62,
    50, 44, 42, 48, 60, 78,
    92, 96, 88, 76, 68, 62,
]

MUMBAI_PM25 = [
    88, 84, 80, 78, 82, 92,
    112, 128, 134, 118, 96, 78,
    64, 58, 56, 62, 78, 102,
    124, 136, 132, 118, 104, 94,
]

SEVERE_PM25 = [
    315, 310, 305, 300, 308, 320,
    340, 355, 365, 350, 325, 295,
    275, 265, 268, 282, 305, 335,
    350, 360, 355, 345, 330, 320,
]


def get_city_presets() -> List[CityPreset]:
    return [
        CityPreset(
            id="delhi",
            name="Delhi NCR",
            regionLabel="North India · Winter Inversion",
            lat=28.6139,
            lon=77.2090,
            description=(
                "Reference winter urban day: 9 AM commute peak (220 µg/m³), "
                "1:30 PM clean window (95 µg/m³), 6 PM inversion buildup (210 µg/m³)."
            ),
            hourly=_build_hourly(DELHI_PM25, 42, 28),
        ),
        CityPreset(
            id="bengaluru",
            name="Bengaluru",
            regionLabel="South India · Corridor Traffic",
            lat=12.9716,
            lon=77.5946,
            description=(
                "Moderate urban traffic profile with clean afternoon dispersion "
                "(42–44 µg/m³) and rush-hour spikes."
            ),
            hourly=_build_hourly(BENGALURU_PM25, 34, 36),
        ),
        CityPreset(
            id="mumbai",
            name="Mumbai",
            regionLabel="West Coast · Sea Breeze Cycle",
            lat=19.0760,
            lon=72.8777,
            description="Midday sea breeze clears PM2.5 to ~56 µg/m³ before evening land-breeze trapping.",
            hourly=_build_hourly(MUMBAI_PM25, 38, 34),
        ),
        CityPreset(
            id="severe",
            name="Severe Smog Day",
            regionLabel="Edge Case · PM2.5 > 250 All Day",
            lat=28.6692,
            lon=77.4538,
            description=(
                "All-day severe smog episode where every hour exceeds 250 µg/m³—"
                "triggers indoor substitution instead of outdoor rescheduling."
            ),
            hourly=_build_hourly(SEVERE_PM25, 68, 24),
        ),
    ]


def get_persona_schedules() -> Dict[PersonaId, dict]:
    return {
        "commuter": {
            "id": "commuter",
            "name": "Two-Wheeler Commuter",
            "tagline": "Open-road rush-hour ride + evening workout",
            "dailyBudgetTargetUg": 650,
            "blocks": [
                ScheduleBlock(
                    id="commute",
                    title="Morning commute",
                    category="commute",
                    startHour=9,
                    durationHours=0.75,
                    ventilationRateM3Hr=1.3,
                    protectionMode="none",
                    flexible=True,
                    notes="Two-wheeler ride on arterial road (9 AM rush vs 10 AM + N95).",
                ),
                ScheduleBlock(
                    id="office",
                    title="Office indoors (8 hr)",
                    category="indoor_work",
                    startHour=10,
                    durationHours=8,
                    ventilationRateM3Hr=0.56,
                    protectionMode="indoors_closed",
                    flexible=False,
                    notes="Fixed office hours inside closed AC/filtered workspace.",
                ),
                ScheduleBlock(
                    id="run",
                    title="Outdoor run (45 min)",
                    category="outdoor_exercise",
                    startHour=18,
                    durationHours=0.75,
                    ventilationRateM3Hr=2.8,
                    protectionMode="none",
                    flexible=True,
                    canSubstituteIndoor=True,
                    indoorSubstituteTitle="Indoor bodyweight & mobility (45 min)",
                    notes="High breathing rate (2.8 m³/hr) makes peak-hour timing critical.",
                ),
                ScheduleBlock(
                    id="home",
                    title="Home evening & sleep",
                    category="home_evening",
                    startHour=19,
                    durationHours=12,
                    ventilationRateM3Hr=0.4,
                    protectionMode="indoors_closed",
                    flexible=True,
                    notes="7 PM window venting vs 2 PM midday flush + HEPA sleep mode.",
                ),
            ],
        },
        "runner": {
            "id": "runner",
            "name": "Morning Runner",
            "tagline": "High-ventilation endurance training + errands",
            "dailyBudgetTargetUg": 550,
            "blocks": [
                ScheduleBlock(
                    id="morning-run",
                    title="Morning tempo run (60 min)",
                    category="outdoor_exercise",
                    startHour=6.5,
                    durationHours=1.0,
                    ventilationRateM3Hr=2.8,
                    protectionMode="none",
                    flexible=True,
                    canSubstituteIndoor=True,
                    indoorSubstituteTitle="Indoor treadmill / indoor cardio (45 min)",
                    notes="Early morning inversion traps cold smog near ground level.",
                ),
                ScheduleBlock(
                    id="wfh",
                    title="Remote work indoors (8 hr)",
                    category="indoor_work",
                    startHour=9,
                    durationHours=8,
                    ventilationRateM3Hr=0.45,
                    protectionMode="indoors_closed",
                    flexible=False,
                ),
                ScheduleBlock(
                    id="errand",
                    title="Evening market walk (45 min)",
                    category="errand",
                    startHour=19,
                    durationHours=0.75,
                    ventilationRateM3Hr=1.15,
                    protectionMode="none",
                    flexible=True,
                    canSubstituteIndoor=False,
                ),
                ScheduleBlock(
                    id="sleep",
                    title="Home night & sleep (10 hr)",
                    category="sleep",
                    startHour=21,
                    durationHours=10,
                    ventilationRateM3Hr=0.4,
                    protectionMode="indoors_closed",
                    flexible=True,
                ),
            ],
        },
        "senior": {
            "id": "senior",
            "name": "Senior Parent with Asthma",
            "tagline": "Stricter airway budget + indoor air sensitivity",
            "dailyBudgetTargetUg": 380,
            "blocks": [
                ScheduleBlock(
                    id="morning-tea",
                    title="Morning balcony & garden walk (45 min)",
                    category="errand",
                    startHour=7,
                    durationHours=0.75,
                    ventilationRateM3Hr=1.0,
                    protectionMode="none",
                    flexible=True,
                    canSubstituteIndoor=True,
                    indoorSubstituteTitle="Indoor hallway stretching & pranayama",
                    notes="7 AM winter inversion traps cold smog; move to midday sunshine or indoor pranayama.",
                ),
                ScheduleBlock(
                    id="day-home",
                    title="Daytime indoors (9 hr)",
                    category="indoor_work",
                    startHour=9,
                    durationHours=9,
                    ventilationRateM3Hr=0.4,
                    protectionMode="indoors_open",
                    flexible=True,
                    notes="Keeping windows open all day increases indoor PM2.5 infiltration.",
                ),
                ScheduleBlock(
                    id="clinic",
                    title="Afternoon/evening clinic or temple visit (45 min)",
                    category="errand",
                    startHour=18,
                    durationHours=0.75,
                    ventilationRateM3Hr=1.0,
                    protectionMode="none",
                    flexible=True,
                    canSubstituteIndoor=False,
                    notes="Flexible errand — shift from 6 PM peak to midday clean window for easier breathing.",
                ),
                ScheduleBlock(
                    id="night-rest",
                    title="Evening & night sleep (11 hr)",
                    category="sleep",
                    startHour=20,
                    durationHours=11,
                    ventilationRateM3Hr=0.38,
                    protectionMode="indoors_closed",
                    flexible=True,
                ),
            ],
        },
    }


def fetch_live_open_meteo(lat: float, lon: float) -> Optional[List[HourlyForecastPoint]]:
    """Fetch 24-hour live & forecast hourly air quality from Open-Meteo Air Quality API (zero API key)."""
    try:
        params = urllib.parse.urlencode(
            {
                "latitude": lat,
                "longitude": lon,
                "hourly": "pm2_5,pm10,nitrogen_dioxide,ozone",
                "timezone": "auto",
                "forecast_days": 1,
            }
        )
        url = f"https://air-quality-api.open-meteo.com/v1/air-quality?{params}"
        data = _https_json_request(url, timeout=6)
        hourly_data = data.get("hourly", {})
        times = hourly_data.get("time", [])
        pm25_list = hourly_data.get("pm2_5", [])
        pm10_list = hourly_data.get("pm10", [])
        no2_list = hourly_data.get("nitrogen_dioxide", [])
        o3_list = hourly_data.get("ozone", [])

        if len(times) < 24 or len(pm25_list) < 24:
            return None

        result: List[HourlyForecastPoint] = []
        for idx in range(24):
            pm25 = float(pm25_list[idx] or 25.0)
            pm10 = float(pm10_list[idx] or pm25 * 1.4)
            no2 = float(no2_list[idx] or 20.0)
            o3 = float(o3_list[idx] or 30.0)
            hour = idx
            try:
                hour = datetime.fromisoformat(times[idx]).hour
            except ValueError:
                hour = idx
            result.append(
                HourlyForecastPoint(
                    hour=hour,
                    label=format_hour_label(hour),
                    pm25=round(pm25, 1),
                    pm10=round(pm10, 1),
                    no2=round(no2, 1),
                    o3=round(o3, 1),
                    aqi=pm25_to_indian_aqi(pm25),
                    source="open-meteo",
                )
            )
        result.sort(key=lambda p: p.hour)
        return result
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Open-Meteo live fetch failed: %s", exc)
        return None


def fetch_live_google_aq(
    lat: float,
    lon: float,
    api_key: str,
) -> Optional[List[HourlyForecastPoint]]:
    """
    Optional Google Maps Air Quality API (hourly 24h forecast) integration.
    Triggered when a user/judge supplies a Google Maps AQ API key; falls back to Open-Meteo otherwise.
    """
    key = (api_key or "").strip()
    if not key:
        return None
    try:
        url = f"https://airquality.googleapis.com/v1/forecast:lookup?key={urllib.parse.quote(key)}"
        payload = json.dumps(
            {
                "location": {"latitude": lat, "longitude": lon},
                "pageSize": 24,
                "extraComputations": ["POLLUTANT_CONCENTRATION", "LOCAL_AQI"],
            }
        ).encode("utf-8")
        data = _https_json_request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
            timeout=6,
        )
        forecasts = data.get("hourlyForecasts") or []
        if len(forecasts) < 12:
            return None

        by_hour: Dict[int, HourlyForecastPoint] = {}
        for item in forecasts[:24]:
            dt_str = item.get("dateTime", "")
            try:
                hr = datetime.fromisoformat(dt_str.replace("Z", "+00:00")).hour
            except ValueError:
                hr = len(by_hour) % 24
            pollutants = {
                p.get("code"): p.get("concentration", {}).get("value", 0.0)
                for p in item.get("pollutants", [])
            }
            pm25 = float(pollutants.get("pm25", 35.0))
            pm10 = float(pollutants.get("pm10", pm25 * 1.45))
            no2 = float(pollutants.get("no2", 22.0))
            o3 = float(pollutants.get("o3", 30.0))
            indexes = item.get("indexes") or []
            fallback_aqi = pm25_to_indian_aqi(pm25)
            aqi_val = int(indexes[0].get("aqi", fallback_aqi)) if indexes else fallback_aqi
            by_hour[hr] = HourlyForecastPoint(
                hour=hr,
                label=format_hour_label(hr),
                pm25=round(pm25, 1),
                pm10=round(pm10, 1),
                no2=round(no2, 1),
                o3=round(o3, 1),
                aqi=max(0, min(500, aqi_val)),
                source="google-aq",
            )
        if len(by_hour) < 24:
            return None
        return [by_hour[h] for h in range(24)]
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Google Air Quality fetch failed: %s", exc)
        return None


FALLBACK_CITIES = [
    {"name": "Gurugram", "admin1": "Haryana", "country": "India", "latitude": 28.4595, "longitude": 77.0266},
    {"name": "Noida", "admin1": "Uttar Pradesh", "country": "India", "latitude": 28.5355, "longitude": 77.3910},
    {"name": "Pune", "admin1": "Maharashtra", "country": "India", "latitude": 18.5204, "longitude": 73.8567},
    {"name": "Hyderabad", "admin1": "Telangana", "country": "India", "latitude": 17.3850, "longitude": 78.4867},
    {"name": "Chennai", "admin1": "Tamil Nadu", "country": "India", "latitude": 13.0827, "longitude": 80.2707},
    {"name": "Kolkata", "admin1": "West Bengal", "country": "India", "latitude": 22.5726, "longitude": 88.3639},
    {"name": "Jaipur", "admin1": "Rajasthan", "country": "India", "latitude": 26.9124, "longitude": 75.7873},
    {"name": "Lucknow", "admin1": "Uttar Pradesh", "country": "India", "latitude": 26.8467, "longitude": 80.9462},
    {"name": "Ahmedabad", "admin1": "Gujarat", "country": "India", "latitude": 23.0225, "longitude": 72.5714},
    {"name": "Chandigarh", "admin1": "Chandigarh", "country": "India", "latitude": 30.7333, "longitude": 76.7794},
    {"name": "Patna", "admin1": "Bihar", "country": "India", "latitude": 25.5941, "longitude": 85.1376},
    {"name": "Delhi", "admin1": "Delhi", "country": "India", "latitude": 28.6139, "longitude": 77.2090},
    {"name": "Bengaluru", "admin1": "Karnataka", "country": "India", "latitude": 12.9716, "longitude": 77.5946},
    {"name": "Mumbai", "admin1": "Maharashtra", "country": "India", "latitude": 19.0760, "longitude": 72.8777},
]


def search_locations(query: str, limit: int = 6) -> List[dict]:
    """Search global cities via Open-Meteo Geocoding API with offline Indian-city fallback."""
    q = query.strip()
    if len(q) < 2:
        return []
    try:
        params = urllib.parse.urlencode(
            {"name": q, "count": limit, "language": "en", "format": "json"}
        )
        url = f"https://geocoding-api.open-meteo.com/v1/search?{params}"
        data = _https_json_request(url, timeout=5)
        results = data.get("results") or []
        formatted = []
        for r in results:
            name = r.get("name", "")
            admin1 = r.get("admin1", "")
            country = r.get("country", "")
            label_parts = [p for p in [name, admin1, country] if p]
            formatted.append(
                {
                    "name": name,
                    "regionLabel": ", ".join(label_parts[1:]) if len(label_parts) > 1 else country,
                    "displayName": ", ".join(label_parts[:2]) if len(label_parts) >= 2 else name,
                    "lat": float(r["latitude"]),
                    "lon": float(r["longitude"]),
                }
            )
        if formatted:
            return formatted
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Geocoding API failed, using local fallback: %s", exc)

    lower = q.lower()
    matches = [
        {
            "name": c["name"],
            "regionLabel": f"{c['admin1']}, {c['country']}",
            "displayName": f"{c['name']}, {c['admin1']}",
            "lat": c["latitude"],
            "lon": c["longitude"],
        }
        for c in FALLBACK_CITIES
        if lower in c["name"].lower() or lower in c["admin1"].lower()
    ]
    return matches[:limit]


def reverse_geocode_location(lat: float, lon: float) -> dict:
    """Resolve user GPS coordinates into a friendly locality/city name."""
    try:
        params = urllib.parse.urlencode(
            {"latitude": lat, "longitude": lon, "localityLanguage": "en"}
        )
        url = f"https://api.bigdatacloud.net/data/reverse-geocode-client?{params}"
        data = _https_json_request(url, timeout=5)
        city = data.get("city") or data.get("locality") or data.get("principalSubdivision")
        region = data.get("principalSubdivision") or data.get("countryName") or ""
        if city:
            display = f"{city}, {region}" if region and region != city else city
            return {"name": city, "regionLabel": region, "displayName": display, "lat": lat, "lon": lon}
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Reverse geocoding failed: %s", exc)
    return {
        "name": f"Location ({lat:.2f}, {lon:.2f})",
        "regionLabel": f"{lat:.3f}°N, {lon:.3f}°E",
        "displayName": f"My Location ({lat:.2f}, {lon:.2f})",
        "lat": lat,
        "lon": lon,
    }
