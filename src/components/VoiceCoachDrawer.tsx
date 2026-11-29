import React, { useEffect, useRef, useState } from 'react';
import { Code2, Mic, MicOff, Send, Sparkles, Volume2, VolumeX } from 'lucide-react';
import type { CoachContextPayload, CoachStructuredResponse } from '../types/airBudget';
import { askCoachRemoteOrLocal } from '../services/apiClient';

interface VoiceCoachDrawerProps {
  context: CoachContextPayload;
  geminiApiKey: string;
  onGeminiApiKeyChange: (key: string) => void;
  externalPromptTrigger?: { question: string; nonce: number } | null;
}

interface CoachTurn {
  id: string;
  question: string;
  reply: CoachStructuredResponse;
}

const SAMPLE_PROMPTS = [
  'Kya main shaam ko balcony khol sakta hoon?',
  'When is the safest time for my run today?',
  'What should a senior with asthma do today?',
  'क्या मैं बाहर दौड़ सकता हूँ?',
];

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
}

export const VoiceCoachDrawer: React.FC<VoiceCoachDrawerProps> = ({
  context,
  geminiApiKey,
  onGeminiApiKeyChange,
  externalPromptTrigger,
}) => {
  const [question, setQuestion] = useState('Kya main shaam ko balcony khol sakta hoon?');
  const [turns, setTurns] = useState<CoachTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [speechSupported, setSpeechSupported] = useState(false);
  const [showJsonInspector, setShowJsonInspector] = useState(false);
  const [showKeyInput, setShowKeyInput] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);

  useEffect(() => {
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    setSpeechSupported(Boolean(win.SpeechRecognition || win.webkitSpeechRecognition));
  }, []);

  const speakText = (text: string, lang: 'en' | 'hi' | 'hinglish') => {
    if (!ttsEnabled || typeof window === 'undefined' || !('speechSynthesis' in window)) {
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = lang === 'hi' || lang === 'hinglish' ? 'hi-IN' : 'en-IN';
      utter.rate = 1.02;
      utter.onstart = () => setSpeaking(true);
      utter.onend = () => setSpeaking(false);
      utter.onerror = () => setSpeaking(false);
      window.speechSynthesis.speak(utter);
    } catch {
      setSpeaking(false);
    }
  };

  const submitQuestion = async (qText: string) => {
    const trimmed = qText.trim();
    if (!trimmed) return;
    setQuestion(trimmed);
    setLoading(true);
    try {
      const res = await askCoachRemoteOrLocal(trimmed, context, geminiApiKey);
      setTurns((prev) => [
        { id: `${Date.now()}`, question: trimmed, reply: res },
        ...prev.slice(0, 2),
      ]);
      speakText(res.spokenReply, res.language);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (externalPromptTrigger?.question) {
      submitQuestion(externalPromptTrigger.question);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalPromptTrigger?.nonce]);

  const toggleMic = () => {
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) return;

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    const rec = new SpeechRec();
    rec.lang = 'en-IN';
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript;
      if (transcript) {
        setQuestion(transcript);
        submitQuestion(transcript);
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  return (
    <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div
            style={{
              width: 34,
              height: 34,
              borderRadius: 8,
              background: 'var(--ink)',
              color: '#ffffff',
              display: 'grid',
              placeItems: 'center',
            }}
          >
            <Sparkles size={18} />
          </div>
          <div>
            <h3 style={{ fontSize: 18, fontWeight: 600 }}>Grounded Voice &amp; Schedule Coach</h3>
            <p style={{ margin: 0, fontSize: 12.5, color: 'var(--mute)' }}>
              Ask in English, Hindi, or Hinglish — cites only pre-computed JSON numbers.
            </p>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          {speaking && (
            <span className="pill pill-teal" style={{ fontSize: 11 }}>
              <span className="pulse-dot" style={{ background: 'var(--accent)' }} /> Speaking
            </span>
          )}
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              if (ttsEnabled && typeof window !== 'undefined' && 'speechSynthesis' in window) {
                window.speechSynthesis.cancel();
                setSpeaking(false);
              }
              setTtsEnabled((v) => !v);
            }}
            aria-label={ttsEnabled ? 'Mute voice playback' : 'Enable voice playback'}
            aria-pressed={ttsEnabled}
            title={ttsEnabled ? 'Voice playback on' : 'Voice playback muted'}
          >
            {ttsEnabled ? <Volume2 size={14} aria-hidden="true" /> : <VolumeX size={14} aria-hidden="true" />}
          </button>
          <button
            type="button"
            className={`btn btn-sm ${showJsonInspector ? 'btn-primary' : ''}`}
            onClick={() => setShowJsonInspector((v) => !v)}
            aria-expanded={showJsonInspector}
            title="Inspect pre-computed JSON grounded context"
          >
            <Code2 size={14} aria-hidden="true" /> JSON
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowKeyInput((v) => !v)}
          >
            {geminiApiKey ? 'Gemini Key ✓' : 'Optional Key'}
          </button>
        </div>
      </div>

      {showKeyInput && (
        <div className="panel-muted" style={{ padding: 12 }}>
          <label htmlFor="coach-gemini-key-input" className="field-label">
            Optional Gemini API Key (uses grounded engine even without key)
          </label>
          <input
            id="coach-gemini-key-input"
            type="password"
            placeholder="AIza... (stored locally in browser)"
            className="input-sm"
            style={{ width: '100%' }}
            value={geminiApiKey}
            onChange={(e) => onGeminiApiKeyChange(e.target.value)}
          />
        </div>
      )}

      {/* Quick sample chips */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        {SAMPLE_PROMPTS.map((p) => (
          <button
            key={p}
            type="button"
            className="seg-btn"
            style={{ fontSize: 12, padding: '5px 10px' }}
            onClick={() => submitQuestion(p)}
          >
            {p}
          </button>
        ))}
      </div>

      {/* Input Row */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submitQuestion(question);
        }}
        style={{ display: 'flex', gap: 8 }}
      >
        <input
          aria-label="Ask the AirBudget Voice Coach in English, Hindi, or Hinglish"
          className="input-sm"
          style={{ flex: 1, padding: '10px 12px', fontSize: 14 }}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask in English, Hindi, or Hinglish..."
        />
        {speechSupported && (
          <button
            type="button"
            className={`btn ${listening ? 'btn-amber' : ''}`}
            onClick={toggleMic}
            title="Speak your question"
          >
            {listening ? (
              <>
                <span className="pulse-dot" style={{ background: '#ffffff' }} />
                <MicOff size={16} />
                Listening
              </>
            ) : (
              <>
                <Mic size={16} />
                Mic
              </>
            )}
          </button>
        )}
        <button type="submit" className="btn btn-primary" disabled={loading}>
          <Send size={15} /> {loading ? 'Thinking...' : 'Ask'}
        </button>
      </form>

      {/* Response History (Latest on top, or initial welcome card) */}
      {turns.length === 0 ? (
        <div
          style={{
            borderLeft: '3px solid var(--accent)',
            background: 'var(--surface)',
            padding: '12px 14px',
            borderRadius: '0 8px 8px 0',
            fontSize: 13.5,
            color: 'var(--ink2)',
          }}
        >
          <div style={{ fontWeight: 600, color: 'var(--ink)', marginBottom: 4 }}>
            Hi! I am your grounded AirBudget Assistant for {context.cityName}.
          </div>
          <div>
            Today&apos;s {context.personaName} plan can drop exposure from{' '}
            <strong className="mono">{context.baselineDoseUg} µg</strong> to{' '}
            <strong className="mono">{context.optimizedDoseUg} µg</strong> (−{context.savingsPercent}%),
            centered on the <strong className="mono">{context.cleanestWindow.label}</strong> window.
            Tap a question above or press <strong>Mic</strong> to ask in English, Hindi, or Hinglish.
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {turns.map((turn, tIdx) => (
            <div
              key={turn.id}
              style={{
                borderLeft: `3px solid ${tIdx === 0 ? 'var(--accent)' : 'var(--hair)'}`,
                background: tIdx === 0 ? 'var(--surface)' : '#fcfcfd',
                opacity: tIdx === 0 ? 1 : 0.84,
                padding: '12px 14px',
                borderRadius: '0 8px 8px 0',
                display: 'flex',
                flexDirection: 'column',
                gap: 7,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: 'var(--mute)', fontStyle: 'italic' }}>
                  “{turn.question}”
                </span>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  <span className="pill pill-teal" style={{ fontSize: 11 }}>
                    {turn.reply.language === 'hi'
                      ? 'Hindi'
                      : turn.reply.language === 'hinglish'
                        ? 'Hinglish'
                        : 'English'}
                  </span>
                  <span className="pill" style={{ fontSize: 11 }}>
                    {turn.reply.source === 'gemini' ? 'Gemini Structured JSON' : 'Grounded Deterministic'}
                  </span>
                </div>
              </div>

              <p style={{ margin: 0, fontSize: 14.5, fontWeight: 500, color: 'var(--ink)' }}>
                {turn.reply.spokenReply}
              </p>

              <ul style={{ margin: '2px 0 0', paddingLeft: 18, fontSize: 12.5, color: 'var(--ink2)' }}>
                {turn.reply.summaryPoints.map((pt, i) => (
                  <li key={i}>{pt}</li>
                ))}
              </ul>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 2 }}>
                <span style={{ fontSize: 11, color: 'var(--mute)', marginRight: 4 }}>Cited from JSON:</span>
                {turn.reply.groundedNumbersCited.map((c, idx) => (
                  <span key={idx} className="mono" style={{ fontSize: 11, background: '#e2e8f0', padding: '1px 6px', borderRadius: 4 }}>
                    {c}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {showJsonInspector && (
        <div
          className="mono"
          style={{
            fontSize: 11.5,
            background: '#0f172a',
            color: '#e2e8f0',
            padding: 12,
            borderRadius: 8,
            overflowX: 'auto',
            maxHeight: 240,
          }}
        >
          <div style={{ color: '#5eead4', marginBottom: 6 }}>
            // Pre-computed JSON passed to Coach (Zero LLM Arithmetic)
          </div>
          <pre style={{ margin: 0 }}>{JSON.stringify(context, null, 2)}</pre>
        </div>
      )}
    </div>
  );
};
