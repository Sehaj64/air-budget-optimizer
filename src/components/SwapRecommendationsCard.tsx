import React from 'react';
import { ArrowRight } from 'lucide-react';
import type { SwapOption } from '../types/airBudget';

interface SwapRecommendationsCardProps {
  activeLocationName: string;
  swapOptions: SwapOption[];
  swapsApplied: boolean;
  disabledSwapIds: string[];
  effectiveSavingsUg: number;
  totalSavingsUg: number;
  onToggleSwap: (swapId: string) => void;
}

/** Interactive checklist of recommended schedule swaps with per-swap µg impact. */
export const SwapRecommendationsCard: React.FC<SwapRecommendationsCardProps> = ({
  activeLocationName,
  swapOptions,
  swapsApplied,
  disabledSwapIds,
  effectiveSavingsUg,
  totalSavingsUg,
  onToggleSwap,
}) => {
  return (
    <div className="panel-muted" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h3 style={{ fontSize: 16 }}>Recommended Schedule Swaps ({swapOptions.length})</h3>
        <span className="mono" style={{ fontSize: 12, color: 'var(--accent-dark)', fontWeight: 600 }}>
          {swapsApplied ? `Saving ${effectiveSavingsUg} µg` : `Save ${totalSavingsUg} µg/day`}
        </span>
      </div>

      {swapOptions.length === 0 ? (
        <p style={{ fontSize: 13, color: 'var(--mute)', margin: 0 }}>
          Your schedule is already well protected for {activeLocationName}. Try switching to Delhi NCR or Severe Smog Day to test swaps.
        </p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {swapOptions.map((swap) => {
            const isActive = swapsApplied && !disabledSwapIds.includes(swap.id);
            return (
              <button
                key={swap.id}
                type="button"
                role="switch"
                aria-checked={isActive}
                className={`swap-card ${isActive ? 'active' : ''}`}
                onClick={() => onToggleSwap(swap.id)}
                title="Click to toggle this individual swap"
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <input type="checkbox" checked={isActive} readOnly tabIndex={-1} aria-hidden="true" />
                    <strong style={{ fontSize: 13.5, color: 'var(--ink)' }}>{swap.activityTitle}</strong>
                  </span>
                  <span className="mono pill pill-teal" style={{ fontSize: 11.5 }}>
                    {swap.baselineDoseUg} <ArrowRight size={11} aria-hidden="true" /> {swap.optimizedDoseUg} µg
                  </span>
                </div>
                <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--ink2)' }}>
                  {swap.plainReason}
                </p>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};
