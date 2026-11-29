import React from 'react';
import { Bell, BellRing, CalendarPlus, Check } from 'lucide-react';
import type {
  GeneratedNotificationMessage,
  HourlyForecastPoint,
  NotificationPreferences,
  NotificationSlot,
  NotificationSlotId,
} from '../types/airBudget';
import { buildSlotNotificationMessage } from '../services/notifications';
import { downloadIcsReminders } from '../services/apiClient';

interface NotificationPanelProps {
  cityName: string;
  hourly: HourlyForecastPoint[];
  cleanestWindowLabel: string;
  prefs: NotificationPreferences;
  onChangePrefs: (next: NotificationPreferences) => void;
  onTestSlot: (msg: GeneratedNotificationMessage) => void;
}

export const NotificationPanel: React.FC<NotificationPanelProps> = ({
  cityName,
  hourly,
  cleanestWindowLabel,
  prefs,
  onChangePrefs,
  onTestSlot,
}) => {
  const toggleMaster = () => {
    onChangePrefs({ ...prefs, masterEnabled: !prefs.masterEnabled });
  };

  const updateSlot = (id: NotificationSlotId, patch: Partial<NotificationSlot>) => {
    onChangePrefs({
      ...prefs,
      slots: prefs.slots.map((s) => (s.id === id ? { ...s, ...patch } : s)),
    });
  };

  const handleDownloadIcs = () => {
    downloadIcsReminders(cityName, prefs.slots, hourly, cleanestWindowLabel);
  };

  return (
    <div className="panel">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 12,
          flexWrap: 'wrap',
          marginBottom: 14,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div
            style={{
              width: 34,
              height: 34,
              borderRadius: 8,
              background: prefs.masterEnabled ? 'var(--amber-soft)' : 'var(--band)',
              color: prefs.masterEnabled ? 'var(--amber-dark)' : 'var(--mute)',
              display: 'grid',
              placeItems: 'center',
            }}
          >
            <Bell size={18} />
          </div>
          <div>
            <h3 style={{ fontSize: 18, fontWeight: 600 }}>Opt-In Phone &amp; Browser AQI Check-Ins</h3>
            <p style={{ margin: 0, fontSize: 12.5, color: 'var(--mute)' }}>
              Turn on daily time-of-day AQI alerts or export recurring lock-screen reminders.
            </p>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <button
            type="button"
            className={`btn btn-sm ${prefs.masterEnabled ? 'btn-primary' : ''}`}
            aria-pressed={prefs.masterEnabled}
            onClick={toggleMaster}
          >
            {prefs.masterEnabled ? <Check size={14} aria-hidden="true" /> : null}
            Daily AQI Alerts: {prefs.masterEnabled ? 'ON' : 'OFF'}
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={handleDownloadIcs}
            disabled={!prefs.masterEnabled || !prefs.slots.some((s) => s.enabled)}
          >
            <CalendarPlus size={14} /> Export Phone .ICS
          </button>
        </div>
      </div>

      <div className="subgrid-2" style={{ gap: 12 }}>
        {prefs.slots.map((slot) => {
          const msg = buildSlotNotificationMessage(slot, hourly, cleanestWindowLabel);
          const active = prefs.masterEnabled && slot.enabled;
          return (
            <div
              key={slot.id}
              className="panel-muted"
              style={{
                padding: 14,
                opacity: prefs.masterEnabled ? 1 : 0.6,
                borderColor: active ? '#99f6e4' : 'var(--hair-light)',
                background: active ? '#fcfefe' : 'var(--surface)',
                display: 'flex',
                flexDirection: 'column',
                gap: 8,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600, fontSize: 13.5, cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={slot.enabled}
                    disabled={!prefs.masterEnabled}
                    onChange={(e) => updateSlot(slot.id, { enabled: e.target.checked })}
                  />
                  {slot.label}
                </label>

                <input
                  type="time"
                  className="input-sm mono"
                  value={slot.time24}
                  disabled={!prefs.masterEnabled}
                  onChange={(e) => updateSlot(slot.id, { time24: e.target.value })}
                  aria-label={`${slot.label} time`}
                />
              </div>

              <p style={{ margin: 0, fontSize: 12.5, color: 'var(--ink2)' }}>
                “{msg.body}”
              </p>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 'auto' }}>
                <span className="pill" style={{ fontSize: 11 }}>
                  AQI {msg.aqi} · {msg.aqiCategory}
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={!prefs.masterEnabled}
                  onClick={() => onTestSlot(msg)}
                >
                  <BellRing size={13} /> Test {msg.timeDisplay} Alert
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

