export type CityId = 'delhi' | 'bengaluru' | 'mumbai' | 'severe' | 'custom';

export type PersonaId = 'commuter' | 'runner' | 'senior';

export type ActivityCategory =
  | 'sleep'
  | 'indoor_work'
  | 'commute'
  | 'outdoor_exercise'
  | 'errand'
  | 'home_evening';

export type ProtectionMode =
  | 'none'
  | 'n95'
  | 'indoors_closed'
  | 'indoors_open'
  | 'indoors_basic_purifier'
  | 'indoors_hepa';

export type AirDataSource = 'preset' | 'open-meteo' | 'google-aq' | 'openaq';

export interface HourlyForecastPoint {
  /** 0 through 23 */
  hour: number;
  label: string;
  pm25: number;
  pm10: number;
  no2: number;
  o3: number;
  aqi: number;
  source: AirDataSource;
}

export interface CityPreset {
  id: CityId;
  name: string;
  regionLabel: string;
  lat: number;
  lon: number;
  description: string;
  hourly: HourlyForecastPoint[];
}

export interface ScheduleBlock {
  id: string;
  title: string;
  category: ActivityCategory;
  /** 0 - 23.5 in 0.5 hr increments */
  startHour: number;
  durationHours: number;
  ventilationRateM3Hr: number;
  protectionMode: ProtectionMode;
  flexible: boolean;
  canSubstituteIndoor?: boolean;
  indoorSubstituteTitle?: string;
  notes?: string;
}

export interface ComputedBlockDose extends ScheduleBlock {
  avgPm25: number;
  avgAqi: number;
  protectionFactor: number;
  doseUg: number;
  aqiCategory: AqiBand;
}

export interface AqiBand {
  label: string;
  shortLabel: string;
  tone: 'good' | 'moderate' | 'poor' | 'verypoor' | 'severe';
}

export interface SwapOption {
  id: string;
  activityId: string;
  activityTitle: string;
  swapType: 'reschedule' | 'mask' | 'indoor_substitute' | 'ventilation_purifier';
  suggestedStartHour: number;
  suggestedProtectionMode: ProtectionMode;
  suggestedTitle?: string;
  baselineDoseUg: number;
  optimizedDoseUg: number;
  estimatedSavingsUg: number;
  plainReason: string;
}

export interface CleanestWindow {
  startHour: number;
  endHour: number;
  avgPm25: number;
  avgAqi: number;
  label: string;
}

export interface DailyBudgetResult {
  baselineBlocks: ComputedBlockDose[];
  optimizedBlocks: ComputedBlockDose[];
  baselineDoseUg: number;
  optimizedDoseUg: number;
  savingsUg: number;
  savingsPercent: number;
  dailyBudgetTargetUg: number;
  baselineStatus: 'within' | 'near' | 'over';
  optimizedStatus: 'within' | 'near' | 'over';
  cleanestWindow: CleanestWindow;
  isAllDaySevere: boolean;
  peakHour: { hour: number; pm25: number; aqi: number; label: string };
  swapOptions: SwapOption[];
}

export type RoomPresetId = 'bedroom' | 'living' | 'studio' | 'custom';
export type PurifierTier = 'none' | 'basic' | 'hepa';

export interface HomeAdvisorConfig {
  roomPreset: RoomPresetId;
  areaSqFt: number;
  ceilingFt: number;
  purifierTier: PurifierTier;
  /** Custom CADR in m³/hr when purifierTier !== 'none' */
  customCadrM3Hr?: number;
}

export interface HomeAdvisorResult {
  roomVolumeM3: number;
  cadrM3Hr: number;
  achPurifier: number;
  safestVentWindow: CleanestWindow;
  baselineIndoorEveningPm25: number;
  optimizedIndoorEveningPm25: number;
  recommendedPurifierHours: number;
  recommendedModeSchedule: string;
  minutesToHalveIndoorPm25: number | null;
  actionChecklist: string[];
}

export type NotificationSlotId = 'morning' | 'afternoon' | 'evening' | 'night';

export interface NotificationSlot {
  id: NotificationSlotId;
  label: string;
  /** HH:MM 24h string, e.g. "07:00", "13:30", "18:00", "22:00" */
  time24: string;
  enabled: boolean;
}

export interface NotificationPreferences {
  masterEnabled: boolean;
  slots: NotificationSlot[];
}

export interface GeneratedNotificationMessage {
  slotId: NotificationSlotId;
  slotLabel: string;
  timeDisplay: string;
  hour: number;
  aqi: number;
  aqiCategory: string;
  pm25: number;
  headline: string;
  body: string;
}

export interface CoachContextPayload {
  cityName: string;
  personaName: string;
  baselineDoseUg: number;
  optimizedDoseUg: number;
  savingsUg: number;
  savingsPercent: number;
  dailyBudgetTargetUg: number;
  isAllDaySevere: boolean;
  cleanestWindow: CleanestWindow;
  peakHour: { hour: number; pm25: number; aqi: number; label: string };
  homeVentWindowLabel: string;
  purifierSummary: string;
  swapOptions: Array<{
    activityId: string;
    activityTitle: string;
    suggestedHourLabel: string;
    maskAction: string;
    estimatedSavingsUg: number;
    plainReason: string;
  }>;
}

export interface CoachStructuredResponse {
  language: 'en' | 'hi' | 'hinglish';
  spokenReply: string;
  summaryPoints: string[];
  highlightedSwaps: Array<{
    activityId: string;
    suggestedHour: number;
    maskAction: string;
    estimatedSavingsUg: number;
    plainReason: string;
  }>;
  groundedNumbersCited: string[];
  source: 'gemini' | 'deterministic-grounded';
}

