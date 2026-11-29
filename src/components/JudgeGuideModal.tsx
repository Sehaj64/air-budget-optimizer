import React, { useEffect, useState } from 'react';
import { ArrowRight, Check, Copy, Layers, Play, Shield, X } from 'lucide-react';

interface JudgeGuideModalProps {
  open: boolean;
  onClose: () => void;
  onRunDemoStep: (step: 1 | 2 | 3 | 4) => void;
  googleAqKey: string;
  onGoogleAqKeyChange: (key: string) => void;
}

const BUILD_IN_PUBLIC_POST = `Built the Personal Air Budget & Schedule Optimizer for Hack2skill PromptWars using Python (FastAPI) + React + TypeScript!

Instead of showing static AQI numbers, it computes estimated daily inhaled PM2.5 dose (µg) across your activities and finds practical schedule swaps:
• Reference Delhi NCR Two-Wheeler Commuter day: 1,270 µg → 620 µg (−51%) with 3 habit swaps (midday 1:30 PM run, N95 commute, midday vent + HEPA).
• Location-wise live 24h forecasts via GPS or city search (Open-Meteo + optional Google Maps Air Quality API).
• Grounded English / Hindi / Hinglish Voice Coach (cites only pre-computed JSON numbers — zero LLM math hallucinations).
• Opt-in time-of-day AQI browser/phone alerts + recurring .ICS calendar export.

4 Prompt Guardrails used:
1. Separate Math From Language (deterministic Python dose_engine.py -> JSON -> Gemini).
2. Enforce strict JSON structured output schemas for swaps & voice replies.
3. Match user spoken language (EN / HI / Hinglish) in 2-3 short sentences.
4. Explicit all-day severe smog (> 250 µg/m³ every hour) edge-case handler switching to indoor substitution.`;

