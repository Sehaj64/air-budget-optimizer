import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Bell,
  CheckCircle2,
  Cpu,
  Flame,
  Globe,
  RefreshCw,
  Share2,
  SlidersHorizontal,
  Sparkles,
  Wind,
  X,
} from 'lucide-react';
import type {
  CityId,
  CoachContextPayload,
  DailyBudgetResult,
  GeneratedNotificationMessage,
  HomeAdvisorConfig,
  HomeAdvisorResult,
  HourlyForecastPoint,
  NotificationPreferences,
  PersonaId,
  ScheduleBlock,
} from './types/airBudget';
import { CITY_PRESETS, PERSONA_TEMPLATES } from './data/airData';
import {
  PROTECTION_LABELS,
  evaluateDailyAirBudget,
  formatHourLabel,
} from './engine/doseEngine';
import { evaluateHomeAdvisor } from './engine/homeAdvisor';
import {
  checkPythonBackend,
  evaluateHomeRemoteOrLocal,
  evaluateScheduleRemoteOrLocal,
  fetchLiveAirData,
  reverseGeocodeRemoteOrLocal,
  type LocationMatch,
} from './services/apiClient';
import { LocationPicker } from './components/LocationPicker';
import {
  DEFAULT_NOTIFICATION_PREFS,
  buildSlotNotificationMessage,
  triggerBrowserNotification,
} from './services/notifications';
import { HourlyCurveChart } from './components/HourlyCurveChart';
import { ScheduleBuilder } from './components/ScheduleBuilder';
import { HomeAdvisorPanel } from './components/HomeAdvisorPanel';
import { VoiceCoachDrawer } from './components/VoiceCoachDrawer';
import { NotificationPanel } from './components/NotificationPanel';
import { JudgeGuideModal } from './components/JudgeGuideModal';

interface ToastAlert {
  id: string;
  cityName: string;
  headline: string;
  body: string;
  deliveryMode: 'browser' | 'toast-only';
}

const DEMO_TOUR_STEPS: Array<{ step: 1 | 2 | 3 | 4; time: string; title: string; detail: string }> = [
  {
    step: 1,
    time: '0–15s',
    title: 'Baseline Problem (1,270 µg — Over Limit)',
    detail: 'Delhi NCR Two-Wheeler Commuter breathes ~2.9 cig-eq. PM2.5/day with an unmasked 6 PM run.',
  },
  {
    step: 2,
    time: '15–30s',
    title: 'Smart Swaps Applied (−51% → 620 µg)',
    detail: 'Shifts run to 1 PM clean window, adds N95 commute filter, and pairs midday vent + HEPA.',
  },
  {
    step: 3,
    time: '30–45s',
    title: 'Multilingual Grounded Voice Coach',
    detail: 'Detects Hinglish and cites exact peak (240 µg/m³) & 1:00 PM safe vent window from JSON.',
  },
  {
    step: 4,
    time: '45–60s',
    title: 'Opt-In 6:00 PM Phone / Browser AQI Alert',
    detail: 'Fires lock-screen preview + Web Notification with recurring .ICS calendar export.',
  },
];

function getInitialQueryParams(): { city?: CityId; persona?: PersonaId; swaps?: boolean } {
  if (typeof window === 'undefined') return {};
  const params = new URLSearchParams(window.location.search);
  const c = params.get('city');
  const p = params.get('persona');
  const s = params.get('swaps');
  return {
    city: c === 'delhi' || c === 'bengaluru' || c === 'mumbai' || c === 'severe' ? c : undefined,
    persona: p === 'commuter' || p === 'runner' || p === 'senior' ? p : undefined,
    swaps: s === '1',
  };
}

