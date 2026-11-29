import type {
  GeneratedNotificationMessage,
  HourlyForecastPoint,
  NotificationPreferences,
  NotificationSlot,
} from '../types/airBudget';
import { formatHourLabel, getAqiBand } from '../engine/doseEngine';

export const DEFAULT_NOTIFICATION_PREFS: NotificationPreferences = {
  masterEnabled: true,
  slots: [
    { id: 'morning', label: 'Morning Check-In', time24: '07:00', enabled: true },
    { id: 'afternoon', label: 'Afternoon Window Check', time24: '13:30', enabled: true },
    { id: 'evening', label: 'Evening Peak Update', time24: '18:00', enabled: true },
    { id: 'night', label: 'Night Sleep Prep', time24: '22:00', enabled: false },
  ],
};

export function buildSlotNotificationMessage(
  slot: NotificationSlot,
  hourly: HourlyForecastPoint[],
  cleanestWindowLabel: string
): GeneratedNotificationMessage {
  const [hStr, mStr] = slot.time24.split(':');
  const hourInt = Math.max(0, Math.min(23, parseInt(hStr || '8', 10) || 0));
  const minInt = Math.max(0, Math.min(59, parseInt(mStr || '0', 10) || 0));
  const timeDisplay = formatHourLabel(hourInt + minInt / 60);

  const pt = hourly.find((h) => h.hour === hourInt) ?? hourly[0];
  const band = getAqiBand(pt.aqi);

  let action = '';
  if (slot.id === 'morning') {
    action =
      pt.aqi > 200
        ? 'High morning smog. Shift your walk indoors and pack an N95 for your commute.'
        : `Cleanest window today is ${cleanestWindowLabel}. Plan outdoor chores then.`;
  } else if (slot.id === 'afternoon') {
    action =
      pt.aqi <= 220
        ? 'Cleanest air of the day. Good time to open windows for 30 minutes or run errands.'
        : 'Air remains elevated—keep windows closed and limit outdoor exertion.';
  } else if (slot.id === 'evening') {
    action =
      pt.aqi > 180
        ? 'Evening inversion building. Close balcony doors and keep your Air Budget on track.'
        : 'Evening commute moderate—wear an N95 if riding on arterial roads.';
  } else {
    action =
      pt.aqi > 150
        ? 'Seal bedroom windows and run your purifier on Low/Sleep mode overnight.'
        : 'Keep bedroom vents filtered for restful recovery sleep.';
  }

  return {
    slotId: slot.id,
    slotLabel: slot.label,
    timeDisplay,
    hour: hourInt,
    aqi: pt.aqi,
    aqiCategory: band.label,
    pm25: Math.round(pt.pm25),
    headline: `${timeDisplay} · AQI ${pt.aqi} (${band.label})`,
    body: `${timeDisplay} · AQI ${pt.aqi} (${band.label}) — ${action}`,
  };
}

export async function triggerBrowserNotification(
  msg: GeneratedNotificationMessage,
  cityName: string
): Promise<'browser' | 'toast-only'> {
  if (typeof window === 'undefined' || !('Notification' in window)) {
    return 'toast-only';
  }
  try {
    let permission = Notification.permission;
    if (permission === 'default') {
      permission = await Notification.requestPermission();
    }
    if (permission === 'granted') {
      new Notification(`AirBudget (${cityName}) · ${msg.headline}`, {
        body: msg.body,
        tag: `airbudget-${msg.slotId}`,
      });
      return 'browser';
    }
  } catch {
    // Fallback cleanly to in-app lock-screen toast preview
  }
  return 'toast-only';
}

