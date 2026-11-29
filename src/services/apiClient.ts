import type {
  CoachContextPayload,
  CoachStructuredResponse,
  DailyBudgetResult,
  HomeAdvisorConfig,
  HomeAdvisorResult,
  HourlyForecastPoint,
  NotificationSlot,
  ScheduleBlock,
} from '../types/airBudget';
import { evaluateDailyAirBudget, formatHourLabel, pm25ToIndianAqi } from '../engine/doseEngine';
import { evaluateHomeAdvisor } from '../engine/homeAdvisor';
import { buildDeterministicGroundedReply } from './geminiCoach';

const API_BASE = '';

export async function checkPythonBackend(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/api/health`, { method: 'GET' });
    if (!res.ok) return false;
    const data = await res.json();
    return data?.runtime === 'python-fastapi';
  } catch {
    return false;
  }
}

export async function evaluateScheduleRemoteOrLocal(
  blocks: ScheduleBlock[],
  hourly: HourlyForecastPoint[],
  dailyBudgetTargetUg: number
): Promise<{ result: DailyBudgetResult; engine: 'python-fastapi' | 'client-ts' }> {
  try {
    const res = await fetch(`${API_BASE}/api/evaluate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ blocks, hourly, dailyBudgetTargetUg }),
    });
    if (res.ok) {
      const data: DailyBudgetResult = await res.json();
      return { result: data, engine: 'python-fastapi' };
    }
  } catch {
    // Graceful client-side fallback
  }
  return {
    result: evaluateDailyAirBudget(blocks, hourly, dailyBudgetTargetUg),
    engine: 'client-ts',
  };
}

export async function evaluateHomeRemoteOrLocal(
  config: HomeAdvisorConfig,
  hourly: HourlyForecastPoint[]
): Promise<HomeAdvisorResult> {
  try {
    const res = await fetch(`${API_BASE}/api/home-advisor`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ config, hourly }),
    });
    if (res.ok) {
      return await res.json();
    }
  } catch {
    // Graceful client-side fallback
  }
  return evaluateHomeAdvisor(config, hourly);
}

export interface LocationMatch {
  name: string;
  regionLabel: string;
  displayName: string;
  lat: number;
  lon: number;
}

export async function searchLocationsRemoteOrLocal(query: string): Promise<LocationMatch[]> {
  const q = query.trim();
  if (q.length < 2) return [];
  try {
    const res = await fetch(`${API_BASE}/api/locations/search?q=${encodeURIComponent(q)}`);
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data?.results)) {
        return data.results;
      }
    }
  } catch {
    // Fallback to direct Open-Meteo Geocoding in static hosting
  }

  try {
    const url = `https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(q)}&count=6&language=en&format=json`;
    const res = await fetch(url);
    if (!res.ok) return [];
    const data = await res.json();
    return (data?.results || []).map((r: { name: string; admin1?: string; country?: string; latitude: number; longitude: number }) => ({
      name: r.name,
      regionLabel: [r.admin1, r.country].filter(Boolean).join(', '),
      displayName: [r.name, r.admin1].filter(Boolean).join(', '),
      lat: r.latitude,
      lon: r.longitude,
    }));
  } catch {
    return [];
  }
}

export async function reverseGeocodeRemoteOrLocal(lat: number, lon: number): Promise<LocationMatch> {
  try {
    const res = await fetch(`${API_BASE}/api/locations/reverse?lat=${lat}&lon=${lon}`);
    if (res.ok) {
      return await res.json();
    }
  } catch {
    // Direct browser fallback
  }
  try {
    const url = `https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${lat}&longitude=${lon}&localityLanguage=en`;
    const res = await fetch(url);
    if (res.ok) {
      const data = await res.json();
      const city = data.city || data.locality || data.principalSubdivision;
      const region = data.principalSubdivision || data.countryName || '';
      if (city) {
        return {
          name: city,
          regionLabel: region,
          displayName: region && region !== city ? `${city}, ${region}` : city,
          lat,
          lon,
        };
      }
    }
  } catch {
    // ignore
  }
  return {
    name: `Location (${lat.toFixed(2)}, ${lon.toFixed(2)})`,
    regionLabel: `${lat.toFixed(3)}°N, ${lon.toFixed(3)}°E`,
    displayName: `My Location (${lat.toFixed(2)}, ${lon.toFixed(2)})`,
    lat,
    lon,
  };
}

