import React from 'react';
import { Home, Wind, CheckCircle2 } from 'lucide-react';
import type {
  HomeAdvisorConfig,
  HomeAdvisorResult,
  PurifierTier,
  RoomPresetId,
} from '../types/airBudget';
import { ROOM_PRESETS } from '../engine/homeAdvisor';

interface HomeAdvisorPanelProps {
  config: HomeAdvisorConfig;
  result: HomeAdvisorResult;
  onChange: (next: HomeAdvisorConfig) => void;
}

export const HomeAdvisorPanel: React.FC<HomeAdvisorPanelProps> = ({
  config,
  result,
  onChange,
}) => {
  const handlePresetChange = (preset: RoomPresetId) => {
    if (preset === 'custom') {
      onChange({ ...config, roomPreset: 'custom' });
    } else {
      const p = ROOM_PRESETS[preset];
      onChange({
        ...config,
        roomPreset: preset,
        areaSqFt: p.areaSqFt,
        ceilingFt: p.ceilingFt,
      });
    }
  };

  return (
    <div className="panel">
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
        <div
          style={{
            width: 34,
            height: 34,
            borderRadius: 8,
            background: 'var(--accent-soft)',
            color: 'var(--accent-dark)',
            display: 'grid',
            placeItems: 'center',
          }}
        >
          <Home size={18} />
        </div>
        <div>
          <h3 style={{ fontSize: 18, fontWeight: 600 }}>Zero-Hardware Home Advisor</h3>
          <p style={{ margin: 0, fontSize: 12.5, color: 'var(--mute)' }}>
            Room volume + CADR decay model — no indoor IoT sensors required.
          </p>
        </div>
      </div>

      {/* Controls */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 14 }}>
        <div>
          <label htmlFor="home-room-preset" className="field-label">Room Size</label>
          <select
            id="home-room-preset"
            className="input-sm select-sm"
            style={{ width: '100%' }}
            value={config.roomPreset}
            onChange={(e) => handlePresetChange(e.target.value as RoomPresetId)}
          >
            <option value="bedroom">Bedroom (120 sq ft)</option>
            <option value="living">Living Room (280 sq ft)</option>
            <option value="studio">Studio / 1BHK (450 sq ft)</option>
            <option value="custom">Custom Area</option>
          </select>
        </div>

        <div>
          <label htmlFor="home-purifier-tier" className="field-label">Purifier Status</label>
          <select
            id="home-purifier-tier"
            className="input-sm select-sm"
            style={{ width: '100%' }}
            value={config.purifierTier}
            onChange={(e) =>
              onChange({ ...config, purifierTier: e.target.value as PurifierTier })
            }
          >
            <option value="none">No Purifier</option>
            <option value="basic">Basic (CADR 200 m³/h)</option>
            <option value="hepa">HEPA (CADR 400 m³/h)</option>
          </select>
        </div>
      </div>

      {config.roomPreset === 'custom' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 14 }}>
          <div>
            <label className="field-label">Area (sq ft)</label>
            <input
              type="number"
              min={50}
              max={3000}
              className="input-sm"
              style={{ width: '100%' }}
              value={config.areaSqFt}
              onChange={(e) =>
                onChange({ ...config, areaSqFt: Math.max(50, Number(e.target.value) || 120) })
              }
            />
          </div>
          <div>
            <label className="field-label">Ceiling Height (ft)</label>
            <input
              type="number"
              min={7}
              max={18}
              step={0.5}
              className="input-sm"
              style={{ width: '100%' }}
              value={config.ceilingFt}
              onChange={(e) =>
                onChange({ ...config, ceilingFt: Math.max(7, Number(e.target.value) || 9.5) })
              }
            />
          </div>
        </div>
      )}

      {/* Key Outputs */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
          gap: 10,
          marginBottom: 14,
        }}
      >
        <div className="panel-muted" style={{ padding: 12 }}>
          <div className="field-label" style={{ marginBottom: 2 }}>
            30-Min Vent Window
          </div>
          <div className="mono" style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--accent-dark)' }}>
            {result.safestVentWindow.label}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--mute)' }}>
            Outdoor ~{result.safestVentWindow.avgPm25} µg/m³
          </div>
        </div>

        <div className="panel-muted" style={{ padding: 12 }}>
          <div className="field-label" style={{ marginBottom: 2 }}>
            Evening Indoor PM2.5
          </div>
          <div className="mono" style={{ fontSize: 13.5, fontWeight: 700 }}>
            {result.optimizedIndoorEveningPm25} µg/m³
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--mute)' }}>
            vs {result.baselineIndoorEveningPm25} unpurified
          </div>
        </div>

        <div className="panel-muted" style={{ padding: 12 }}>
          <div className="field-label" style={{ marginBottom: 2 }}>
            Purifier Clean Rate
          </div>
          <div className="mono" style={{ fontSize: 13.5, fontWeight: 700 }}>
            {result.achPurifier > 0 ? `${result.achPurifier} ACH` : '0 ACH'}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--mute)' }}>
            {result.minutesToHalveIndoorPm25
              ? `Halves in ~${result.minutesToHalveIndoorPm25}m`
              : `${result.roomVolumeM3} m³ room`}
          </div>
        </div>
      </div>

      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          gap: 8,
          background: 'var(--band)',
          padding: '10px 12px',
          borderRadius: 8,
          fontSize: 13,
          marginBottom: 12,
        }}
      >
        <Wind size={16} style={{ marginTop: 2, flexShrink: 0, color: 'var(--accent-dark)' }} />
        <div>
          <strong>Purifier Runtime Plan:</strong> {result.recommendedModeSchedule}
        </div>
      </div>

      <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
        {result.actionChecklist.map((item, idx) => (
          <li
            key={idx}
            style={{ display: 'flex', alignItems: 'flex-start', gap: 8, fontSize: 13, color: 'var(--ink2)' }}
          >
            <CheckCircle2 size={15} style={{ marginTop: 3, flexShrink: 0, color: 'var(--accent)' }} />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};

