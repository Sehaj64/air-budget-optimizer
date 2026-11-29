import React, { useMemo, useState } from 'react';
import type {
  CleanestWindow,
  ComputedBlockDose,
  HourlyForecastPoint,
} from '../types/airBudget';
import { formatHourLabel } from '../engine/doseEngine';

interface HourlyCurveChartProps {
  hourly: HourlyForecastPoint[];
  baselineBlocks: ComputedBlockDose[];
  optimizedBlocks: ComputedBlockDose[];
  swapsApplied: boolean;
  cleanestWindow: CleanestWindow;
  isAllDaySevere: boolean;
  dailyBudgetTargetUg?: number;
  currentHour?: number;
}

function computeHourlyCumulativeSeries(
  hourly: HourlyForecastPoint[],
  blocks: ComputedBlockDose[]
): number[] {
  const byHour = new Map<number, HourlyForecastPoint>();
  for (const pt of hourly) {
    byHour.set(((pt.hour % 24) + 24) % 24, pt);
  }

  const hourlyDose = new Array<number>(24).fill(0);
  for (const b of blocks) {
    const steps = Math.max(1, Math.round(b.durationHours * 4));
    const stepSize = b.durationHours / steps;
    for (let i = 0; i < steps; i++) {
      const t = b.startHour + (i + 0.5) * stepSize;
      const h = Math.floor(((t % 24) + 24) % 24);
      const pm25 = byHour.get(h)?.pm25 ?? hourly[0]?.pm25 ?? 0;
      hourlyDose[h] += pm25 * b.ventilationRateM3Hr * stepSize * b.protectionFactor;
    }
  }

  const cumulative: number[] = [];
  let running = 0;
  for (let h = 0; h < 24; h++) {
    running += hourlyDose[h];
    cumulative.push(Math.round(running));
  }
  return cumulative;
}

