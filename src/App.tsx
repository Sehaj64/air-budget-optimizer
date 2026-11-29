import { useMemo } from 'react';
import {
  AlertTriangle,
  Bell,
  Cpu,
  Globe,
  RefreshCw,
  Share2,
  SlidersHorizontal,
  Sparkles,
  Wind,
} from 'lucide-react';
import type { PersonaId } from './types/airBudget';
import { CITY_PRESETS, PERSONA_TEMPLATES } from './data/airData';
import { DEMO_TOUR_STEPS, useAirBudgetApp } from './hooks/useAirBudgetApp';
import { LocationPicker } from './components/LocationPicker';
import { HourlyCurveChart } from './components/HourlyCurveChart';
import { ScheduleBuilder } from './components/ScheduleBuilder';
import { HomeAdvisorPanel } from './components/HomeAdvisorPanel';
import { VoiceCoachDrawer } from './components/VoiceCoachDrawer';
import { NotificationPanel } from './components/NotificationPanel';
import { JudgeGuideModal } from './components/JudgeGuideModal';
import { HeroBudgetCard } from './components/HeroBudgetCard';
import { SwapRecommendationsCard } from './components/SwapRecommendationsCard';
import { SeniorCarePlaybook } from './components/SeniorCarePlaybook';
import { DemoTourBar } from './components/DemoTourBar';

