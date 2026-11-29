import React, { useState } from 'react';
import { Calculator, ChevronDown, ChevronUp, Plus, RotateCcw, ShieldCheck, Trash2 } from 'lucide-react';
import type {
  ActivityCategory,
  ComputedBlockDose,
  ProtectionMode,
  ScheduleBlock,
  SwapOption,
} from '../types/airBudget';
import {
  PROTECTION_LABELS,
  VENTILATION_RATES_M3_HR,
  formatHourLabel,
} from '../engine/doseEngine';

interface ScheduleBuilderProps {
  blocks: ScheduleBlock[];
  computedBlocks: ComputedBlockDose[];
  swapOptions: SwapOption[];
  swapsApplied: boolean;
  onUpdateBlock: (id: string, patch: Partial<ScheduleBlock>) => void;
  onAddBlock: (block: ScheduleBlock) => void;
  onRemoveBlock: (id: string) => void;
  onResetBlocks: () => void;
}

const HOUR_CHOICES = Array.from({ length: 48 }, (_, i) => i * 0.5);

export const ScheduleBuilder: React.FC<ScheduleBuilderProps> = ({
  blocks,
  computedBlocks,
  swapOptions,
  swapsApplied,
  onUpdateBlock,
  onAddBlock,
  onRemoveBlock,
  onResetBlocks,
}) => {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [newTitle, setNewTitle] = useState('Evening Errand Walk');
  const [newCategory, setNewCategory] = useState<ActivityCategory>('errand');
  const [newStart, setNewStart] = useState(18);
  const [newDuration, setNewDuration] = useState(0.5);

  const handleAdd = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    const isOutdoor = newCategory === 'outdoor_exercise' || newCategory === 'errand' || newCategory === 'commute';
    onAddBlock({
      id: `custom-${Date.now()}`,
      title: newTitle.trim(),
      category: newCategory,
      startHour: newStart,
      durationHours: newDuration,
      ventilationRateM3Hr: VENTILATION_RATES_M3_HR[newCategory],
      protectionMode: isOutdoor ? 'none' : 'indoors_closed',
      flexible: true,
      canSubstituteIndoor: newCategory === 'outdoor_exercise',
      indoorSubstituteTitle: `${newTitle.trim()} (Indoors)`,
    });
    setShowAddForm(false);
  };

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
          <h3 style={{ fontSize: 18, fontWeight: 600 }}>Daily Schedule &amp; Dose Breakdown</h3>
          <p style={{ margin: '2px 0 0', fontSize: 13, color: 'var(--mute)' }}>
            Inspect exact formula math per block or customize hours, duration, and mask/purifier protection.
          </p>
        </div>

        <div style={{ display: 'flex', gap: 8 }}>
          <button type="button" className="btn btn-sm" onClick={() => setShowAddForm((v) => !v)}>
            <Plus size={14} /> Add Activity
          </button>
          <button type="button" className="btn btn-sm" onClick={onResetBlocks} title="Reset to persona preset">
            <RotateCcw size={14} /> Reset
          </button>
        </div>
      </div>

      {showAddForm && (
        <form
          onSubmit={handleAdd}
          className="panel-muted add-activity-form"
        >
          <div>
            <label htmlFor="new-activity-name" className="field-label">Activity Name</label>
            <input
              id="new-activity-name"
              className="input-sm"
              style={{ width: '100%' }}
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="new-activity-category" className="field-label">Category</label>
            <select
              id="new-activity-category"
              className="input-sm select-sm"
              style={{ width: '100%' }}
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value as ActivityCategory)}
            >
              <option value="outdoor_exercise">Outdoor Exercise (2.8 m³/hr)</option>
              <option value="commute">Commute (1.3 m³/hr)</option>
              <option value="errand">Outdoor Errand (1.15 m³/hr)</option>
              <option value="indoor_work">Indoor Work (0.45 m³/hr)</option>
              <option value="home_evening">Home Evening (0.40 m³/hr)</option>
            </select>
          </div>
          <div>
            <label htmlFor="new-activity-start" className="field-label">Start Time</label>
            <select
              id="new-activity-start"
              className="input-sm select-sm"
              style={{ width: '100%' }}
              value={newStart}
              onChange={(e) => setNewStart(Number(e.target.value))}
            >
              {HOUR_CHOICES.map((h) => (
                <option key={h} value={h}>
                  {formatHourLabel(h)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="new-activity-hours" className="field-label">Hours</label>
            <input
              id="new-activity-hours"
              type="number"
              min={0.25}
              max={14}
              step={0.25}
              className="input-sm"
              style={{ width: '100%' }}
              value={newDuration}
              onChange={(e) => setNewDuration(Math.max(0.25, Number(e.target.value) || 0.5))}
            />
          </div>
          <button type="submit" className="btn btn-primary btn-sm">
            Save
          </button>
        </form>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {(() => {
          const totalDose = Math.max(
            1,
            computedBlocks.reduce((acc, item) => acc + item.doseUg, 0)
          );
          return computedBlocks.map((cb) => {
            const orig = blocks.find((b) => b.id === cb.id) ?? cb;
            const matchingSwap = swapOptions.find((s) => s.activityId === cb.id);
            const isSwapped = swapsApplied && Boolean(matchingSwap);
            const isExpanded = expandedId === cb.id;
            const sharePct = Math.round((cb.doseUg / totalDose) * 100);

            return (
              <div key={cb.id} className={`activity-row ${isSwapped ? 'swapped' : ''}`}>
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 12,
                    flexWrap: 'wrap',
                  }}
                >
                  <div style={{ flex: '1 1 240px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <span style={{ fontWeight: 600, fontSize: 15 }}>{cb.title}</span>
                      <span className="pill mono" style={{ fontSize: 11 }}>
                        {sharePct}% of day
                      </span>
                      {isSwapped && matchingSwap && (
                        <span className="pill pill-teal">
                          <ShieldCheck size={12} /> −{matchingSwap.estimatedSavingsUg} µg
                        </span>
                      )}
                      {!isSwapped && matchingSwap && (
                        <span className="pill pill-amber">Save {matchingSwap.estimatedSavingsUg} µg</span>
                      )}
                    </div>
                    <div style={{ fontSize: 12.5, color: 'var(--mute)', marginTop: 3 }}>
                      <span className="mono">{formatHourLabel(cb.startHour)}</span> · {cb.durationHours}h ·{' '}
                      {PROTECTION_LABELS[cb.protectionMode]} · Outdoor avg{' '}
                      <span className="mono">{cb.avgPm25} µg/m³</span>
                    </div>
                  </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ textAlign: 'right' }}>
                    <div
                      className="mono"
                      style={{
                        fontSize: 18,
                        fontWeight: 700,
                        color: isSwapped ? 'var(--accent-dark)' : 'var(--ink)',
                      }}
                    >
                      {cb.doseUg} µg
                    </div>
                    <div style={{ fontSize: 11, color: 'var(--mute)' }}>
                      {cb.aqiCategory.label}
                    </div>
                  </div>

                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setExpandedId(isExpanded ? null : cb.id)}
                    aria-expanded={isExpanded}
                    aria-label={`Toggle math & edit for ${cb.title}`}
                  >
                    <Calculator size={13} aria-hidden="true" />
                    {isExpanded ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
                  </button>
                </div>
              </div>

              {isSwapped && matchingSwap && (
                <div
                  style={{
                    marginTop: 8,
                    fontSize: 12.5,
                    color: 'var(--accent-dark)',
                    background: 'var(--accent-soft)',
                    padding: '6px 10px',
                    borderRadius: 6,
                  }}
                >
                  <strong>Applied Swap:</strong> {matchingSwap.plainReason}
                </div>
              )}

              {isExpanded && (
                <div
                  style={{
                    marginTop: 12,
                    paddingTop: 12,
                    borderTop: '1px solid var(--hair-light)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 10,
                  }}
                >
                  {/* Transparent Formula Readout */}
                  <div
                    className="mono"
                    style={{
                      fontSize: 12,
                      background: 'var(--band)',
                      padding: '8px 12px',
                      borderRadius: 6,
                      color: 'var(--ink)',
                    }}
                  >
                    Formula: {cb.avgPm25} µg/m³ × {cb.ventilationRateM3Hr} m³/hr × {cb.durationHours} hr ×{' '}
                    {cb.protectionFactor} PF = <strong>{cb.doseUg} µg</strong>
                  </div>

                  {!swapsApplied ? (
                    <div
                      style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
                        gap: 10,
                        alignItems: 'end',
                      }}
                    >
                      <div>
                        <label htmlFor={`start-${orig.id}`} className="field-label">Start Hour</label>
                        <select
                          id={`start-${orig.id}`}
                          className="input-sm select-sm"
                          style={{ width: '100%' }}
                          value={orig.startHour}
                          onChange={(e) =>
                            onUpdateBlock(orig.id, { startHour: Number(e.target.value) })
                          }
                        >
                          {HOUR_CHOICES.map((h) => (
                            <option key={h} value={h}>
                              {formatHourLabel(h)}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label htmlFor={`dur-${orig.id}`} className="field-label">Duration (hr)</label>
                        <input
                          id={`dur-${orig.id}`}
                          type="number"
                          min={0.25}
                          max={16}
                          step={0.25}
                          className="input-sm"
                          style={{ width: '100%' }}
                          value={orig.durationHours}
                          onChange={(e) =>
                            onUpdateBlock(orig.id, {
                              durationHours: Math.max(0.25, Number(e.target.value) || 0.5),
                            })
                          }
                        />
                      </div>
                      <div>
                        <label htmlFor={`prot-${orig.id}`} className="field-label">Protection Mode</label>
                        <select
                          id={`prot-${orig.id}`}
                          className="input-sm select-sm"
                          style={{ width: '100%' }}
                          value={orig.protectionMode}
                          onChange={(e) =>
                            onUpdateBlock(orig.id, {
                              protectionMode: e.target.value as ProtectionMode,
                            })
                          }
                        >
                          {Object.entries(PROTECTION_LABELS).map(([k, lbl]) => (
                            <option key={k} value={k}>
                              {lbl}
                            </option>
                          ))}
                        </select>
                      </div>
                      {blocks.length > 1 && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ color: 'var(--red)' }}
                          onClick={() => onRemoveBlock(orig.id)}
                        >
                          <Trash2 size={13} /> Remove
                        </button>
                      )}
                    </div>
                  ) : (
                    <p style={{ margin: 0, fontSize: 12.5, color: 'var(--mute)' }}>
                      Click <strong>Show Unoptimized Baseline</strong> above to manually edit baseline blocks.
                    </p>
                  )}
                </div>
              )}
            </div>
          );
        });
        })()}
      </div>
    </div>
  );
};

