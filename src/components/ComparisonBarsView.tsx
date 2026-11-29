import React from 'react';
import type { ComputedBlockDose } from '../types/airBudget';

interface ComparisonBarsViewProps {
  baselineBlocks: ComputedBlockDose[];
  optimizedBlocks: ComputedBlockDose[];
}

/** Side-by-side horizontal dose bar comparison across activity blocks. */
export const ComparisonBarsView: React.FC<ComparisonBarsViewProps> = ({
  baselineBlocks,
  optimizedBlocks,
}) => {
  const maxBlockDose = Math.max(
    100,
    ...baselineBlocks.map((b) => b.doseUg),
    ...optimizedBlocks.map((b) => b.doseUg)
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, paddingTop: 4 }}>
      {baselineBlocks.map((base, idx) => {
        const opt = optimizedBlocks[idx] ?? base;
        const basePct = Math.max(4, (base.doseUg / maxBlockDose) * 100);
        const optPct = Math.max(4, (opt.doseUg / maxBlockDose) * 100);
        const saved = base.doseUg - opt.doseUg;
        return (
          <div key={base.id} style={{ borderBottom: '1px solid var(--hair-light)', paddingBottom: 12 }}>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'baseline',
                marginBottom: 6,
                gap: 8,
              }}
            >
              <span style={{ fontWeight: 600, fontSize: 14 }}>{base.title}</span>
              <span className="mono" style={{ fontSize: 12.5, color: saved > 0 ? 'var(--accent-dark)' : 'var(--mute)' }}>
                {saved > 0 ? `−${saved} µg saved` : 'Fixed block'}
              </span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span style={{ width: 66, fontSize: 11.5, color: 'var(--mute)' }}>Baseline</span>
                <div style={{ flex: 1, background: 'var(--band)', height: 14, borderRadius: 4, overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${basePct}%`,
                      height: '100%',
                      background: saved > 0 ? 'var(--amber)' : '#94a3b8',
                    }}
                  />
                </div>
                <span className="mono" style={{ width: 64, textAlign: 'right', fontSize: 12.5 }}>
                  {base.doseUg} µg
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span style={{ width: 66, fontSize: 11.5, color: 'var(--accent-dark)', fontWeight: 600 }}>
                  Optimized
                </span>
                <div style={{ flex: 1, background: 'var(--band)', height: 14, borderRadius: 4, overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${optPct}%`,
                      height: '100%',
                      background: 'var(--accent)',
                      transition: 'width 0.35s ease',
                    }}
                  />
                </div>
                <span className="mono" style={{ width: 64, textAlign: 'right', fontSize: 12.5, fontWeight: 600, color: 'var(--accent-dark)' }}>
                  {opt.doseUg} µg
                </span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};
