import React from 'react';
import { Activity, AlertTriangle, CheckCircle2, Flame } from 'lucide-react';
import type { ComputedBlockDose, DailyBudgetResult, HourlyForecastPoint } from '../types/airBudget';

interface HeroBudgetCardProps {
  liveStatusLabel: string;
  nowPoint: HourlyForecastPoint;
  displayedDose: number;
  displayedStatus: 'within' | 'near' | 'over';
  swapsApplied: boolean;
  effectiveSavingsUg: number;
  effectiveSavingsPct: number;
  baseCigEq: string;
  displayedCigEq: string;
  topDriverBlock: ComputedBlockDose | null;
  budgetResult: DailyBudgetResult;
  doseBarPct: number;
  targetMarkerPct: number;
  onToggleAllSwaps: () => void;
}

/** Displays daily inhaled PM2.5 budget KPI, cigarette equivalence, meter, and smart swap toggle. */
export const HeroBudgetCard: React.FC<HeroBudgetCardProps> = ({
  liveStatusLabel,
  nowPoint,
  displayedDose,
  displayedStatus,
  swapsApplied,
  effectiveSavingsUg,
  effectiveSavingsPct,
  baseCigEq,
  displayedCigEq,
  topDriverBlock,
  budgetResult,
  doseBarPct,
  targetMarkerPct,
  onToggleAllSwaps,
}) => {
  return (
    <div className={`panel budget-card ${swapsApplied ? 'optimized' : ''}`}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16, flexWrap: 'wrap' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
            <span className="field-label" style={{ margin: 0 }}>
              Estimated Daily Inhaled PM2.5 Budget
            </span>
            <span className="pill">{liveStatusLabel}</span>
            <span className="pill pill-amber mono" style={{ fontSize: 11.5 }}>
              Now ({nowPoint.label}): AQI {nowPoint.aqi} · {nowPoint.pm25} µg/m³
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'baseline', gap: 14, flexWrap: 'wrap' }}>
            <div
              className="kpi-num mono"
              style={{
                color: displayedStatus === 'over' ? 'var(--amber-dark)' : 'var(--accent-dark)',
              }}
            >
              {displayedDose.toLocaleString()} µg
            </div>
            {swapsApplied && effectiveSavingsUg > 0 && (
              <span className="pill pill-teal mono" style={{ fontSize: 13 }}>
                −{effectiveSavingsPct}% (−{effectiveSavingsUg} µg saved)
              </span>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
            <span
              className="pill mono"
              style={{ fontSize: 11.5 }}
              title="Berkeley Earth PM2.5 rule of thumb: ~22 µg/m³ over 24h (20 m³ air ≈ 440 µg) ≈ 1 cigarette"
            >
              <Flame size={12} aria-hidden="true" color={displayedStatus === 'over' ? '#d97706' : '#0d9488'} />
              {swapsApplied && effectiveSavingsUg > 0
                ? `~${baseCigEq} → ~${displayedCigEq} cig-eq./day`
                : `~${displayedCigEq} cigarettes/day eq.`}
            </span>
            {topDriverBlock && (
              <span className="pill" style={{ fontSize: 11.5 }}>
                Top driver: <strong style={{ marginLeft: 3 }}>{topDriverBlock.title}</strong> ({topDriverBlock.doseUg} µg)
              </span>
            )}
          </div>
        </div>

        <div>
          {displayedStatus === 'over' ? (
            <span className="pill pill-red" style={{ fontSize: 13, padding: '6px 12px' }}>
              <AlertTriangle size={14} aria-hidden="true" /> Over Daily Limit ({budgetResult.dailyBudgetTargetUg} µg)
            </span>
          ) : (
            <span className="pill pill-teal" style={{ fontSize: 13, padding: '6px 12px' }}>
              <CheckCircle2 size={14} aria-hidden="true" /> Within Daily Budget ({budgetResult.dailyBudgetTargetUg} µg)
            </span>
          )}
        </div>
      </div>

      <div>
        <div
          className="progress-track"
          role="progressbar"
          aria-label="Daily PM2.5 dose versus daily budget limit"
          aria-valuenow={displayedDose}
          aria-valuemin={0}
          aria-valuemax={Math.max(budgetResult.baselineDoseUg, budgetResult.dailyBudgetTargetUg)}
        >
          <div
            className="progress-target-mark"
            style={{ left: `${targetMarkerPct}%` }}
            title={`Target limit: ${budgetResult.dailyBudgetTargetUg} µg`}
          />
          <div
            className="progress-fill"
            style={{
              width: `${doseBarPct}%`,
              background: displayedStatus === 'over' ? 'var(--amber)' : 'var(--accent)',
            }}
          />
        </div>
        <div
          className="mono"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            fontSize: 11.5,
            color: 'var(--mute)',
            marginTop: 6,
          }}
        >
          <span>0 µg</span>
          <span>Target: {budgetResult.dailyBudgetTargetUg} µg</span>
          <span>Baseline: {budgetResult.baselineDoseUg.toLocaleString()} µg</span>
        </div>
      </div>

      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
          flexWrap: 'wrap',
          paddingTop: 10,
          borderTop: '1px solid var(--hair-light)',
        }}
      >
        <div style={{ fontSize: 13, color: 'var(--ink2)' }}>
          {budgetResult.isAllDaySevere ? (
            <strong style={{ color: 'var(--red-dark)' }}>
              All-day severe episode (&gt; 250 µg/m³ every hour) — indoor substitution active.
            </strong>
          ) : (
            <>
              Cleanest window today:{' '}
              <strong className="mono">{budgetResult.cleanestWindow.label}</strong> (
              <span className="mono">{budgetResult.cleanestWindow.avgPm25} µg/m³</span>)
            </>
          )}
        </div>

        <button
          type="button"
          className={`btn ${swapsApplied ? 'btn-amber' : 'btn-primary'}`}
          onClick={onToggleAllSwaps}
          disabled={budgetResult.swapOptions.length === 0}
        >
          <Activity size={16} aria-hidden="true" />
          {swapsApplied
            ? 'Show Unoptimized Baseline'
            : `Apply Smart Swaps (−${budgetResult.savingsPercent}%)`}
        </button>
      </div>
    </div>
  );
};