/** Main AirBudget Personal Air Budget & Schedule Optimizer application shell. */
export function App() {
  const s = useAirBudgetApp();

  const displayedStatus: 'within' | 'near' | 'over' =
    s.displayedDose <= s.budgetResult.dailyBudgetTargetUg
      ? 'within'
      : s.displayedDose <= s.budgetResult.dailyBudgetTargetUg * 1.1
        ? 'near'
        : 'over';

  const meterScaleMax = Math.max(
    s.budgetResult.baselineDoseUg * 1.15,
    s.budgetResult.dailyBudgetTargetUg * 1.4
  );
  const doseBarPct = Math.min(100, Math.round((s.displayedDose / meterScaleMax) * 100));
  const targetMarkerPct = Math.min(
    96,
    Math.round((s.budgetResult.dailyBudgetTargetUg / meterScaleMax) * 100)
  );

  const currentHour = new Date().getHours();
  const nowPoint = s.activeHourly.find((h) => h.hour === currentHour) ?? s.activeHourly[0];
  const baseCigEq = (s.budgetResult.baselineDoseUg / 440).toFixed(1);
  const displayedCigEq = (s.displayedDose / 440).toFixed(1);
  const topDriverBlock = useMemo(() => {
    if (!s.effectiveBlocks.length) return null;
    return s.effectiveBlocks.reduce(
      (best, cur) => (cur.doseUg > best.doseUg ? cur : best),
      s.effectiveBlocks[0]
    );
  }, [s.effectiveBlocks]);

  const activeTourItem = s.activeDemoStep
    ? DEMO_TOUR_STEPS.find((d) => d.step === s.activeDemoStep) ?? null
    : null;

  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace">Skip to optimizer</a>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-mark" aria-hidden="true">A</div>
            <div>
              <h1 className="brand-title" style={{ margin: 0 }}>
                Personal Air Budget &amp; Schedule Optimizer
              </h1>
              <div className="brand-sub">
                Deterministic PM2.5 inhaled-dose math · Smart swaps · Multilingual voice coach
              </div>
            </div>
          </div>

          <div className="topbar-actions">
            <span className={`pill ${s.pythonBackendOnline ? 'pill-teal' : ''}`}>
              <Cpu size={13} aria-hidden="true" />
              {s.activeEngine === 'python-fastapi' ? 'Python 3.11 FastAPI' : 'Client Engine Ready'}
            </span>
            <button type="button" className="btn btn-sm" onClick={s.handleShareSummary}>
              <Share2 size={14} aria-hidden="true" />
              {s.copiedShare ? 'Copied Plan ✓' : 'Share Summary'}
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => s.setJudgeModalOpen(true)}
            >
              <Sparkles size={14} aria-hidden="true" /> 60-Sec Judge Demo
            </button>
          </div>
        </div>
      </header>

      <main id="workspace" tabIndex={-1} className="main-container" aria-label="Personal Air Budget Workspace">
        <DemoTourBar
          activeTourItem={activeTourItem}
          onSelectStep={s.handleRunDemoStep}
          onClose={() => s.setActiveDemoStep(null)}
        />

        <section
          className="panel-muted"
          aria-label="City, GPS location, persona, and daily budget controls"
          style={{ background: 'var(--band)', padding: '16px 20px' }}
        >
          <div className="control-strip" style={{ border: 'none', padding: 0, background: 'transparent' }}>
            <div>
              <span className="field-label">1. Select City / Air Scenario</span>
              <div className="segmented" role="group" aria-label="City scenario presets">
                {CITY_PRESETS.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className={`seg-btn ${s.cityId === c.id && !s.useLiveData && !s.customLocation ? 'active' : ''}`}
                    aria-pressed={s.cityId === c.id && !s.useLiveData && !s.customLocation}
                    onClick={() => s.handleCitySelect(c.id)}
                  >
                    {c.id === 'severe' ? <AlertTriangle size={13} aria-hidden="true" /> : null}
                    {c.name}
                  </button>
                ))}
                <button
                  type="button"
                  className={`seg-btn ${s.useLiveData ? 'active-teal' : ''}`}
                  aria-pressed={s.useLiveData}
                  onClick={s.handleToggleLiveForecast}
                  disabled={s.fetchingLive || s.cityId === 'severe'}
                  title="Fetch live 24h air quality from Open-Meteo API"
                >
                  {s.fetchingLive ? (
                    <RefreshCw size={13} className="spin" aria-hidden="true" />
                  ) : (
                    <Globe size={13} aria-hidden="true" />
                  )}
                  {s.useLiveData ? 'Live Open-Meteo ✓' : 'Fetch Live AQI'}
                </button>
              </div>
            </div>

            <div>
              <span className="field-label">2. Select Daily Persona</span>
              <div className="segmented" role="group" aria-label="Daily persona templates">
                {(Object.keys(PERSONA_TEMPLATES) as PersonaId[]).map((pid) => (
                  <button
                    key={pid}
                    type="button"
                    className={`seg-btn ${s.personaId === pid ? 'active' : ''}`}
                    aria-pressed={s.personaId === pid}
                    onClick={() => s.handlePersonaSelect(pid)}
                  >
                    {PERSONA_TEMPLATES[pid].name}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label htmlFor="daily-target-input" className="field-label">
                3. Daily Target (µg)
              </label>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <SlidersHorizontal size={14} aria-hidden="true" color="var(--mute)" />
                <input
                  id="daily-target-input"
                  type="number"
                  min={180}
                  max={1500}
                  step={25}
                  className="input-sm mono"
                  style={{ width: 90 }}
                  value={s.dailyTargetUg}
                  onChange={(e) => s.setDailyTargetUg(Math.max(180, Number(e.target.value) || 650))}
                />
              </div>
            </div>
          </div>

          <LocationPicker
            activeLocationName={s.activeLocationName}
            activeLat={s.activeLat}
            activeLon={s.activeLon}
            isLive={s.useLiveData}
            locating={s.locatingGps}
            locationError={s.locationError}
            recentLocations={s.recentLocations}
            onUseMyLocation={s.handleUseMyLocation}
            onSelectLocation={s.handleSelectCustomLocation}
          />
        </section>

        <section className="hero-grid" aria-label="Daily air budget summary and recommended swaps">
          <HeroBudgetCard
            liveStatusLabel={s.liveStatusLabel}
            nowPoint={nowPoint}
            displayedDose={s.displayedDose}
            displayedStatus={displayedStatus}
            swapsApplied={s.swapsApplied}
            effectiveSavingsUg={s.effectiveSavingsUg}
            effectiveSavingsPct={s.effectiveSavingsPct}
            baseCigEq={baseCigEq}
            displayedCigEq={displayedCigEq}
            topDriverBlock={topDriverBlock}
            budgetResult={s.budgetResult}
            doseBarPct={doseBarPct}
            targetMarkerPct={targetMarkerPct}
            onToggleAllSwaps={() => {
              if (s.swapsApplied) {
                s.setSwapsApplied(false);
                s.setDisabledSwapIds([]);
              } else {
                s.setDisabledSwapIds([]);
                s.setSwapsApplied(true);
              }
            }}
          />

          <SwapRecommendationsCard
            activeLocationName={s.activeLocationName}
            swapOptions={s.budgetResult.swapOptions}
            swapsApplied={s.swapsApplied}
            disabledSwapIds={s.disabledSwapIds}
            effectiveSavingsUg={s.effectiveSavingsUg}
            totalSavingsUg={s.budgetResult.savingsUg}
            onToggleSwap={s.toggleIndividualSwap}
          />
        </section>

        <section className="workspace-grid">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <HourlyCurveChart
              hourly={s.activeHourly}
              baselineBlocks={s.budgetResult.baselineBlocks}
              optimizedBlocks={s.effectiveBlocks}
              swapsApplied={s.swapsApplied}
              cleanestWindow={s.budgetResult.cleanestWindow}
              isAllDaySevere={s.budgetResult.isAllDaySevere}
              dailyBudgetTargetUg={s.budgetResult.dailyBudgetTargetUg}
              currentHour={currentHour}
            />

            <ScheduleBuilder
              blocks={s.blocks}
              computedBlocks={s.effectiveBlocks}
              swapOptions={s.budgetResult.swapOptions.filter(
                (opt) => !s.swapsApplied || !s.disabledSwapIds.includes(opt.id)
              )}
              swapsApplied={s.swapsApplied}
              onUpdateBlock={s.handleUpdateBlock}
              onAddBlock={s.handleAddBlock}
              onRemoveBlock={s.handleRemoveBlock}
              onResetBlocks={s.handleResetBlocks}
            />

            {s.personaId === 'senior' && (
              <SeniorCarePlaybook cleanestWindow={s.budgetResult.cleanestWindow} />
            )}
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <div ref={s.coachRef}>
              <VoiceCoachDrawer
                context={s.coachContext}
                geminiApiKey={s.geminiApiKey}
                onGeminiApiKeyChange={s.setGeminiApiKey}
                externalPromptTrigger={s.coachTrigger}
              />
            </div>

            <HomeAdvisorPanel
              config={s.homeConfig}
              result={s.homeResult}
              onChange={s.setHomeConfig}
            />
          </div>
        </section>

        <section ref={s.notifRef} aria-label="Opt-in AQI notifications and calendar export">
          <NotificationPanel
            cityName={s.activeLocationName}
            hourly={s.activeHourly}
            cleanestWindowLabel={s.budgetResult.cleanestWindow.label}
            prefs={s.notifPrefs}
            onChangePrefs={s.setNotifPrefs}
            onTestSlot={s.handleTestNotification}
          />
        </section>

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
            <Wind size={14} aria-hidden="true" />
            <span>Heuristic exposure estimator for schedule decisions; not medical diagnosis.</span>
          </div>
        </footer>
      </main>

      <JudgeGuideModal
        open={s.judgeModalOpen}
        onClose={() => s.setJudgeModalOpen(false)}
        onRunDemoStep={s.handleRunDemoStep}
        googleAqKey={s.googleAqKey}
        onGoogleAqKeyChange={s.setGoogleAqKey}
      />

      {s.toasts.length > 0 && (
        <div className="phone-toast-stack" role="status" aria-live="polite">
          {s.toasts.map((t) => (
            <div key={t.id} className="phone-toast">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11.5, fontWeight: 600, color: '#5eead4' }}>
                  <Bell size={13} aria-hidden="true" /> AirBudget · {t.cityName}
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
