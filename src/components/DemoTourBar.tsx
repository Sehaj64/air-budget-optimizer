import React from 'react';
import { ArrowLeft, ArrowRight, X } from 'lucide-react';

export interface TourStepMeta {
  step: 1 | 2 | 3 | 4;
  time: string;
  title: string;
  detail: string;
}

interface DemoTourBarProps {
  activeTourItem: TourStepMeta | null;
  onSelectStep: (step: 1 | 2 | 3 | 4) => void;
  onClose: () => void;
}

/** Sticky 60-second judge demo stepper banner. */
export const DemoTourBar: React.FC<DemoTourBarProps> = ({
  activeTourItem,
  onSelectStep,
  onClose,
}) => {
  if (!activeTourItem) return null;

  return (
    <div className="demo-tour-bar" role="region" aria-label="60-second judge demo tour">
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <span className="pill pill-teal mono" style={{ fontSize: 11.5 }}>
          Step {activeTourItem.step}/4 · {activeTourItem.time}
        </span>
        <div>
          <strong style={{ fontSize: 13.5 }}>{activeTourItem.title}</strong>
          <div style={{ fontSize: 12, color: '#cbd5e1' }}>{activeTourItem.detail}</div>
        </div>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
        <button
          type="button"
          className="btn btn-sm"
          disabled={activeTourItem.step === 1}
          onClick={() => onSelectStep((activeTourItem.step - 1) as 1 | 2 | 3 | 4)}
        >
          <ArrowLeft size={13} aria-hidden="true" /> Prev
        </button>
        {activeTourItem.step < 4 ? (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => onSelectStep((activeTourItem.step + 1) as 1 | 2 | 3 | 4)}
          >
            Next Step <ArrowRight size={13} aria-hidden="true" />
          </button>
        ) : (
          <button type="button" className="btn btn-primary btn-sm" onClick={onClose}>
            Finish Tour ✓
          </button>
        )}
        <button
          type="button"
          className="btn btn-sm"
          onClick={onClose}
          aria-label="Close guided tour"
        >
          <X size={13} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
};
