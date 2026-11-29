import { describe, expect, it } from 'vitest';
import { buildDeterministicGroundedReply, detectLanguage } from './geminiCoach';
import type { CoachContextPayload } from '../types/airBudget';

const SAMPLE_CTX: CoachContextPayload = {
  cityName: 'Delhi NCR',
  personaName: 'Two-Wheeler Commuter',
  baselineDoseUg: 1270,
  optimizedDoseUg: 620,
  savingsUg: 650,
  savingsPercent: 51,
  dailyBudgetTargetUg: 650,
  isAllDaySevere: false,
  cleanestWindow: {
    startHour: 13,
    endHour: 14,
    avgPm25: 95,
    avgAqi: 217,
    label: '1:00 PM – 2:00 PM',
  },
  peakHour: {
    hour: 21,
    pm25: 240,
    aqi: 392,
    label: '9:00 PM',
  },
  homeVentWindowLabel: '1:00 PM – 1:30 PM',
  purifierSummary: '12.5 ACH (HEPA)',
  swapOptions: [
    {
      activityId: 'commute',
      activityTitle: 'Morning commute',
      suggestedHourLabel: '10:00 AM',
      maskAction: 'Well-Fitted N95 Mask',
      estimatedSavingsUg: 169,
      plainReason: 'Wear a well-fitted N95 mask during commute.',
    },
  ],
};

describe('geminiCoach deterministic grounding', () => {
  it('detects English, Hindi, and Hinglish accurately', () => {
    expect(detectLanguage('When is the safest time for my run today?')).toBe('en');
    expect(detectLanguage('Kya main shaam ko balcony khol sakta hoon?')).toBe('hinglish');
    expect(detectLanguage('क्या मैं बाहर दौड़ सकता हूँ?')).toBe('hi');
  });

  it('cites pre-computed JSON numbers for Hinglish balcony query', () => {
    const reply = buildDeterministicGroundedReply('Kya main shaam ko balcony khol sakta hoon?', SAMPLE_CTX);
    expect(reply.language).toBe('hinglish');
    expect(reply.source).toBe('deterministic-grounded');
    expect(reply.spokenReply).toContain('240');
    expect(reply.spokenReply).toContain('1:00 PM');
  });

  it('answers cigarette equivalence and senior asthma questions accurately', () => {
    const cigReply = buildDeterministicGroundedReply('How many cigarettes is this equal to?', SAMPLE_CTX);
    expect(cigReply.spokenReply).toContain('1270');
    expect(cigReply.spokenReply).toContain('cigarettes');

    const seniorReply = buildDeterministicGroundedReply('What should a senior with asthma do today?', SAMPLE_CTX);
    expect(seniorReply.spokenReply).toContain('inhaler');
    expect(seniorReply.spokenReply).toContain('1:00 PM – 2:00 PM');
  });

  it('switches to indoor substitution advice on all-day severe smog', () => {
    const severeCtx: CoachContextPayload = { ...SAMPLE_CTX, isAllDaySevere: true };
    const reply = buildDeterministicGroundedReply('Can I run outside today?', severeCtx);
    expect(reply.spokenReply.toLowerCase()).toContain('indoor');
    expect(reply.spokenReply).toContain('250');
  });
});