export function App() {
  const initialParams = useMemo(() => getInitialQueryParams(), []);
  const initialPersona: PersonaId = initialParams.persona ?? 'commuter';

  const [cityId, setCityId] = useState<CityId>(initialParams.city ?? 'delhi');
  const [personaId, setPersonaId] = useState<PersonaId>(initialPersona);
  const [blocks, setBlocks] = useState<ScheduleBlock[]>(PERSONA_TEMPLATES[initialPersona].blocks);
  const [dailyTargetUg, setDailyTargetUg] = useState<number>(
    PERSONA_TEMPLATES[initialPersona].dailyBudgetTargetUg
  );
  const [swapsApplied, setSwapsApplied] = useState<boolean>(Boolean(initialParams.swaps));
  const [disabledSwapIds, setDisabledSwapIds] = useState<string[]>([]);

  const [useLiveData, setUseLiveData] = useState<boolean>(false);
  const [liveHourly, setLiveHourly] = useState<HourlyForecastPoint[] | null>(null);
  const [liveStatusLabel, setLiveStatusLabel] = useState<string>('Reference Demo Day');
  const [fetchingLive, setFetchingLive] = useState<boolean>(false);
  const [customLocation, setCustomLocation] = useState<LocationMatch | null>(null);
  const [locatingGps, setLocatingGps] = useState<boolean>(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [recentLocations, setRecentLocations] = useState<LocationMatch[]>(() => {
    try {
      const saved = localStorage.getItem('airbudget_recent_locations');
      if (saved) return JSON.parse(saved);
    } catch {
      // ignore
    }
    return [];
  });

  const [pythonBackendOnline, setPythonBackendOnline] = useState<boolean>(false);
  const [activeEngine, setActiveEngine] = useState<'python-fastapi' | 'client-ts'>('client-ts');

  const [homeConfig, setHomeConfig] = useState<HomeAdvisorConfig>({
    roomPreset: 'bedroom',
    areaSqFt: 120,
    ceilingFt: 9.5,
    purifierTier: 'hepa',
  });

  const [notifPrefs, setNotifPrefs] = useState<NotificationPreferences>(() => {
    try {
      const saved = localStorage.getItem('airbudget_notif_prefs');
      if (saved) return JSON.parse(saved);
    } catch {
      // ignore storage errors
    }
    return DEFAULT_NOTIFICATION_PREFS;
  });

  const [geminiApiKey, setGeminiApiKey] = useState<string>(() => {
    try {
      return localStorage.getItem('airbudget_gemini_key') || '';
    } catch {
      return '';
    }
  });
  const [googleAqKey, setGoogleAqKey] = useState<string>(() => {
    try {
      return localStorage.getItem('airbudget_google_aq_key') || '';
    } catch {
      return '';
    }
  });

  const [toasts, setToasts] = useState<ToastAlert[]>([]);
  const [copiedShare, setCopiedShare] = useState(false);
  const [judgeModalOpen, setJudgeModalOpen] = useState(false);
  const [activeDemoStep, setActiveDemoStep] = useState<1 | 2 | 3 | 4 | null>(null);
  const [coachTrigger, setCoachTrigger] = useState<{ question: string; nonce: number } | null>(
    null
  );

  const coachRef = useRef<HTMLDivElement | null>(null);
  const notifRef = useRef<HTMLDivElement | null>(null);

  const activeCity = useMemo(
    () => CITY_PRESETS.find((c) => c.id === cityId) ?? CITY_PRESETS[0],
    [cityId]
  );

  const activeLocationName = customLocation ? customLocation.displayName : activeCity.name;
  const activeLat = customLocation ? customLocation.lat : activeCity.lat;
  const activeLon = customLocation ? customLocation.lon : activeCity.lon;

  const activeHourly = useMemo(
    () => (useLiveData && liveHourly ? liveHourly : activeCity.hourly),
    [useLiveData, liveHourly, activeCity]
  );

  // Instant deterministic local calculation so UI never flickers, synced with Python FastAPI
  const [budgetResult, setBudgetResult] = useState<DailyBudgetResult>(() =>
    evaluateDailyAirBudget(
      PERSONA_TEMPLATES.commuter.blocks,
      CITY_PRESETS[0].hourly,
      PERSONA_TEMPLATES.commuter.dailyBudgetTargetUg
    )
  );
  const [homeResult, setHomeResult] = useState<HomeAdvisorResult>(() =>
    evaluateHomeAdvisor(
      { roomPreset: 'bedroom', areaSqFt: 120, ceilingFt: 9.5, purifierTier: 'hepa' },
      CITY_PRESETS[0].hourly
    )
  );

  useEffect(() => {
    checkPythonBackend().then((online) => {
      setPythonBackendOnline(online);
      if (online) setActiveEngine('python-fastapi');
    });
  }, []);

  useEffect(() => {
    let cancelled = false;
    setBudgetResult(evaluateDailyAirBudget(blocks, activeHourly, dailyTargetUg));
    evaluateScheduleRemoteOrLocal(blocks, activeHourly, dailyTargetUg).then(({ result, engine }) => {
      if (!cancelled) {
        setBudgetResult(result);
        setActiveEngine(engine);
        if (engine === 'python-fastapi') setPythonBackendOnline(true);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [blocks, activeHourly, dailyTargetUg]);

  useEffect(() => {
    let cancelled = false;
    setHomeResult(evaluateHomeAdvisor(homeConfig, activeHourly));
    evaluateHomeRemoteOrLocal(homeConfig, activeHourly).then((res) => {
      if (!cancelled) setHomeResult(res);
    });
    return () => {
      cancelled = true;
    };
  }, [homeConfig, activeHourly]);

  useEffect(() => {
    try {
      localStorage.setItem('airbudget_notif_prefs', JSON.stringify(notifPrefs));
    } catch {
      // ignore
    }
  }, [notifPrefs]);

  // Scheduled browser check-in watcher (checks every 30s if current minute matches an enabled slot)
  const lastFiredKeyRef = useRef<string>('');
  useEffect(() => {
    if (!notifPrefs.masterEnabled) return;
    const interval = setInterval(() => {
      const now = new Date();
      const hhmm = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
      const dayKey = now.toISOString().slice(0, 10);
      for (const slot of notifPrefs.slots) {
        if (slot.enabled && slot.time24 === hhmm) {
          const fireKey = `${dayKey}-${slot.id}-${hhmm}`;
          if (lastFiredKeyRef.current !== fireKey) {
            lastFiredKeyRef.current = fireKey;
            const msg = buildSlotNotificationMessage(
              slot,
              activeHourly,
              budgetResult.cleanestWindow.label
            );
            handleTestNotification(msg);
          }
        }
      }
    }, 30000);
    return () => clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notifPrefs, activeHourly, budgetResult.cleanestWindow.label]);

  const handleCitySelect = async (nextCityId: CityId) => {
    setCityId(nextCityId);
    setCustomLocation(null);
    setLocationError(null);
    setUseLiveData(false);
    setLiveHourly(null);
    setLiveStatusLabel('Reference Demo Day');
  };

  const handleSelectCustomLocation = async (loc: LocationMatch) => {
    setLocationError(null);
    setFetchingLive(true);
    setCustomLocation(loc);
    setCityId('custom');
    setRecentLocations((prev) => {
      const filtered = prev.filter((item) => item.displayName !== loc.displayName);
      const next = [loc, ...filtered].slice(0, 3);
      try {
        localStorage.setItem('airbudget_recent_locations', JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
    try {
      const data = await fetchLiveAirData('custom', loc.lat, loc.lon, loc.displayName, googleAqKey);
      if (data && data.hourly.length === 24) {
        setLiveHourly(data.hourly);
        setUseLiveData(true);
        setLiveStatusLabel(
          data.isLive
            ? `${data.source === 'google-aq' ? 'Google AQ' : 'Live Open-Meteo'} · ${loc.name}`
            : `Preset Fallback · ${loc.name}`
        );
      } else {
        setLocationError(`Could not fetch live forecast for ${loc.displayName}. Showing nearest reference curve.`);
      }
    } finally {
      setFetchingLive(false);
    }
  };

  const handleUseMyLocation = () => {
    setLocationError(null);
    if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
      setLocationError('Geolocation is not supported in this browser. Search your city manually.');
      return;
    }
    setLocatingGps(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          const { latitude, longitude } = pos.coords;
          const loc = await reverseGeocodeRemoteOrLocal(latitude, longitude);
          await handleSelectCustomLocation(loc);
        } finally {
          setLocatingGps(false);
        }
      },
      (err) => {
        setLocatingGps(false);
        setLocationError(
          err.code === 1
            ? 'Location permission denied. Please allow location access or search your city by name.'
            : 'Unable to determine GPS position right now. Search your city by name.'
        );
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 }
    );
  };

  const handleToggleLiveForecast = async () => {
    if (useLiveData && !customLocation) {
      setUseLiveData(false);
      setLiveStatusLabel('Reference Demo Day');
      return;
    }
    setFetchingLive(true);
    try {
      const data = await fetchLiveAirData(activeCity.id, activeLat, activeLon, activeLocationName, googleAqKey);
      if (data && data.hourly.length === 24) {
        setLiveHourly(data.hourly);
        setUseLiveData(true);
        setLiveStatusLabel(
          data.isLive
            ? data.source === 'google-aq'
              ? 'Live Google Air Quality 24h'
              : 'Live Open-Meteo 24h'
            : 'Preset Fallback'
        );
      } else {
        setLiveStatusLabel('Preset Fallback (Offline)');
      }
    } finally {
      setFetchingLive(false);
    }
  };

  const handlePersonaSelect = (nextPersona: PersonaId) => {
    const template = PERSONA_TEMPLATES[nextPersona];
    setPersonaId(nextPersona);
    setBlocks(template.blocks);
    setDailyTargetUg(template.dailyBudgetTargetUg);
    setSwapsApplied(false);
    setDisabledSwapIds([]);
  };

  const handleUpdateBlock = (id: string, patch: Partial<ScheduleBlock>) => {
    setBlocks((prev) => prev.map((b) => (b.id === id ? { ...b, ...patch } : b)));
  };

  const handleAddBlock = (block: ScheduleBlock) => {
    setBlocks((prev) => [...prev, block]);
  };

  const handleRemoveBlock = (id: string) => {
    setBlocks((prev) => prev.filter((b) => b.id !== id));
  };

  const handleResetBlocks = () => {
    const template = PERSONA_TEMPLATES[personaId];
    setBlocks(template.blocks);
    setDailyTargetUg(template.dailyBudgetTargetUg);
    setSwapsApplied(false);
  };

  const handleTestNotification = async (msg: GeneratedNotificationMessage) => {
    const mode = await triggerBrowserNotification(msg, activeLocationName);
    const id = `${msg.slotId}-${Date.now()}`;
    setToasts((prev) => [
      ...prev.slice(-2),
      {
        id,
        cityName: activeLocationName,
        headline: msg.headline,
        body: msg.body,
        deliveryMode: mode,
      },
    ]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 6500);
  };

  useEffect(() => {
    if (typeof window === 'undefined') return;
    if (cityId === 'custom') return;
    const params = new URLSearchParams(window.location.search);
    params.set('city', cityId);
    params.set('persona', personaId);
    if (swapsApplied) {
      params.set('swaps', '1');
    } else {
      params.delete('swaps');
    }
    const nextUrl = `${window.location.pathname}?${params.toString()}`;
    window.history.replaceState(null, '', nextUrl);
  }, [cityId, personaId, swapsApplied]);

  const handleShareSummary = async () => {
    const cigEq = (displayedDose / 440).toFixed(1);
    const shareUrl = typeof window !== 'undefined' ? window.location.href : '';
    const text = [
      `AirBudget Plan · ${activeLocationName} (${PERSONA_TEMPLATES[personaId].name})`,
      `Daily Exposure: ${budgetResult.baselineDoseUg} µg → ${displayedDose} µg (−${effectiveSavingsPct}% | ~${cigEq} cig-eq.)`,
      `Cleanest Window: ${budgetResult.cleanestWindow.label} (${budgetResult.cleanestWindow.avgPm25} µg/m³)`,
      ...budgetResult.swapOptions.map((s) => `• ${s.activityTitle}: ${s.plainReason}`),
      shareUrl ? `Open plan: ${shareUrl}` : '',
    ]
      .filter(Boolean)
      .join('\n');
    try {
      await navigator.clipboard.writeText(text);
      setCopiedShare(true);
      setTimeout(() => setCopiedShare(false), 2500);
    } catch {
      // ignore clipboard restriction
    }
  };

  const handleRunDemoStep = (step: 1 | 2 | 3 | 4) => {
    setActiveDemoStep(step);
    if (step === 1) {
      setCityId('delhi');
      setCustomLocation(null);
      setLocationError(null);
      setUseLiveData(false);
      setLiveHourly(null);
      setLiveStatusLabel('Reference Demo Day');
      handlePersonaSelect('commuter');
      setSwapsApplied(false);
      setDisabledSwapIds([]);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (step === 2) {
      setCityId('delhi');
      setCustomLocation(null);
      setLocationError(null);
      setUseLiveData(false);
      setLiveHourly(null);
      setLiveStatusLabel('Reference Demo Day');
      handlePersonaSelect('commuter');
      setDisabledSwapIds([]);
      setTimeout(() => setSwapsApplied(true), 60);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (step === 3) {
      setSwapsApplied(true);
      setDisabledSwapIds([]);
      coachRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      setCoachTrigger({
        question: 'Kya main shaam ko balcony khol sakta hoon?',
        nonce: Date.now(),
      });
    } else if (step === 4) {
      notifRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      setNotifPrefs((prev) => ({ ...prev, masterEnabled: true }));
      const eveningSlot = notifPrefs.slots.find((s) => s.id === 'evening') ?? notifPrefs.slots[2];
      const msg = buildSlotNotificationMessage(
        eveningSlot,
        activeHourly,
        budgetResult.cleanestWindow.label
      );
      handleTestNotification(msg);
    }
  };

  const coachContext: CoachContextPayload = useMemo(
    () => ({
      cityName: activeLocationName,
      personaName: PERSONA_TEMPLATES[personaId].name,
      baselineDoseUg: budgetResult.baselineDoseUg,
      optimizedDoseUg: budgetResult.optimizedDoseUg,
      savingsUg: budgetResult.savingsUg,
      savingsPercent: budgetResult.savingsPercent,
      dailyBudgetTargetUg: budgetResult.dailyBudgetTargetUg,
      isAllDaySevere: budgetResult.isAllDaySevere,
      cleanestWindow: budgetResult.cleanestWindow,
      peakHour: budgetResult.peakHour,
      homeVentWindowLabel: homeResult.safestVentWindow.label,
      purifierSummary: `${homeResult.achPurifier} ACH (${homeConfig.purifierTier.toUpperCase()})`,
      swapOptions: budgetResult.swapOptions.map((s) => ({
        activityId: s.activityId,
        activityTitle: s.activityTitle,
        suggestedHourLabel: formatHourLabel(s.suggestedStartHour),
        maskAction: PROTECTION_LABELS[s.suggestedProtectionMode],
        estimatedSavingsUg: s.estimatedSavingsUg,
        plainReason: s.plainReason,
      })),
    }),
    [activeLocationName, personaId, budgetResult, homeResult, homeConfig.purifierTier]
  );

  const toggleIndividualSwap = (swapId: string) => {
    if (!swapsApplied) {
      // Enable swaps mode with only this clicked swap enabled
      const allOtherIds = budgetResult.swapOptions
        .filter((s) => s.id !== swapId)
        .map((s) => s.id);
      setDisabledSwapIds(allOtherIds);
      setSwapsApplied(true);
      return;
    }
    setDisabledSwapIds((prev) => {
      const next = prev.includes(swapId)
        ? prev.filter((id) => id !== swapId)
        : [...prev, swapId];
      if (next.length >= budgetResult.swapOptions.length) {
        setSwapsApplied(false);
        return [];
      }
      return next;
    });
  };

  const effectiveBlocks = useMemo(() => {
    if (!swapsApplied) return budgetResult.baselineBlocks;
    return budgetResult.baselineBlocks.map((base, idx) => {
      const swap = budgetResult.swapOptions.find((s) => s.activityId === base.id);
      if (swap && !disabledSwapIds.includes(swap.id)) {
        return budgetResult.optimizedBlocks[idx] ?? base;
      }
      return base;
    });
  }, [swapsApplied, disabledSwapIds, budgetResult]);

  const displayedDose = useMemo(
    () => effectiveBlocks.reduce((acc, b) => acc + b.doseUg, 0),
    [effectiveBlocks]
  );
  const effectiveSavingsUg = Math.max(0, budgetResult.baselineDoseUg - displayedDose);
  const effectiveSavingsPct =
    budgetResult.baselineDoseUg > 0
      ? Math.round((effectiveSavingsUg / budgetResult.baselineDoseUg) * 100)
      : 0;
  const displayedStatus: 'within' | 'near' | 'over' =
    displayedDose <= budgetResult.dailyBudgetTargetUg
      ? 'within'
      : displayedDose <= budgetResult.dailyBudgetTargetUg * 1.1
        ? 'near'
        : 'over';
  const displayedBlocks = effectiveBlocks;
  const meterScaleMax = Math.max(budgetResult.baselineDoseUg * 1.15, budgetResult.dailyBudgetTargetUg * 1.4);
  const doseBarPct = Math.min(100, Math.round((displayedDose / meterScaleMax) * 100));
  const targetMarkerPct = Math.min(96, Math.round((budgetResult.dailyBudgetTargetUg / meterScaleMax) * 100));

  const currentHour = new Date().getHours();
  const nowPoint = activeHourly.find((h) => h.hour === currentHour) ?? activeHourly[0];
  const baseCigEq = (budgetResult.baselineDoseUg / 440).toFixed(1);
  const displayedCigEq = (displayedDose / 440).toFixed(1);
  const topDriverBlock = useMemo(() => {
    if (!displayedBlocks.length) return null;
    return displayedBlocks.reduce((best, cur) => (cur.doseUg > best.doseUg ? cur : best), displayedBlocks[0]);
  }, [displayedBlocks]);
  const activeTourItem = activeDemoStep
    ? DEMO_TOUR_STEPS.find((d) => d.step === activeDemoStep) ?? null
    : null;

  return (
    <div className="app-shell">
      {/* Top Bar */}
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-mark">A</div>
            <div>
              <div className="brand-title">Personal Air Budget &amp; Schedule Optimizer</div>
              <div className="brand-sub">
                Deterministic PM2.5 inhaled-dose math · Smart swaps · Multilingual voice coach
              </div>
            </div>
          </div>

          <div className="topbar-actions">
            <span className={`pill ${pythonBackendOnline ? 'pill-teal' : ''}`}>
              <Cpu size={13} />
              {activeEngine === 'python-fastapi' ? 'Python 3.11 FastAPI' : 'Client Engine Ready'}
            </span>
            <button type="button" className="btn btn-sm" onClick={handleShareSummary}>
              <Share2 size={14} />
              {copiedShare ? 'Copied Plan ✓' : 'Share Summary'}
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => setJudgeModalOpen(true)}
            >
              <Sparkles size={14} /> 60-Sec Judge Demo
            </button>
          </div>
        </div>
      </header>

      <main className="main-container">
        {activeTourItem && (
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
                onClick={() => handleRunDemoStep((activeTourItem.step - 1) as 1 | 2 | 3 | 4)}
              >
                <ArrowLeft size={13} /> Prev
              </button>
              {activeTourItem.step < 4 ? (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => handleRunDemoStep((activeTourItem.step + 1) as 1 | 2 | 3 | 4)}
                >
                  Next Step <ArrowRight size={13} />
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => setActiveDemoStep(null)}
                >
                  Finish Tour ✓
                </button>
              )}
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setActiveDemoStep(null)}
                aria-label="Close guided tour"
              >
                <X size={13} />
              </button>
            </div>
          </div>
        )}

        {/* City, GPS & Persona Controls */}
        <section className="panel-muted" style={{ background: 'var(--band)', padding: '16px 20px' }}>
          <div className="control-strip" style={{ border: 'none', padding: 0, background: 'transparent' }}>
            <div>
              <span className="field-label">1. Select City / Air Scenario</span>
              <div className="segmented">
                {CITY_PRESETS.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className={`seg-btn ${cityId === c.id && !useLiveData && !customLocation ? 'active' : ''}`}
                    onClick={() => handleCitySelect(c.id)}
                  >
                    {c.id === 'severe' ? <AlertTriangle size={13} /> : null}
                    {c.name}
                  </button>
                ))}
                <button
                  type="button"
                  className={`seg-btn ${useLiveData ? 'active-teal' : ''}`}
                  onClick={handleToggleLiveForecast}
                  disabled={fetchingLive || cityId === 'severe'}
                  title="Fetch live 24h air quality from Open-Meteo API"
                >
                  {fetchingLive ? <RefreshCw size={13} className="spin" /> : <Globe size={13} />}
                  {useLiveData ? 'Live Open-Meteo ✓' : 'Fetch Live AQI'}
                </button>
              </div>
            </div>

            <div>
              <span className="field-label">2. Select Daily Persona</span>
              <div className="segmented">
                {(Object.keys(PERSONA_TEMPLATES) as PersonaId[]).map((pid) => (
                  <button
                    key={pid}
                    type="button"
                    className={`seg-btn ${personaId === pid ? 'active' : ''}`}
                    onClick={() => handlePersonaSelect(pid)}
                  >
                    {PERSONA_TEMPLATES[pid].name}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <span className="field-label">3. Daily Target (µg)</span>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <SlidersHorizontal size={14} color="var(--mute)" />
                <input
                  type="number"
                  min={180}
                  max={1500}
                  step={25}
                  className="input-sm mono"
                  style={{ width: 90 }}
                  value={dailyTargetUg}
                  onChange={(e) => setDailyTargetUg(Math.max(180, Number(e.target.value) || 650))}
                />
              </div>
            </div>
          </div>

          <LocationPicker
            activeLocationName={activeLocationName}
            activeLat={activeLat}
            activeLon={activeLon}
            isLive={useLiveData}
            locating={locatingGps}
            locationError={locationError}
            recentLocations={recentLocations}
            onUseMyLocation={handleUseMyLocation}
            onSelectLocation={handleSelectCustomLocation}
          />
        </section>

        {/* Hero KPI & Smart Swaps CTA */}
        <section className="hero-grid">
          <div className={`panel budget-card ${swapsApplied ? 'optimized' : ''}`}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16, flexWrap: 'wrap' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
                  <span className="field-label" style={{ margin: 0 }}>
                    Estimated Daily Inhaled PM2.5 Budget
                  </span>
                  <span className="pill">{liveStatusLabel}</span>
                  <span className="pill pill-amber mono" style={{ fontSize: 11.5 }}>
                    Now ({nowPoint.label}): AQI {nowPoint.aqi} · {nowPoint.pm25} µg/m³
                  </span>
                </div>

                <div style={{ display: 'flex', alignItems: 'baseline', gap: 14, flexWrap: 'wrap' }}>
                  <div
                    className="kpi-num mono"
                    style={{
                      color:
                        displayedStatus === 'over'
                          ? 'var(--amber-dark)'
                          : 'var(--accent-dark)',
                    }}
                  >
                    {displayedDose.toLocaleString()} µg
                  </div>
                  {swapsApplied && effectiveSavingsUg > 0 && (
                    <span className="pill pill-teal mono" style={{ fontSize: 13 }}>
                      −{effectiveSavingsPct}% (−{effectiveSavingsUg} µg saved)
                    </span>
                  )}
                </div>

                {/* Health equivalence + top exposure driver */}
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
                  <span
                    className="pill mono"
                    style={{ fontSize: 11.5 }}
                    title="Berkeley Earth PM2.5 rule of thumb: ~22 µg/m³ over 24h (20 m³ air ≈ 440 µg) ≈ 1 cigarette"
                  >
                    <Flame size={12} color={displayedStatus === 'over' ? '#d97706' : '#0d9488'} />
                    {swapsApplied && effectiveSavingsUg > 0
                      ? `~${baseCigEq} → ~${displayedCigEq} cig-eq./day`
                      : `~${displayedCigEq} cigarettes/day eq.`}
                  </span>
                  {topDriverBlock && (
                    <span className="pill" style={{ fontSize: 11.5 }}>
                      Top driver: <strong style={{ marginLeft: 3 }}>{topDriverBlock.title}</strong> ({topDriverBlock.doseUg} µg)
                    </span>
                  )}
                </div>
              </div>

              <div>
                {displayedStatus === 'over' ? (
                  <span className="pill pill-red" style={{ fontSize: 13, padding: '6px 12px' }}>
                    <AlertTriangle size={14} /> Over Daily Limit ({budgetResult.dailyBudgetTargetUg} µg)
                  </span>
                ) : (
                  <span className="pill pill-teal" style={{ fontSize: 13, padding: '6px 12px' }}>
                    <CheckCircle2 size={14} /> Within Daily Budget ({budgetResult.dailyBudgetTargetUg} µg)
                  </span>
                )}
              </div>
            </div>

            {/* Budget Progress Bar */}
            <div>
              <div className="progress-track">
                <div
                  className="progress-target-mark"
                  style={{ left: `${targetMarkerPct}%` }}
                  title={`Target limit: ${budgetResult.dailyBudgetTargetUg} µg`}
                />
                <div
                  className="progress-fill"
                  style={{
                    width: `${doseBarPct}%`,
                    background:
                      displayedStatus === 'over' ? 'var(--amber)' : 'var(--accent)',
                  }}
                />
              </div>
              <div
                className="mono"
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontSize: 11.5,
                  color: 'var(--mute)',
                  marginTop: 6,
                }}
              >
                <span>0 µg</span>
                <span>Target: {budgetResult.dailyBudgetTargetUg} µg</span>
                <span>Baseline: {budgetResult.baselineDoseUg.toLocaleString()} µg</span>
              </div>
            </div>

            {/* Action Toggle Bar */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 12,
                flexWrap: 'wrap',
                paddingTop: 10,
                borderTop: '1px solid var(--hair-light)',
              }}
            >
              <div style={{ fontSize: 13, color: 'var(--ink2)' }}>
                {budgetResult.isAllDaySevere ? (
                  <strong style={{ color: 'var(--red-dark)' }}>
                    All-day severe episode (&gt; 250 µg/m³ every hour) — indoor substitution active.
                  </strong>
                ) : (
                  <>
                    Cleanest window today:{' '}
                    <strong className="mono">{budgetResult.cleanestWindow.label}</strong> (
                    <span className="mono">{budgetResult.cleanestWindow.avgPm25} µg/m³</span>)
                  </>
                )}
              </div>

              <button
                type="button"
                className={`btn ${swapsApplied ? 'btn-amber' : 'btn-primary'}`}
                onClick={() => {
                  if (swapsApplied) {
                    setSwapsApplied(false);
                    setDisabledSwapIds([]);
                  } else {
                    setDisabledSwapIds([]);
                    setSwapsApplied(true);
                  }
                }}
                disabled={budgetResult.swapOptions.length === 0}
              >
                <Activity size={16} />
                {swapsApplied
                  ? 'Show Unoptimized Baseline'
                  : `Apply Smart Swaps (−${budgetResult.savingsPercent}%)`}
              </button>
            </div>
          </div>

          {/* Right Hero Card: Top Swap Cards (Interactive Per-Swap Toggles) */}
          <div className="panel-muted" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ fontSize: 16 }}>
                Recommended Schedule Swaps ({budgetResult.swapOptions.length})
              </h3>
              <span className="mono" style={{ fontSize: 12, color: 'var(--accent-dark)', fontWeight: 600 }}>
                {swapsApplied ? `Saving ${effectiveSavingsUg} µg` : `Save ${budgetResult.savingsUg} µg/day`}
              </span>
            </div>

            {budgetResult.swapOptions.length === 0 ? (
              <p style={{ fontSize: 13, color: 'var(--mute)', margin: 0 }}>
                Your schedule is already well protected for {activeLocationName}. Try switching to Delhi NCR or Severe Smog Day to test swaps.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {budgetResult.swapOptions.map((swap) => {
                  const isActive = swapsApplied && !disabledSwapIds.includes(swap.id);
                  return (
                    <button
                      key={swap.id}
                      type="button"
                      className={`swap-card ${isActive ? 'active' : ''}`}
                      onClick={() => toggleIndividualSwap(swap.id)}
                      title="Click to toggle this individual swap"
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                          <input
                            type="checkbox"
                            checked={isActive}
                            readOnly
                            tabIndex={-1}
                          />
                          <strong style={{ fontSize: 13.5, color: 'var(--ink)' }}>{swap.activityTitle}</strong>
                        </span>
                        <span className="mono pill pill-teal" style={{ fontSize: 11.5 }}>
                          {swap.baselineDoseUg} <ArrowRight size={11} /> {swap.optimizedDoseUg} µg
                        </span>
                      </div>
                      <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--ink2)' }}>
                        {swap.plainReason}
                      </p>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </section>

        {/* Chart + Schedule */}
        <section className="workspace-grid">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <HourlyCurveChart
              hourly={activeHourly}
              baselineBlocks={budgetResult.baselineBlocks}
              optimizedBlocks={effectiveBlocks}
              swapsApplied={swapsApplied}
              cleanestWindow={budgetResult.cleanestWindow}
              isAllDaySevere={budgetResult.isAllDaySevere}
              dailyBudgetTargetUg={budgetResult.dailyBudgetTargetUg}
              currentHour={currentHour}
            />

            <ScheduleBuilder
              blocks={blocks}
              computedBlocks={displayedBlocks}
              swapOptions={budgetResult.swapOptions.filter((s) => !swapsApplied || !disabledSwapIds.includes(s.id))}
              swapsApplied={swapsApplied}
              onUpdateBlock={handleUpdateBlock}
              onAddBlock={handleAddBlock}
              onRemoveBlock={handleRemoveBlock}
              onResetBlocks={handleResetBlocks}
            />

            {personaId === 'senior' && (
              <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 8 }}>
                  <h3 style={{ fontSize: 16 }}>Senior Parent with Asthma — Practical Daily Care</h3>
                  <span className="pill pill-teal">Sensitive Airway Mode (≤ 380 µg)</span>
                </div>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: 'var(--ink2)', display: 'flex', flexDirection: 'column', gap: 5 }}>
                  <li>
                    <strong>Shift Morning Walk &amp; Clinic to Midday Sun:</strong> Avoid 7:00 AM cold smog &amp; 6:00 PM peak; step out during{' '}
                    <span className="mono">{budgetResult.cleanestWindow.label}</span> ({budgetResult.cleanestWindow.avgPm25} µg/m³) when airways tolerate warmer air better.
                  </li>
                  <li>
                    <strong>Breathable Mask Rule:</strong> If a tight N95 feels restrictive for 45 min, take the midday window or substitute indoor hallway stretching &amp; pranayama.
                  </li>
                  <li>
                    <strong>Zero-Hardware Home Triggers:</strong> Use damp mopping instead of dry broom sweeping, avoid agarbatti/dhoop/coils during closed-window hours, and keep reliever inhaler ready before stepping out.
                  </li>
                </ul>
              </div>
            )}
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <div ref={coachRef}>
              <VoiceCoachDrawer
                context={coachContext}
                geminiApiKey={geminiApiKey}
                onGeminiApiKeyChange={(key) => {
                  setGeminiApiKey(key);
                  try {
                    localStorage.setItem('airbudget_gemini_key', key);
                  } catch {
                    // ignore
                  }
                }}
                externalPromptTrigger={coachTrigger}
              />
            </div>

            <HomeAdvisorPanel
              config={homeConfig}
              result={homeResult}
              onChange={setHomeConfig}
            />
          </div>
        </section>

        {/* Opt-In Phone & Browser Notification Schedule */}
        <section ref={notifRef}>
          <NotificationPanel
            cityName={activeLocationName}
            hourly={activeHourly}
            cleanestWindowLabel={budgetResult.cleanestWindow.label}
            prefs={notifPrefs}
            onChangePrefs={setNotifPrefs}
            onTestSlot={handleTestNotification}
          />
        </section>

        {/* Transparent Formula Footer */}
        <footer
          style={{
            borderTop: '1px solid var(--hair-light)',
            paddingTop: 18,
            display: 'flex',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
            fontSize: 12.5,
            color: 'var(--mute)',
          }}
        >
          <div className="mono">
            Dose Formula: PM2.5 (µg/m³) × Ventilation (m³/hr) × Duration (hr) × Protection Factor
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Wind size={14} />
            <span>Heuristic exposure estimator for schedule decisions; not medical diagnosis.</span>
          </div>
        </footer>
      </main>

      {/* Judge Guide Modal */}
      <JudgeGuideModal
        open={judgeModalOpen}
        onClose={() => setJudgeModalOpen(false)}
        onRunDemoStep={handleRunDemoStep}
        googleAqKey={googleAqKey}
        onGoogleAqKeyChange={(key) => {
          setGoogleAqKey(key);
          try {
            localStorage.setItem('airbudget_google_aq_key', key);
          } catch {
            // ignore
          }
        }}
      />

      {/* Phone Lock-Screen Notification Toast Stack */}
      {toasts.length > 0 && (
        <div className="phone-toast-stack" role="status" aria-live="polite">
          {toasts.map((t) => (
            <div key={t.id} className="phone-toast">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11.5, fontWeight: 600, color: '#5eead4' }}>
                  <Bell size={13} /> AirBudget · {t.cityName}
                </span>
                <span style={{ fontSize: 10.5, color: '#94a3b8' }}>
                  {t.deliveryMode === 'browser' ? 'Sent to OS + Preview' : 'Lock-Screen Preview'}
                </span>
              </div>
              <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 2 }}>{t.headline}</div>
              <div style={{ fontSize: 12.5, color: '#cbd5e1', lineHeight: 1.4 }}>{t.body}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default App;
