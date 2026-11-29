import type {
  HomeAdvisorConfig,
  HomeAdvisorResult,
  HourlyForecastPoint,
  PurifierTier,
  RoomPresetId,
} from '../types/airBudget';
import { findCleanestWindow, formatHourLabel, isAllDaySevereSmog, sampleWindowAir } from './doseEngine';

export const ROOM_PRESETS: Record<
  Exclude<RoomPresetId, 'custom'>,
  { label: string; areaSqFt: number; ceilingFt: number }
> = {
  bedroom: { label: 'Bedroom (120 sq ft)', areaSqFt: 120, ceilingFt: 9.5 },
  living: { label: 'Living Room (280 sq ft)', areaSqFt: 280, ceilingFt: 10 },
  studio: { label: 'Studio / 1BHK (450 sq ft)', areaSqFt: 450, ceilingFt: 9.5 },
};

export const PURIFIER_CADR_M3_HR: Record<PurifierTier, number> = {
  none: 0,
  basic: 200,
  hepa: 400,
};

/**
 * Zero-hardware indoor air estimator using room volume, purifier CADR (Clean Air Delivery Rate),
 * and the 24-hour outdoor PM2.5 curve.
 */
export function evaluateHomeAdvisor(
  config: HomeAdvisorConfig,
  hourly: HourlyForecastPoint[]
): HomeAdvisorResult {
  // 1 cubic foot = 0.0283168 m³
  const roomVolumeM3 = Math.max(12, config.areaSqFt * config.ceilingFt * 0.0283168);
  const cadrM3Hr =
    config.purifierTier === 'none'
      ? 0
      : config.customCadrM3Hr ?? PURIFIER_CADR_M3_HR[config.purifierTier];

  // Air Changes per Hour from purifier
  const achPurifier = cadrM3Hr / roomVolumeM3;

  // Safest 30-min (0.5 hr) daytime cross-ventilation window between 9 AM and 6 PM
  const safestVentWindow = findCleanestWindow(hourly, 0.5, 9, 18);
  const severeAllDay = isAllDaySevereSmog(hourly);

  const eveningOutdoor = sampleWindowAir(hourly, 19, 11).avgPm25;
  // Standard closed-window infiltration ~0.36 without purifier
  const baselineIndoorEveningPm25 = Math.round(eveningOutdoor * 0.36);

  // Steady-state dilution factor: k_infil / (k_infil + k_purifier + k_deposition)
  const kInfiltration = 0.35; // closed Indian urban window ACH
  const kDeposition = 0.2; // natural settling
  const steadyRatio =
    cadrM3Hr > 0
      ? (kInfiltration * 0.6) / (kInfiltration + achPurifier * 0.55 + kDeposition)
      : 0.36;

  const optimizedIndoorEveningPm25 = Math.max(
    8,
    Math.round(eveningOutdoor * Math.min(0.36, steadyRatio))
  );

  // Minutes to halve indoor PM2.5 concentration after closing windows: ln(2) / (ACH_purifier + kDeposition) * 60
  const minutesToHalveIndoorPm25 =
    achPurifier > 0
      ? Math.max(6, Math.round((Math.LN2 / (achPurifier + kDeposition)) * 60))
      : null;

  let recommendedPurifierHours = 0;
  let recommendedModeSchedule = 'No purifier selected — focus on timing window seals & damp mopping.';

  if (config.purifierTier === 'basic') {
    recommendedPurifierHours = severeAllDay ? 14 : 9;
    recommendedModeSchedule = `High for 45 min after ${formatHourLabel(safestVentWindow.endHour)} sealing, then Medium/Sleep overnight (${recommendedPurifierHours}h total).`;
  } else if (config.purifierTier === 'hepa') {
    recommendedPurifierHours = severeAllDay ? 12 : 8;
    recommendedModeSchedule = `Turbo for 25 min at 6:00 PM peak onset, then Whisper/Sleep mode overnight (${recommendedPurifierHours}h total).`;
  }

  const actionChecklist = severeAllDay
    ? [
        `All-day severe smog (> 250 µg/m³): keep balcony & exterior windows sealed all day; avoid cross-ventilation.`,
        `Use damp microfibre wiping instead of dry sweeping so settled PM2.5 does not resuspend.`,
        config.purifierTier === 'none'
          ? `Run kitchen exhaust only while cooking and seal door gaps with draft stoppers.`
          : `Run purifier continuously on High/Sleep (${achPurifier.toFixed(1)} ACH); indoor PM2.5 drops by half every ~${minutesToHalveIndoorPm25} min after sealing.`,
      ]
    : [
        `Open opposite windows for 30 min during ${safestVentWindow.label} (outdoor ~${safestVentWindow.avgPm25} µg/m³) to flush stale indoor CO₂.`,
        `Close & latch windows by ${formatHourLabel(Math.min(17.5, safestVentWindow.endHour + 2))} before evening inversion builds.`,
        config.purifierTier === 'none'
          ? `Without a purifier, keeping windows shut during evening peak cuts indoor PM2.5 by ~64% vs open windows.`
          : `Your ${config.purifierTier.toUpperCase()} unit delivers ${achPurifier.toFixed(1)} ACH in this ${Math.round(roomVolumeM3)} m³ room—halving PM2.5 in ~${minutesToHalveIndoorPm25} min.`,
      ];

  return {
    roomVolumeM3: Math.round(roomVolumeM3),
    cadrM3Hr,
    achPurifier: Number(achPurifier.toFixed(1)),
    safestVentWindow,
    baselineIndoorEveningPm25,
    optimizedIndoorEveningPm25,
    recommendedPurifierHours,
    recommendedModeSchedule,
    minutesToHalveIndoorPm25,
    actionChecklist,
  };
}

