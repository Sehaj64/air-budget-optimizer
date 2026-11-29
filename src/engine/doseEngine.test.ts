import { describe, expect, it } from 'vitest';
import {
  computeBlockDose,
  evaluateDailyAirBudget,
  findCleanestWindow,
  isAllDaySevereSmog,
} from './doseEngine';
import { evaluateHomeAdvisor } from './homeAdvisor';
import { CITY_PRESETS, PERSONA_TEMPLATES } from '../data/airData';

describe('doseEngine deterministic math (TypeScript parity)', () => {
  const delhi = CITY_PRESETS.find((c) => c.id === 'delhi')!;
  const commuter = PERSONA_TEMPLATES.commuter;

  it('keeps a night commute at its original hour when no shift fits', () => {
    const commute = commuter.blocks.find((b) => b.category === 'commute')!;
    const result = evaluateDailyAirBudget([{ ...commute, startHour: 1, flexible: true }], delhi.hourly, 650);
    expect(result.optimizedBlocks[0].startHour).toBe(1);
    expect(result.swapOptions[0].swapType).toBe('mask');
    expect(result.savingsUg).toBeGreaterThan(0);
  });

  it('preserves an outdoor activity longer than the daytime window', () => {
    const run = commuter.blocks.find((b) => b.id === 'run')!;
    const result = evaluateDailyAirBudget([{ ...run, durationHours: 15 }], delhi.hourly, 650);
    expect(result.optimizedBlocks).toEqual(result.baselineBlocks);
    expect(result.swapOptions).toEqual([]);
  });

  it('matches exact Delhi Winter Commuter reference scenario (1,270 µg -> 620 µg, -51%)', () => {
    const result = evaluateDailyAirBudget(
      commuter.blocks,
      delhi.hourly,
      commuter.dailyBudgetTargetUg
    );
    expect(result.baselineDoseUg).toBe(1270);
    expect(result.optimizedDoseUg).toBe(620);
    expect(result.savingsPercent).toBe(51);
    expect(result.baselineStatus).toBe('over');
    expect(result.optimizedStatus).toBe('within');
  });

  it('computes 441 µg for 45-min outdoor run at 6 PM (210 µg/m³)', () => {
    const runBlock = commuter.blocks.find((b) => b.id === 'run')!;
    const computed = computeBlockDose(runBlock, delhi.hourly);
    expect(computed.doseUg).toBe(441);
  });

  it('detects cleanest window at 1:00 PM (95 µg/m³)', () => {
    const win = findCleanestWindow(delhi.hourly, 1, 6, 20);
    expect(win.startHour).toBe(13);
    expect(win.avgPm25).toBe(95);
  });

  it('handles all-day severe smog (> 250 µg/m³) with indoor substitution', () => {
    const severe = CITY_PRESETS.find((c) => c.id === 'severe')!;
    expect(isAllDaySevereSmog(severe.hourly)).toBe(true);
    const result = evaluateDailyAirBudget(commuter.blocks, severe.hourly, 650);
    expect(result.isAllDaySevere).toBe(true);
    expect(result.swapOptions.some((s) => s.swapType === 'indoor_substitute')).toBe(true);
  });

  it('offers indoor window-closing swap and midday clinic reschedule for Senior Asthma', () => {
    const senior = PERSONA_TEMPLATES.senior;
    const result = evaluateDailyAirBudget(senior.blocks, delhi.hourly, senior.dailyBudgetTargetUg);
    expect(result.swapOptions.some((s) => s.activityId === 'day-home')).toBe(true);
    const clinicSwap = result.swapOptions.find((s) => s.activityId === 'clinic');
    expect(clinicSwap).toBeDefined();
    expect(clinicSwap?.swapType).toBe('reschedule');
    expect(result.optimizedDoseUg).toBeLessThan(result.baselineDoseUg);
  });
});

describe('homeAdvisor engine (TypeScript parity)', () => {
  it('computes room volume and halving time for bedroom HEPA', () => {
    const delhi = CITY_PRESETS.find((c) => c.id === 'delhi')!;
    const res = evaluateHomeAdvisor(
      {
        roomPreset: 'bedroom',
        areaSqFt: 120,
        ceilingFt: 9.5,
        purifierTier: 'hepa',
      },
      delhi.hourly
    );
    expect(res.roomVolumeM3).toBe(32);
    expect(res.minutesToHalveIndoorPm25).not.toBeNull();
    expect(res.optimizedIndoorEveningPm25).toBeLessThan(res.baselineIndoorEveningPm25);
  });
});
