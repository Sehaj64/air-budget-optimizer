import type {
  ActivityCategory,
  AqiBand,
  CleanestWindow,
  ComputedBlockDose,
  DailyBudgetResult,
  HourlyForecastPoint,
  ProtectionMode,
  ScheduleBlock,
  SwapOption,
} from '../types/airBudget';

/**
 * Transparent heuristic ventilation rates (m³/hr) per activity level.
 * Values follow US EPA Exposure Factors Handbook & urban inhalation heuristics.
 */
export const VENTILATION_RATES_M3_HR: Record<ActivityCategory, number> = {
  sleep: 0.4,
  home_evening: 0.4,
  indoor_work: 0.45,
  commute: 1.3,
  errand: 1.15,
  outdoor_exercise: 2.8,
};

/**
 * Protection factors (fraction of outdoor PM2.5 reaching airways).
 * 1.0 = unmasked outdoors; 0.25 = well-fitted N95 outdoors.
 */
export const PROTECTION_FACTORS: Record<ProtectionMode, number> = {
  none: 1.0,
  n95: 0.25,
  indoors_open: 0.85,
  indoors_closed: 0.362,
  indoors_basic_purifier: 0.22,
  indoors_hepa: 0.1333,
};

export const PROTECTION_LABELS: Record<ProtectionMode, string> = {
  none: 'Unmasked Outdoors',
  n95: 'Well-Fitted N95 Mask',
  indoors_open: 'Indoors (Windows Open)',
  indoors_closed: 'Indoors (Windows Closed)',
  indoors_basic_purifier: 'Indoors + Basic Purifier',
  indoors_hepa: 'Indoors + HEPA Purifier',
};

export function getProtectionFactor(mode: ProtectionMode): number {
  return PROTECTION_FACTORS[mode] ?? 1.0;
}

/**
 * Converts PM2.5 (µg/m³) into Indian NAQI / US-aligned AQI band metadata.
 */
export function getAqiBand(aqi: number): AqiBand {
  if (aqi <= 50) return { label: 'Good', shortLabel: 'Good', tone: 'good' };
  if (aqi <= 100) return { label: 'Satisfactory', shortLabel: 'Moderate', tone: 'moderate' };
  if (aqi <= 200) return { label: 'Moderate', shortLabel: 'Moderate', tone: 'moderate' };
  if (aqi <= 300) return { label: 'Poor', shortLabel: 'Poor', tone: 'poor' };
  if (aqi <= 400) return { label: 'Very Poor', shortLabel: 'Very Poor', tone: 'verypoor' };
  return { label: 'Severe', shortLabel: 'Severe', tone: 'severe' };
}

/**
 * Computes Indian NAQI approximation from PM2.5 concentration (µg/m³)
 * when an external source provides only PM2.5.
 */
export function pm25ToIndianAqi(pm25: number): number {
  const c = Math.max(0, pm25);
  const breakpoints: Array<[number, number, number, number]> = [
    [0, 30, 0, 50],
    [30, 60, 51, 100],
    [60, 90, 101, 200],
    [90, 120, 201, 300],
    [120, 250, 301, 400],
    [250, 500, 401, 500],
  ];
  for (const [clo, chi, ilo, ihi] of breakpoints) {
    if (c <= chi) {
      return Math.round(((ihi - ilo) / (chi - clo)) * (c - clo) + ilo);
    }
  }
  return 500;
}

export function formatHourLabel(hourFloat: number): string {
  const normalized = ((hourFloat % 24) + 24) % 24;
  const h = Math.floor(normalized);
  const m = Math.round((normalized - h) * 60);
  const period = h >= 12 ? 'PM' : 'AM';
  const h12 = h % 12 === 0 ? 12 : h % 12;
  if (m === 0) return `${h12}:00 ${period}`;
  return `${h12}:${m.toString().padStart(2, '0')} ${period}`;
}

/**
 * Samples the 24-hour forecast across an arbitrary startHour (e.g. 13.5) and durationHours (e.g. 0.75 or 12).
 * Integrates in 15-minute steps so half-hour schedules & wrap-around overnight blocks are exact.
 */
