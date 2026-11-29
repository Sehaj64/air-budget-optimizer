import { useEffect, useMemo, useRef, useState } from 'react';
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
} from '../types/airBudget';
import { CITY_PRESETS, PERSONA_TEMPLATES } from '../data/airData';
import { PROTECTION_LABELS, evaluateDailyAirBudget, formatHourLabel } from '../engine/doseEngine';
import { evaluateHomeAdvisor } from '../engine/homeAdvisor';
import {
  checkPythonBackend,
  evaluateHomeRemoteOrLocal,
  evaluateScheduleRemoteOrLocal,
  fetchLiveAirData,
  reverseGeocodeRemoteOrLocal,
  type LocationMatch,
} from '../services/apiClient';
import {
  DEFAULT_NOTIFICATION_PREFS,
  buildSlotNotificationMessage,
  triggerBrowserNotification,
} from '../services/notifications';
import type { TourStepMeta } from '../components/DemoTourBar';

export interface ToastAlert {
  id: string;
  cityName: string;
  headline: string;
  body: string;
  deliveryMode: 'browser' | 'toast-only';
}

export const DEMO_TOUR_STEPS: TourStepMeta[] = [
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

function readStorageJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function readStorageStr(key: string): string {
  try {
    return localStorage.getItem(key) || '';
  } catch {
    return '';
  }
}

function getInitialQueryParams(): { city?: CityId; persona?: PersonaId; swaps?: boolean } {
  if (typeof window === 'undefined') return {};
  const params = new URLSearchParams(window.location.search);
  const c = params.get('city');
  const p = params.get('persona');
  return {
    city: c === 'delhi' || c === 'bengaluru' || c === 'mumbai' || c === 'severe' ? c : undefined,
    persona: p === 'commuter' || p === 'runner' || p === 'senior' ? p : undefined,
    swaps: params.get('swaps') === '1',
  };
}

/** Encapsulates AirBudget state, FastAPI/local engine parity sync, GPS, notifications, and demo tour. */
export function useAirBudgetApp() {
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
  const [recentLocations, setRecentLocations] = useState<LocationMatch[]>(() =>
    readStorageJson('airbudget_recent_locations', [])
  );

  const [pythonBackendOnline, setPythonBackendOnline] = useState<boolean>(false);
  const [activeEngine, setActiveEngine] = useState<'python-fastapi' | 'client-ts'>('client-ts');
  const [homeConfig, setHomeConfig] = useState<HomeAdvisorConfig>({
    roomPreset: 'bedroom',
    areaSqFt: 120,
    ceilingFt: 9.5,
    purifierTier: 'hepa',
  });
  const [notifPrefs, setNotifPrefs] = useState<NotificationPreferences>(() =>
    readStorageJson('airbudget_notif_prefs', DEFAULT_NOTIFICATION_PREFS)
  );
  const [geminiApiKey, setGeminiApiKey] = useState<string>(() => readStorageStr('airbudget_gemini_key'));
  const [googleAqKey, setGoogleAqKey] = useState<string>(() => readStorageStr('airbudget_google_aq_key'));

  const [toasts, setToasts] = useState<ToastAlert[]>([]);
  const [copiedShare, setCopiedShare] = useState(false);
  const [judgeModalOpen, setJudgeModalOpen] = useState(false);
  const [activeDemoStep, setActiveDemoStep] = useState<1 | 2 | 3 | 4 | null>(null);
  const [coachTrigger, setCoachTrigger] = useState<{ question: string; nonce: number } | null>(null);

  const coachRef = useRef<HTMLDivElement | null>(null);
  const notifRef = useRef<HTMLDivElement | null>(null);
  const lastFiredKeyRef = useRef<string>('');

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
      // ignore storage errors
    }
  }, [notifPrefs]);

  useEffect(() => {
    if (typeof window === 'undefined' || cityId === 'custom') return;
    const params = new URLSearchParams(window.location.search);
    params.set('city', cityId);
    params.set('persona', personaId);
    if (swapsApplied) params.set('swaps', '1');
    else params.delete('swaps');
    window.history.replaceState(null, '', `${window.location.pathname}?${params.toString()}`);
  }, [cityId, personaId, swapsApplied]);

  const handleTestNotification = async (msg: GeneratedNotificationMessage) => {
    const mode = await triggerBrowserNotification(msg, activeLocationName);
    const id = `${msg.slotId}-${Date.now()}`;
    setToasts((prev) => [
      ...prev.slice(-2),
      { id, cityName: activeLocationName, headline: msg.headline, body: msg.body, deliveryMode: mode },
    ]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 6500);
  };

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
            handleTestNotification(buildSlotNotificationMessage(slot, activeHourly, budgetResult.cleanestWindow.label));
          }
        }
      }
    }, 30000);
    return () => clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notifPrefs, activeHourly, budgetResult.cleanestWindow.label]);

  const handleCitySelect = (nextCityId: CityId) => {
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
      const next = [loc, ...prev.filter((item) => item.displayName !== loc.displayName)].slice(0, 3);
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
          const loc = await reverseGeocodeRemoteOrLocal(pos.coords.latitude, pos.coords.longitude);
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

  const toggleIndividualSwap = (swapId: string) => {
    if (!swapsApplied) {
      setDisabledSwapIds(budgetResult.swapOptions.filter((s) => s.id !== swapId).map((s) => s.id));
      setSwapsApplied(true);
      return;
    }
    setDisabledSwapIds((prev) => {
      const next = prev.includes(swapId) ? prev.filter((id) => id !== swapId) : [...prev, swapId];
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
      return swap && !disabledSwapIds.includes(swap.id) ? (budgetResult.optimizedBlocks[idx] ?? base) : base;
    });
  }, [swapsApplied, disabledSwapIds, budgetResult]);

  const displayedDose = useMemo(() => effectiveBlocks.reduce((acc, b) => acc + b.doseUg, 0), [effectiveBlocks]);
  const effectiveSavingsUg = Math.max(0, budgetResult.baselineDoseUg - displayedDose);
  const effectiveSavingsPct =
    budgetResult.baselineDoseUg > 0 ? Math.round((effectiveSavingsUg / budgetResult.baselineDoseUg) * 100) : 0;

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
    if (step === 1 || step === 2) {
      handleCitySelect('delhi');
      handlePersonaSelect('commuter');
      if (step === 2) setTimeout(() => setSwapsApplied(true), 60);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (step === 3) {
      setSwapsApplied(true);
      setDisabledSwapIds([]);
      coachRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      setCoachTrigger({ question: 'Kya main shaam ko balcony khol sakta hoon?', nonce: Date.now() });
    } else {
      notifRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      setNotifPrefs((prev) => ({ ...prev, masterEnabled: true }));
      const eveningSlot = notifPrefs.slots.find((s) => s.id === 'evening') ?? notifPrefs.slots[2];
      handleTestNotification(buildSlotNotificationMessage(eveningSlot, activeHourly, budgetResult.cleanestWindow.label));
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

  return {
    cityId,
    personaId,
    blocks,
    dailyTargetUg,
    setDailyTargetUg,
    swapsApplied,
    setSwapsApplied,
    disabledSwapIds,
    setDisabledSwapIds,
    useLiveData,
    liveStatusLabel,
    fetchingLive,
    customLocation,
    locatingGps,
    locationError,
    recentLocations,
    pythonBackendOnline,
    activeEngine,
    homeConfig,
    setHomeConfig,
    notifPrefs,
    setNotifPrefs,
    geminiApiKey,
    setGeminiApiKey: (key: string) => {
      setGeminiApiKey(key);
      try {
        localStorage.setItem('airbudget_gemini_key', key);
      } catch {
        // ignore
      }
    },
    googleAqKey,
    setGoogleAqKey: (key: string) => {
      setGoogleAqKey(key);
      try {
        localStorage.setItem('airbudget_google_aq_key', key);
      } catch {
        // ignore
      }
    },
    toasts,
    copiedShare,
    judgeModalOpen,
    setJudgeModalOpen,
    activeDemoStep,
    setActiveDemoStep,
    coachTrigger,
    coachRef,
    notifRef,
    activeLocationName,
    activeLat,
    activeLon,
    activeHourly,
    budgetResult,
    homeResult,
    effectiveBlocks,
    displayedDose,
    effectiveSavingsUg,
    effectiveSavingsPct,
    coachContext,
    handleCitySelect,
    handleSelectCustomLocation,
    handleUseMyLocation,
    handleToggleLiveForecast,
    handlePersonaSelect,
    handleUpdateBlock: (id: string, patch: Partial<ScheduleBlock>) =>
      setBlocks((prev) => prev.map((b) => (b.id === id ? { ...b, ...patch } : b))),
    handleAddBlock: (block: ScheduleBlock) => setBlocks((prev) => [...prev, block]),
    handleRemoveBlock: (id: string) => setBlocks((prev) => prev.filter((b) => b.id !== id)),
    handleResetBlocks: () => handlePersonaSelect(personaId),
    handleTestNotification,
    handleShareSummary,
    handleRunDemoStep,
    toggleIndividualSwap,
  };
}