export const JudgeGuideModal: React.FC<JudgeGuideModalProps> = ({
  open,
  onClose,
  onRunDemoStep,
  googleAqKey,
  onGoogleAqKeyChange,
}) => {
  const [copiedPost, setCopiedPost] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const copyNarrative = async () => {
    try {
      await navigator.clipboard.writeText(BUILD_IN_PUBLIC_POST);
      setCopiedPost(true);
      setTimeout(() => setCopiedPost(false), 2500);
    } catch {
      // ignore clipboard errors
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="judge-modal-title"
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
          <div>
            <h2 id="judge-modal-title" style={{ fontSize: 22 }}>60-Second Judge Demo &amp; Architecture</h2>
            <p style={{ margin: '2px 0 0', fontSize: 13, color: 'var(--mute)' }}>
              Walk through every layer of the Personal Air Budget &amp; Schedule Optimizer.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => {
                onRunDemoStep(1);
                onClose();
              }}
            >
              <Play size={13} aria-hidden="true" /> Start Guided Tour
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={onClose}
              aria-label="Close judge demo guide"
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>
        </div>

        {/* 4-Layer Architecture Strip */}
        <div
          className="panel-muted"
          style={{
            padding: '10px 14px',
            marginBottom: 16,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 8,
            fontSize: 12,
          }}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 600 }}>
            <Layers size={14} color="var(--accent-dark)" /> Architecture:
          </span>
          <span className="pill">1. Air APIs / GPS</span>
          <ArrowRight size={13} color="var(--mute)" />
          <span className="pill pill-teal">2. Python Dose Engine</span>
          <ArrowRight size={13} color="var(--mute)" />
          <span className="pill">3. Grounded Gemini Voice</span>
          <ArrowRight size={13} color="var(--mute)" />
          <span className="pill pill-amber">4. Swaps + .ICS Alerts</span>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 20 }}>
          {[
            {
              step: 1 as const,
              time: '0–15s',
              title: 'Delhi NCR · Two-Wheeler Commuter Baseline',
              desc: 'Resets to the winter-day reference scenario showing Over Daily Limit (1,270 µg vs 650 µg budget).',
            },
            {
              step: 2 as const,
              time: '15–30s',
              title: 'Apply Smart Swaps (−51% Reduction)',
              desc: 'Shifts evening run to 1:00 PM clean window, adds N95 on commute, and enables midday vent + HEPA.',
            },
            {
              step: 3 as const,
              time: '30–45s',
              title: 'Hinglish Grounded Voice Q&A',
              desc: 'Asks "Kya main shaam ko balcony khol sakta hoon?" and gets a grounded reply citing the 1:00 PM window.',
            },
            {
              step: 4 as const,
              time: '45–60s',
              title: 'Fire 6:00 PM Phone/Browser AQI Alert',
              desc: 'Tests the opt-in 6:00 PM Evening Peak notification via Web Notification API + lock-screen toast.',
            },
          ].map((item) => (
            <div
              key={item.step}
              className="panel-muted"
              style={{
                padding: 12,
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: 12,
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span className="pill pill-teal mono">{item.time}</span>
                  <strong style={{ fontSize: 14 }}>{item.title}</strong>
                </div>
                <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--mute)' }}>
                  {item.desc}
                </p>
              </div>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => {
                  onRunDemoStep(item.step);
                  onClose();
                }}
              >
                <Play size={13} /> Run
              </button>
            </div>
          ))}
        </div>

        <h3 style={{ fontSize: 16, marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
          <Shield size={16} color="var(--accent-dark)" /> Four Prompt Engineering Guardrails
        </h3>
        <div className="subgrid-2" style={{ gap: 10, marginBottom: 16 }}>
          <div className="panel" style={{ padding: 12 }}>
            <strong style={{ fontSize: 13 }}>1. Separate Math From Language</strong>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--mute)' }}>
              Python FastAPI (<code>dose_engine.py</code>) computes all µg intake deterministically; Gemini receives only the pre-computed JSON summary.
            </p>
          </div>
          <div className="panel" style={{ padding: 12 }}>
            <strong style={{ fontSize: 13 }}>2. Enforce Structured JSON Swaps</strong>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--mute)' }}>
              Strict schema outputs power one-click UI swap cards without brittle text parsing.
            </p>
          </div>
          <div className="panel" style={{ padding: 12 }}>
            <strong style={{ fontSize: 13 }}>3. Ground Multilingual Voice Replies</strong>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--mute)' }}>
              Automatically detects English, Hindi, or Hinglish and responds in 2–3 crisp spoken sentences.
            </p>
          </div>
          <div className="panel" style={{ padding: 12 }}>
            <strong style={{ fontSize: 13 }}>4. Explicit Severe-Smog Edge Case</strong>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--mute)' }}>
              Select the <em>Severe Smog Day</em> preset (PM2.5 &gt; 250 every hour) to see outdoor rescheduling switch to indoor HEPA substitution.
            </p>
          </div>
        </div>

        <div className="panel-muted" style={{ padding: 12, marginBottom: 14 }}>
          <label htmlFor="google-aq-key-input" className="field-label">
            Optional Google Maps Air Quality API Key (uses zero-key Open-Meteo if blank)
          </label>
          <input
            id="google-aq-key-input"
            type="password"
            placeholder="AIza... (optional for live Google Air Quality forecast:lookup)"
            className="input-sm"
            style={{ width: '100%' }}
            value={googleAqKey}
            onChange={(e) => onGoogleAqKeyChange(e.target.value)}
          />
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 12.5, color: 'var(--mute)' }}>
            Submitting to PromptWars? Copy the ready-to-edit Build-in-Public summary.
          </span>
          <button type="button" className="btn btn-sm" onClick={copyNarrative}>
            {copiedPost ? <Check size={14} /> : <Copy size={14} />}
            {copiedPost ? 'Copied Build-in-Public Post ✓' : 'Copy Build-in-Public Post'}
          </button>
        </div>
      </div>
    </div>
  );
};