export function sampleWindowAir(
  hourly: HourlyForecastPoint[],
  startHour: number,
  durationHours: number
): { avgPm25: number; avgAqi: number } {
  if (!hourly.length || durationHours <= 0) {
    return { avgPm25: 0, avgAqi: 0 };
  }
  const byHour = new Map<number, HourlyForecastPoint>();
  for (const pt of hourly) {
    byHour.set(((pt.hour % 24) + 24) % 24, pt);
  }

  const steps = Math.max(1, Math.round(durationHours * 4)); // 15-min slices
  const stepSize = durationHours / steps;
  let sumPm25 = 0;
  let sumAqi = 0;

  for (let i = 0; i < steps; i++) {
    const t = startHour + (i + 0.5) * stepSize;
    const h = Math.floor(((t % 24) + 24) % 24);
    const pt = byHour.get(h) ?? hourly[0];
    sumPm25 += pt.pm25;
    sumAqi += pt.aqi;
  }

  return {
    avgPm25: sumPm25 / steps,
    avgAqi: sumAqi / steps,
  };
}

/**
 * Core deterministic inhaled PM2.5 mass formula:
 * Activity Dose (µg) = PM2.5 (µg/m³) × Ventilation Rate (m³/hr) × Duration (hr) × Protection Factor
 */
export function computeBlockDose(
  block: ScheduleBlock,
  hourly: HourlyForecastPoint[]
): ComputedBlockDose {
  const { avgPm25, avgAqi } = sampleWindowAir(hourly, block.startHour, block.durationHours);
  const pf = getProtectionFactor(block.protectionMode);
  const rawDose = avgPm25 * block.ventilationRateM3Hr * block.durationHours * pf;
  const doseUg = Math.round(rawDose);

  return {
    ...block,
    avgPm25: Math.round(avgPm25),
    avgAqi: Math.round(avgAqi),
    protectionFactor: pf,
    doseUg,
    aqiCategory: getAqiBand(avgAqi),
  };
}

/**
 * Finds the cleanest contiguous window of length `durationHours` between `minHour` and `maxHour`.
 */
export function findCleanestWindow(
  hourly: HourlyForecastPoint[],
  durationHours = 1,
  minHour = 6,
  maxHour = 21
): CleanestWindow {
  let bestStart = minHour;
  if (durationHours <= 0 || minHour + durationHours > maxHour + 0.001) {
    throw new RangeError('Activity does not fit the search window');
  }
  let { avgPm25: bestPm25, avgAqi: bestAqi } = sampleWindowAir(hourly, minHour, durationHours);

  for (let h = minHour + 0.5; h <= maxHour - durationHours + 0.001; h += 0.5) {
    const { avgPm25, avgAqi } = sampleWindowAir(hourly, h, durationHours);
    if (avgPm25 < bestPm25) {
      bestPm25 = avgPm25;
      bestAqi = avgAqi;
      bestStart = h;
    }
  }

  const endHour = bestStart + durationHours;
  return {
    startHour: bestStart,
    endHour,
    avgPm25: Math.round(bestPm25),
    avgAqi: Math.round(bestAqi),
    label: `${formatHourLabel(bestStart)} – ${formatHourLabel(endHour)}`,
  };
}

/**
 * Evaluates all-day severe smog condition: every hour has PM2.5 > 250 µg/m³.
 */
export function isAllDaySevereSmog(hourly: HourlyForecastPoint[]): boolean {
  if (!hourly.length) return false;
  return hourly.every((h) => h.pm25 > 250);
}

export function findPeakHour(hourly: HourlyForecastPoint[]): {
  hour: number;
  pm25: number;
  aqi: number;
  label: string;
} {
  let peak = hourly[0];
  for (const pt of hourly) {
    if (pt.pm25 > peak.pm25) peak = pt;
  }
  return {
    hour: peak.hour,
    pm25: Math.round(peak.pm25),
    aqi: Math.round(peak.aqi),
    label: formatHourLabel(peak.hour),
  };
}

/**
 * Generates deterministic, medically conservative schedule swap recommendations
 * and computes both baseline and optimized daily inhaled PM2.5 budgets.
 */