export async function fetchLiveAirData(
  cityId: string,
  lat: number,
  lon: number,
  label?: string,
  googleApiKey?: string
): Promise<{ hourly: HourlyForecastPoint[]; source: string; isLive: boolean; cityName?: string } | null> {
  try {
    const labelParam = label ? `&label=${encodeURIComponent(label)}` : '';
    const googleParam = googleApiKey ? `&googleApiKey=${encodeURIComponent(googleApiKey)}` : '';
    const res = await fetch(
      `${API_BASE}/api/air-data/live?city=${encodeURIComponent(cityId)}&lat=${lat}&lon=${lon}${labelParam}${googleParam}`
    );
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data?.hourly) && data.hourly.length === 24) {
        return {
          hourly: data.hourly,
          source: data.source || 'open-meteo',
          isLive: data.status === 'live',
          cityName: data.cityName,
        };
      }
    }
  } catch {
    // Direct browser Open-Meteo fallback if static hosting
  }

  try {
    const url = `https://air-quality-api.open-meteo.com/v1/air-quality?latitude=${lat}&longitude=${lon}&hourly=pm2_5,pm10,nitrogen_dioxide,ozone&timezone=auto&forecast_days=1`;
    const res = await fetch(url);
    if (!res.ok) return null;
    const data = await res.json();
    const h = data?.hourly;
    if (!h?.time || h.time.length < 24) return null;
    const hourly: HourlyForecastPoint[] = h.time.slice(0, 24).map((iso: string, idx: number) => {
      const parsedHour = /^\d{4}-\d{2}-\d{2}T(\d{2}):/.exec(iso);
      const hr = parsedHour ? Number(parsedHour[1]) : new Date(iso).getHours();
      const pm25 = Number(h.pm2_5?.[idx] ?? 25);
      return {
        hour: Number.isNaN(hr) ? idx : hr,
        label: formatHourLabel(Number.isNaN(hr) ? idx : hr),
        pm25: Number(pm25.toFixed(1)),
        pm10: Number((h.pm10?.[idx] ?? pm25 * 1.4).toFixed(1)),
        no2: Number((h.nitrogen_dioxide?.[idx] ?? 20).toFixed(1)),
        o3: Number((h.ozone?.[idx] ?? 30).toFixed(1)),
        aqi: pm25ToIndianAqi(pm25),
        source: 'open-meteo',
      };
    });
    hourly.sort((a, b) => a.hour - b.hour);
    return { hourly, source: 'open-meteo', isLive: true };
  } catch {
    return null;
  }
}

export async function askCoachRemoteOrLocal(
  question: string,
  context: CoachContextPayload,
  geminiApiKey?: string
): Promise<CoachStructuredResponse> {
  try {
    const res = await fetch(`${API_BASE}/api/coach`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, context, geminiApiKey: geminiApiKey || null }),
    });
    if (res.ok) {
      return await res.json();
    }
  } catch {
    // Graceful client fallback
  }
  return buildDeterministicGroundedReply(question, context);
}

export async function downloadIcsReminders(
  cityName: string,
  slots: NotificationSlot[],
  hourly: HourlyForecastPoint[],
  cleanestWindowLabel: string
): Promise<void> {
  let icsContent = '';
  try {
    const res = await fetch(`${API_BASE}/api/notifications/ics`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ cityName, slots, hourly, cleanestWindowLabel }),
    });
    if (res.ok) {
      icsContent = await res.text();
    }
  } catch {
    // Client-side ICS fallback
  }

  if (!icsContent) {
    const today = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    const lines = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'PRODID:-//AirBudget Optimizer//PromptWars AQI Alerts//EN',
      'CALSCALE:GREGORIAN',
      'METHOD:PUBLISH',
      `X-WR-CALNAME:AirBudget AQI Check-Ins (${cityName})`,
    ];
    for (const slot of slots.filter((s) => s.enabled)) {
      const [hh, mm] = slot.time24.split(':');
      lines.push(
        'BEGIN:VEVENT',
        `UID:airbudget-${slot.id}-${today}@promptwars.local`,
        `DTSTART:${today}T${hh.padStart(2, '0')}${(mm || '00').padStart(2, '0')}00`,
        'DURATION:PT5M',
        'RRULE:FREQ=DAILY',
        `SUMMARY:AirBudget · ${slot.label} AQI Check-In (${cityName})`,
        `DESCRIPTION:Check today's clean window (${cleanestWindowLabel}) in AirBudget Optimizer.`,
        'BEGIN:VALARM',
        'TRIGGER:PT0M',
        'ACTION:DISPLAY',
        `DESCRIPTION:AirBudget ${slot.label} AQI Check-In (${cityName})`,
        'END:VALARM',
        'END:VEVENT'
      );
    }
    lines.push('END:VCALENDAR');
    icsContent = lines.join('\r\n') + '\r\n';
  }

  const blob = new Blob([icsContent], { type: 'text/calendar;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'airbudget-aqi-reminders.ics';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

