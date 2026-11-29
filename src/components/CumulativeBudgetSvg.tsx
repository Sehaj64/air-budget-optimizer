import React from 'react';

interface CumulativeBudgetSvgProps {
  baseCumulative: number[];
  optCumulative: number[];
  dailyBudgetTargetUg: number;
}

/** SVG chart comparing 24-hour cumulative inhaled PM2.5 (µg) trajectory with vs without swaps. */
export const CumulativeBudgetSvg: React.FC<CumulativeBudgetSvgProps> = ({
  baseCumulative,
  optCumulative,
  dailyBudgetTargetUg,
}) => {
  const W = 740;
  const H = 266;
  const padL = 52;
  const padR = 18;
  const padT = 24;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const xForHour = (hr: number) => padL + (hr / 23) * plotW;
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

  const cumStep = maxCumUg > 1400 ? 400 : maxCumUg > 700 ? 250 : 150;
  const cumGridTicks = [0, cumStep, cumStep * 2, cumStep * 3, cumStep * 4].filter((v) => v <= maxCumUg);

  return (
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
                fill="#475569"
              >
                {val}
              </text>
            </g>
          );
        })}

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

        <path d={optCumArea} fill="url(#optCumGrad)" />
        <path d={baseCumPath} fill="none" stroke="#d97706" strokeWidth="2.4" strokeDasharray="6 4" />
        <path d={optCumPath} fill="none" stroke="#0d9488" strokeWidth="2.8" />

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
  );
};
