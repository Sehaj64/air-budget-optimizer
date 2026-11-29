import React from 'react';
import type { CleanestWindow } from '../types/airBudget';

interface SeniorCarePlaybookProps {
  cleanestWindow: CleanestWindow;
}

/** Practical daily care guidance tailored for senior parents with asthma. */
export const SeniorCarePlaybook: React.FC<SeniorCarePlaybookProps> = ({ cleanestWindow }) => {
  return (
    <section
      aria-label="Senior parent with asthma daily care playbook"
      className="panel"
      style={{ borderLeft: '4px solid var(--accent)' }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 8,
          flexWrap: 'wrap',
          marginBottom: 8,
        }}
      >
        <h3 style={{ fontSize: 16 }}>Senior Parent with Asthma — Practical Daily Care</h3>
        <span className="pill pill-teal">Sensitive Airway Mode (≤ 380 µg)</span>
      </div>
      <ul
        style={{
          margin: 0,
          paddingLeft: 18,
          fontSize: 13,
          color: 'var(--ink2)',
          display: 'flex',
          flexDirection: 'column',
          gap: 5,
        }}
      >
        <li>
          <strong>Shift Morning Walk &amp; Clinic to Midday Sun:</strong> Avoid 7:00 AM cold smog &amp; 6:00 PM peak;
          step out during <span className="mono">{cleanestWindow.label}</span> ({cleanestWindow.avgPm25} µg/m³) when
          airways tolerate warmer air better.
        </li>
        <li>
          <strong>Breathable Mask Rule:</strong> If a tight N95 feels restrictive for 45 min, take the midday window
          or substitute indoor hallway stretching &amp; pranayama.
        </li>
        <li>
          <strong>Zero-Hardware Home Triggers:</strong> Use damp mopping instead of dry broom sweeping, avoid
          agarbatti/dhoop/coils during closed-window hours, and keep reliever inhaler ready before stepping out.
        </li>
      </ul>
    </section>
  );
};