export const HourlyCurveChart: React.FC<HourlyCurveChartProps> = ({
  hourly,
  baselineBlocks,
  optimizedBlocks,
  swapsApplied,
  cleanestWindow,
  isAllDaySevere,
  dailyBudgetTargetUg = 650,
  currentHour = new Date().getHours(),
}) => {
  const [hoveredHour, setHoveredHour] = useState<number | null>(null);
  const [viewMode, setViewMode] = useState<'curve' | 'cumulative' | 'comparison'>('curve');

  const activeBlocks = swapsApplied ? optimizedBlocks : baselineBlocks;
  const maxPm = Math.max(260, ...hourly.map((h) => h.pm25)) * 1.08;

  const baseCumulative = useMemo(
    () => computeHourlyCumulativeSeries(hourly, baselineBlocks),
    [hourly, baselineBlocks]
  );
  const optCumulative = useMemo(
    () => computeHourlyCumulativeSeries(hourly, optimizedBlocks),
    [hourly, optimizedBlocks]
  );

  // SVG dimensions for 24-hour curves
  const W = 740;
  const H = 266;
  const padL = 52;
  const padR = 18;
  const padT = 24;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const xForHour = (hr: number) => padL + (hr / 23) * plotW;
  const yForPm = (pm: number) => padT + plotH - (pm / maxPm) * plotH;

  const linePath = hourly
    .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${xForHour(pt.hour).toFixed(1)} ${yForPm(pt.pm25).toFixed(1)}`)
    .join(' ');

  const areaPath =
    linePath +
    ` L ${xForHour(23).toFixed(1)} ${(padT + plotH).toFixed(1)} L ${xForHour(0).toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

  const maxCumUg = Math.max(
    dailyBudgetTargetUg * 1.15,
    baseCumulative[23] || 100,
    optCumulative[23] || 100,
    100
  );
  const yForUg = (ug: number) => padT + plotH - (ug / maxCumUg) * plotH;

  const baseCumPath = baseCumulative
    .map((ug, hr) => `${hr === 0 ? 'M' : 'L'} ${xForHour(hr).toFixed(1)} ${yForUg(ug).toFixed(1)}`)
    .join(' ');
  const optCumPath = optCumulative
    .map((ug, hr) => `${hr === 0 ? 'M' : 'L'} ${xForHour(hr).toFixed(1)} ${yForUg(ug).toFixed(1)}`)
    .join(' ');
  const optCumArea =
    optCumPath +
    ` L ${xForHour(23).toFixed(1)} ${(padT + plotH).toFixed(1)} L ${xForHour(0).toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

  const hoveredPoint = hoveredHour !== null ? hourly.find((h) => h.hour === hoveredHour) : null;

  // Horizontal bar comparison chart data
  const maxBlockDose = Math.max(
    100,
    ...baselineBlocks.map((b) => b.doseUg),
    ...optimizedBlocks.map((b) => b.doseUg)
  );

  const cumStep = maxCumUg > 1400 ? 400 : maxCumUg > 700 ? 250 : 150;
  const cumGridTicks = [0, cumStep, cumStep * 2, cumStep * 3, cumStep * 4].filter(
    (v) => v <= maxCumUg
  );

  return (
    <div className="panel">
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
          flexWrap: 'wrap',
          marginBottom: 14,
        }}
      >
        <div>
          <h3 style={{ fontSize: 18, fontWeight: 600 }}>
            {viewMode === 'curve'
              ? '24-Hour PM2.5 Curve & Activity Exposure Windows'
              : viewMode === 'cumulative'
                ? 'Cumulative Daily Air Budget Curve (µg)'
                : 'Before vs. After Inhaled PM2.5 Dose by Activity'}
          </h3>
          <p style={{ margin: '2px 0 0', fontSize: 13, color: 'var(--mute)' }}>
            {viewMode === 'curve'
              ? isAllDaySevere
                ? 'All-day severe smog (> 250 µg/m³ every hour) — indoor substitution recommended.'
                : `Cleanest daytime window: ${cleanestWindow.label} (${cleanestWindow.avgPm25} µg/m³). Hover or tap any hour for NO₂, O₃, and AQI.`
              : viewMode === 'cumulative'
                ? `Watch your daily µg intake bend below the ${dailyBudgetTargetUg} µg target line across 24 hours.`
                : 'Comparison of baseline daily schedule against smart swap optimizations.'}
          </p>
        </div>

        <div className="segmented">
          <button
            type="button"
            className={`seg-btn ${viewMode === 'curve' ? 'active' : ''}`}
            onClick={() => setViewMode('curve')}
          >
            24h Curve
          </button>
          <button
            type="button"
            className={`seg-btn ${viewMode === 'cumulative' ? 'active' : ''}`}
            onClick={() => setViewMode('cumulative')}
          >
            Budget Curve
          </button>
          <button
            type="button"
            className={`seg-btn ${viewMode === 'comparison' ? 'active' : ''}`}
            onClick={() => setViewMode('comparison')}
          >
            Before vs. After
          </button>
        </div>
      </div>

      {viewMode === 'curve' ? (
        <div style={{ position: 'relative' }}>
          <svg
            viewBox={`0 0 ${W} ${H}`}
            width="100%"
            role="img"
            aria-label="24-hour PM2.5 concentration curve with cleanest window and activity blocks"
            style={{ display: 'block', overflow: 'visible' }}
          >
            <defs>
              <linearGradient id="pmAreaGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={isAllDaySevere ? '#dc2626' : '#d97706'} stopOpacity="0.22" />
                <stop offset="100%" stopColor={isAllDaySevere ? '#dc2626' : '#0d9488'} stopOpacity="0.03" />
              </linearGradient>
            </defs>

            {/* Horizontal grid lines */}
            {[0, 60, 100, 200, 250, 300].map((val) => {
              if (val > maxPm) return null;
              const y = yForPm(val);
              const isSevereLine = val === 250;
              const isModLine = val === 60;
              return (
                <g key={val}>
                  <line
                    x1={padL}
                    y1={y}
                    x2={W - padR}
                    y2={y}
                    stroke={isSevereLine ? '#fca5a5' : isModLine ? '#99f6e4' : '#e2e8f0'}
                    strokeDasharray={isSevereLine || isModLine ? '4 4' : undefined}
                    strokeWidth="1"
                  />
                  <text
                    x={padL - 8}
                    y={y + 4}
                    textAnchor="end"
                    fontSize="11"
                    fontFamily="IBM Plex Mono, monospace"
                    fill={isSevereLine ? '#b91c1c' : '#64748b'}
                  >
                    {val}
                  </text>
                </g>
              );
            })}

            {/* Severe threshold label */}
            {250 <= maxPm && (
              <text
                x={W - padR - 4}
                y={yForPm(250) - 5}
                textAnchor="end"
                fontSize="9.5"
                fontWeight="600"
                fontFamily="IBM Plex Mono, monospace"
                fill="#b91c1c"
              >
                Severe 250 µg/m³
              </text>
            )}

            {/* Cleanest window highlight */}
            {!isAllDaySevere && (
              <g>
                <rect
                  x={xForHour(cleanestWindow.startHour)}
                  y={padT}
                  width={Math.max(18, xForHour(cleanestWindow.endHour) - xForHour(cleanestWindow.startHour))}
                  height={plotH}
                  fill="#0d9488"
                  fillOpacity="0.12"
                />
                <text
                  x={(xForHour(cleanestWindow.startHour) + xForHour(cleanestWindow.endHour)) / 2}
                  y={padT + 14}
                  textAnchor="middle"
                  fontSize="10.5"
                  fontWeight="600"
                  fontFamily="IBM Plex Sans, sans-serif"
                  fill="#115e59"
                >
                  Clean Window
                </text>
              </g>
            )}

            {/* Current Hour ("Now") marker */}
            <g>
              <line
                x1={xForHour(currentHour)}
                y1={padT}
                x2={xForHour(currentHour)}
                y2={padT + plotH}
                stroke="#64748b"
                strokeWidth="1.2"
                strokeDasharray="2 3"
              />
              <rect
                x={xForHour(currentHour) - 16}
                y={padT - 16}
                width={32}
                height={15}
                rx={4}
                fill="#0f172a"
              />
              <text
                x={xForHour(currentHour)}
                y={padT - 5.5}
                textAnchor="middle"
                fontSize="9"
                fontWeight="600"
                fontFamily="IBM Plex Mono, monospace"
                fill="#ffffff"
              >
                NOW
              </text>
            </g>

            {/* Shaded active outdoor/commute blocks */}
            {activeBlocks
              .filter((b) => b.category === 'outdoor_exercise' || b.category === 'commute' || b.category === 'errand')
              .map((b) => {
                const start = Math.max(0, Math.min(23, b.startHour));
                const end = Math.min(23, start + b.durationHours);
                const x1 = xForHour(start);
                const w = Math.max(22, xForHour(end) - x1);
                const color = swapsApplied ? '#0d9488' : '#d97706';
                return (
                  <g key={b.id}>
                    <rect
                      x={x1}
                      y={padT + plotH - 22}
                      width={w}
                      height={18}
                      rx={4}
                      fill={color}
                      fillOpacity="0.9"
                    />
                    <text
                      x={x1 + w / 2}
                      y={padT + plotH - 9}
                      textAnchor="middle"
                      fontSize="9.5"
                      fontWeight="600"
                      fill="#ffffff"
                      fontFamily="IBM Plex Sans, sans-serif"
                    >
                      {b.category === 'outdoor_exercise' ? 'Run' : b.category === 'commute' ? 'Ride' : 'Walk'}
                    </text>
                  </g>
                );
              })}

            {/* Area & Line */}
            <path d={areaPath} fill="url(#pmAreaGrad)" />
            <path
              d={linePath}
              fill="none"
              stroke={isAllDaySevere ? '#dc2626' : '#0f172a'}
              strokeWidth="2.5"
              strokeLinejoin="round"
            />

            {/* Interactive hover points */}
            {hourly.map((pt) => {
              const cx = xForHour(pt.hour);
              const cy = yForPm(pt.pm25);
              const isHov = hoveredHour === pt.hour;
              return (
                <g key={pt.hour}>
                  {isHov && (
                    <line
                      x1={cx}
                      y1={padT}
                      x2={cx}
                      y2={padT + plotH}
                      stroke="#0d9488"
                      strokeWidth="1.5"
                      strokeDasharray="3 3"
                    />
                  )}
                  <circle
                    cx={cx}
                    cy={cy}
                    r={isHov ? 5.5 : 3}
                    fill={isHov ? '#0d9488' : '#0f172a'}
                    stroke="#ffffff"
                    strokeWidth="1.5"
                  />
                  {/* Larger invisible hit target */}
                  <rect
                    x={cx - plotW / 48}
                    y={padT}
                    width={plotW / 24}
                    height={plotH}
                    fill="transparent"
                    style={{ cursor: 'crosshair' }}
                    onMouseEnter={() => setHoveredHour(pt.hour)}
                    onClick={() => setHoveredHour((prev) => (prev === pt.hour ? null : pt.hour))}
                    onMouseLeave={() => setHoveredHour(null)}
                  />
                </g>
              );
            })}

            {/* X-axis labels */}
            {[0, 3, 6, 9, 12, 15, 18, 21, 23].map((hr) => (
              <text
                key={hr}
                x={xForHour(hr)}
                y={H - 10}
                textAnchor="middle"
                fontSize="11"
                fontFamily="IBM Plex Mono, monospace"
                fill="#475569"
              >
                {hr === 0 ? '12a' : hr === 12 ? '12p' : hr < 12 ? `${hr}a` : `${hr - 12}p`}
              </text>
            ))}
          </svg>

          {/* Hover readout strip */}
          <div
            style={{
              marginTop: 8,
              padding: '8px 12px',
              borderRadius: 8,
              background: 'var(--surface)',
              border: '1px solid var(--hair-light)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: 12,
              fontSize: 12.5,
            }}
          >
            {hoveredPoint ? (
              <>
                <span className="mono" style={{ fontWeight: 600 }}>
                  {formatHourLabel(hoveredPoint.hour)}
                </span>
                <span className="mono">
                  PM2.5: <strong>{hoveredPoint.pm25} µg/m³</strong>
                </span>
                <span className="mono">
                  AQI: <strong>{hoveredPoint.aqi}</strong>
                </span>
                <span className="mono">PM10: {hoveredPoint.pm10} µg/m³</span>
                <span className="mono">NO₂: {hoveredPoint.no2} · O₃: {hoveredPoint.o3}</span>
              </>
            ) : (
              <span style={{ color: 'var(--mute)' }}>
                Hover or tap any hour to inspect PM2.5, PM10, NO₂, O₃, and AQI.
                Orange/Teal pills mark active commute &amp; outdoor exercise blocks.
              </span>
            )}
          </div>
        </div>
      ) : viewMode === 'cumulative' ? (
        <div>
          <svg
            viewBox={`0 0 ${W} ${H}`}
            width="100%"
            role="img"
            aria-label="Cumulative 24-hour inhaled PM2.5 budget comparison"
            style={{ display: 'block', overflow: 'visible' }}
          >
            <defs>
              <linearGradient id="optCumGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#0d9488" stopOpacity="0.22" />
                <stop offset="100%" stopColor="#0d9488" stopOpacity="0.02" />
              </linearGradient>
            </defs>

            {cumGridTicks.map((val) => {
              const y = yForUg(val);
              return (
                <g key={val}>
                  <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#e2e8f0" strokeWidth="1" />
                  <text
                    x={padL - 8}
                    y={y + 4}
                    textAnchor="end"
                    fontSize="11"
                    fontFamily="IBM Plex Mono, monospace"
                    fill="#64748b"
                  >
                    {val}
                  </text>
                </g>
              );
            })}

            {/* Daily budget target line */}
            <g>
              <line
                x1={padL}
                y1={yForUg(dailyBudgetTargetUg)}
                x2={W - padR}
                y2={yForUg(dailyBudgetTargetUg)}
                stroke="#0f172a"
                strokeWidth="1.5"
                strokeDasharray="5 4"
              />
              <text
                x={padL + 6}
                y={yForUg(dailyBudgetTargetUg) - 6}
                fontSize="10.5"
                fontWeight="600"
                fontFamily="IBM Plex Mono, monospace"
                fill="#0f172a"
              >
                Daily Budget Cap: {dailyBudgetTargetUg} µg
              </text>
            </g>

            {/* Optimized area + line */}
            <path d={optCumArea} fill="url(#optCumGrad)" />
            <path
              d={baseCumPath}
              fill="none"
              stroke="#d97706"
              strokeWidth="2.4"
              strokeDasharray="6 4"
            />
            <path
              d={optCumPath}
              fill="none"
              stroke="#0d9488"
              strokeWidth="2.8"
            />

            {/* End labels */}
            <circle cx={xForHour(23)} cy={yForUg(baseCumulative[23] ?? 0)} r={4.5} fill="#d97706" />
            <text
              x={xForHour(23) - 8}
              y={yForUg(baseCumulative[23] ?? 0) - 8}
              textAnchor="end"
              fontSize="11"
              fontWeight="700"
              fontFamily="IBM Plex Mono, monospace"
              fill="#92400e"
            >
              Baseline: {baseCumulative[23] ?? 0} µg
            </text>

            <circle cx={xForHour(23)} cy={yForUg(optCumulative[23] ?? 0)} r={4.5} fill="#0d9488" />
            <text
              x={xForHour(23) - 8}
              y={yForUg(optCumulative[23] ?? 0) + 15}
              textAnchor="end"
              fontSize="11"
              fontWeight="700"
              fontFamily="IBM Plex Mono, monospace"
              fill="#115e59"
            >
              With Swaps: {optCumulative[23] ?? 0} µg
            </text>

            {[0, 3, 6, 9, 12, 15, 18, 21, 23].map((hr) => (
              <text
                key={hr}
                x={xForHour(hr)}
                y={H - 10}
                textAnchor="middle"
                fontSize="11"
                fontFamily="IBM Plex Mono, monospace"
                fill="#475569"
              >
                {hr === 0 ? '12a' : hr === 12 ? '12p' : hr < 12 ? `${hr}a` : `${hr - 12}p`}
              </text>
            ))}
          </svg>
          <div
            style={{
              marginTop: 8,
              padding: '8px 12px',
              borderRadius: 8,
              background: 'var(--surface)',
              border: '1px solid var(--hair-light)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: 10,
              fontSize: 12.5,
            }}
          >
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <span style={{ width: 14, height: 3, background: '#d97706', display: 'inline-block' }} />
              Unoptimized Baseline Trajectory
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: 'var(--accent-dark)', fontWeight: 600 }}>
              <span style={{ width: 14, height: 3, background: '#0d9488', display: 'inline-block' }} />
              Smart Swaps Trajectory
            </span>
          </div>
        </div>
      ) : (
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
      )}
    </div>
  );
};