export function evaluateDailyAirBudget(
  blocks: ScheduleBlock[],
  hourly: HourlyForecastPoint[],
  dailyBudgetTargetUg: number
): DailyBudgetResult {
  const baselineBlocks = blocks.map((b) => computeBlockDose(b, hourly));
  const allDaySevere = isAllDaySevereSmog(hourly);
  const cleanestWindow = findCleanestWindow(hourly, 1.0, 6, 20);
  const peakHour = findPeakHour(hourly);

  const optimizedBlocks: ComputedBlockDose[] = [];
  const swapOptions: SwapOption[] = [];

  for (let i = 0; i < blocks.length; i++) {
    const base = baselineBlocks[i];
    const orig = blocks[i];

    // 1. Outdoor high-ventilation exercise or errands
    if (
      (orig.category === 'outdoor_exercise' || orig.category === 'errand') &&
      orig.flexible
    ) {
      if (allDaySevere && orig.canSubstituteIndoor) {
        // Explicit edge case: PM2.5 > 250 every hour -> indoor substitution + lower indoor ventilation/purifier
        const subBlock: ScheduleBlock = {
          ...orig,
          title: orig.indoorSubstituteTitle || `${orig.title} (Indoor Substitution)`,
          startHour: orig.startHour,
          ventilationRateM3Hr: orig.ventilationRateM3Hr * 0.72,
          protectionMode: 'indoors_hepa',
        };
        const optComputed = computeBlockDose(subBlock, hourly);
        const savings = Math.max(0, base.doseUg - optComputed.doseUg);
        optimizedBlocks.push(savings > 0 ? optComputed : base);
        if (savings > 0) {
          swapOptions.push({
            id: `swap-${orig.id}`,
            activityId: orig.id,
            activityTitle: orig.title,
            swapType: 'indoor_substitute',
            suggestedStartHour: subBlock.startHour,
            suggestedProtectionMode: subBlock.protectionMode,
            suggestedTitle: subBlock.title,
            baselineDoseUg: base.doseUg,
            optimizedDoseUg: optComputed.doseUg,
            estimatedSavingsUg: savings,
            plainReason: `All-day severe smog (every hour > 250 µg/m³): no outdoor window is safe. Move workout indoors with HEPA air filtration to save ${savings} µg.`,
          });
        }
        continue;
      }

      // Normal/high smog day: find cleanest daytime window (6 AM - 8 PM)
      if (orig.durationHours > 14) {
        optimizedBlocks.push(base);
        continue;
      }
      const bestWin = findCleanestWindow(hourly, orig.durationHours, 6, 20);
      const needsMaskInSevere = bestWin.avgPm25 > 160 && orig.protectionMode === 'none';
      const nextMode: ProtectionMode = needsMaskInSevere ? 'n95' : orig.protectionMode;

      const shiftedBlock: ScheduleBlock = {
        ...orig,
        startHour: bestWin.startHour,
        protectionMode: nextMode,
      };
      const optComputed = computeBlockDose(shiftedBlock, hourly);
      const savings = Math.max(0, base.doseUg - optComputed.doseUg);

      if (savings >= 10) {
        optimizedBlocks.push(optComputed);
        swapOptions.push({
          id: `swap-${orig.id}`,
          activityId: orig.id,
          activityTitle: orig.title,
          swapType: 'reschedule',
          suggestedStartHour: bestWin.startHour,
          suggestedProtectionMode: nextMode,
          baselineDoseUg: base.doseUg,
          optimizedDoseUg: optComputed.doseUg,
          estimatedSavingsUg: savings,
          plainReason: `Shift from ${formatHourLabel(orig.startHour)} (${base.avgPm25} µg/m³) to the ${formatHourLabel(bestWin.startHour)} clean window (${optComputed.avgPm25} µg/m³)${needsMaskInSevere ? ' with an N95 mask' : ''} to cut ${savings} µg.`,
        });
        continue;
      }
    }

    // 2. Commute optimization (N95 + optional slight off-peak shift if flexible when PM2.5 >= 65)
    if (orig.category === 'commute' && orig.protectionMode === 'none' && base.avgPm25 >= 65) {
      let bestStart = orig.startHour;
      if (orig.flexible) {
        // Check +-1 hour around commute to avoid peak rush spike while staying realistic
        const searchMin = Math.max(6, orig.startHour - 1);
        const searchMax = Math.min(22, orig.startHour + 1 + orig.durationHours);
        if (searchMin + orig.durationHours <= searchMax) {
          bestStart = findCleanestWindow(hourly, orig.durationHours, searchMin, searchMax).startHour;
        }
      }

      const maskedCommute: ScheduleBlock = {
        ...orig,
        startHour: bestStart,
        protectionMode: 'n95',
      };
      const optComputed = computeBlockDose(maskedCommute, hourly);
      const savings = Math.max(0, base.doseUg - optComputed.doseUg);

      if (savings > 0) {
        optimizedBlocks.push(optComputed);
        const shiftedNote =
          bestStart !== orig.startHour
            ? ` and nudge departure to ${formatHourLabel(bestStart)}`
            : '';
        swapOptions.push({
          id: `swap-${orig.id}`,
          activityId: orig.id,
          activityTitle: orig.title,
          swapType: 'mask',
          suggestedStartHour: bestStart,
          suggestedProtectionMode: 'n95',
          baselineDoseUg: base.doseUg,
          optimizedDoseUg: optComputed.doseUg,
          estimatedSavingsUg: savings,
          plainReason: `Wear a well-fitted N95 mask${shiftedNote} during commute to drop intake from ${base.doseUg} µg to ${optComputed.doseUg} µg.`,
        });
        continue;
      }
    }

    // 3. Home evening, sleep, or flexible open-window indoor work (seal before peak, air out during midday window, run HEPA)
    if (
      ((orig.category === 'home_evening' || orig.category === 'sleep') &&
        (orig.protectionMode === 'indoors_closed' ||
          orig.protectionMode === 'indoors_open' ||
          orig.protectionMode === 'indoors_basic_purifier')) ||
      (orig.category === 'indoor_work' && orig.flexible && orig.protectionMode === 'indoors_open')
    ) {
      const upgraded: ScheduleBlock = {
        ...orig,
        protectionMode: 'indoors_hepa',
      };
      const optComputed = computeBlockDose(upgraded, hourly);
      const savings = Math.max(0, base.doseUg - optComputed.doseUg);
      if (savings >= 15) {
        optimizedBlocks.push(optComputed);
        const actionDesc =
          orig.protectionMode === 'indoors_open'
            ? `Close windows before ${peakHour.label} peak, cross-ventilate for 30 min at ${formatHourLabel(cleanestWindow.startHour)}, and filter indoor air`
            : `Ventilate home for 30 min during the ${formatHourLabel(cleanestWindow.startHour)} window, seal windows before ${peakHour.label} peak, and run HEPA purifier overnight`;
        swapOptions.push({
          id: `swap-${orig.id}`,
          activityId: orig.id,
          activityTitle: orig.title,
          swapType: 'ventilation_purifier',
          suggestedStartHour: orig.startHour,
          suggestedProtectionMode: 'indoors_hepa',
          baselineDoseUg: base.doseUg,
          optimizedDoseUg: optComputed.doseUg,
          estimatedSavingsUg: savings,
          plainReason: `${actionDesc} to save ${savings} µg.`,
        });
        continue;
      }
    }

    // No change for fixed blocks (e.g. fixed 8h office indoors)
    optimizedBlocks.push(base);
  }

  const baselineDoseUg = baselineBlocks.reduce((acc, b) => acc + b.doseUg, 0);
  const optimizedDoseUg = optimizedBlocks.reduce((acc, b) => acc + b.doseUg, 0);
  const savingsUg = Math.max(0, baselineDoseUg - optimizedDoseUg);
  const savingsPercent =
    baselineDoseUg > 0 ? Math.round((savingsUg / baselineDoseUg) * 100) : 0;

  const getStatus = (dose: number): 'within' | 'near' | 'over' => {
    if (dose <= dailyBudgetTargetUg) return 'within';
    if (dose <= dailyBudgetTargetUg * 1.1) return 'near';
    return 'over';
  };

  return {
    baselineBlocks,
    optimizedBlocks,
    baselineDoseUg,
    optimizedDoseUg,
    savingsUg,
    savingsPercent,
    dailyBudgetTargetUg,
    baselineStatus: getStatus(baselineDoseUg),
    optimizedStatus: getStatus(optimizedDoseUg),
    cleanestWindow,
    isAllDaySevere: allDaySevere,
    peakHour,
    swapOptions,
  };
}
