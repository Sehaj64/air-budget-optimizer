import type {
  CityPreset,
  HourlyForecastPoint,
  PersonaId,
  ScheduleBlock,
} from '../types/airBudget';
import { formatHourLabel, pm25ToIndianAqi } from '../engine/doseEngine';

function buildHourly(pmValues: number[], no2Base: number, o3Base: number): HourlyForecastPoint[] {
  return pmValues.map((pm25, hour) => ({
    hour,
    label: formatHourLabel(hour),
    pm25: Number(pm25.toFixed(1)),
    pm10: Math.round(pm25 * 1.48),
    no2: Math.round(no2Base + ((hour >= 8 && hour <= 10) || (hour >= 18 && hour <= 21) ? 22 : 0)),
    o3: Math.round(o3Base + (hour >= 12 && hour <= 16 ? 26 : 0)),
    aqi: pm25ToIndianAqi(pm25),
    source: 'preset',
  }));
}

const DELHI_PM25 = [
  215, 210, 205, 200, 205, 215,
  225, 225, 220, 220, 190, 160,
  125, 95, 95, 115, 155, 220,
  210, 225, 235, 240, 230, 220,
];

const BENGALURU_PM25 = [
  58, 54, 50, 48, 49, 55,
  68, 86, 98, 92, 76, 62,
  50, 44, 42, 48, 60, 78,
  92, 96, 88, 76, 68, 62,
];

const MUMBAI_PM25 = [
  88, 84, 80, 78, 82, 92,
  112, 128, 134, 118, 96, 78,
  64, 58, 56, 62, 78, 102,
  124, 136, 132, 118, 104, 94,
];

const SEVERE_PM25 = [
  315, 310, 305, 300, 308, 320,
  340, 355, 365, 350, 325, 295,
  275, 265, 268, 282, 305, 335,
  350, 360, 355, 345, 330, 320,
];

export const CITY_PRESETS: CityPreset[] = [
  {
    id: 'delhi',
    name: 'Delhi NCR',
    regionLabel: 'North India · Winter Inversion',
    lat: 28.6139,
    lon: 77.209,
    description:
      'Reference winter urban day: 9 AM commute peak (220 µg/m³), 1:30 PM clean window (95 µg/m³), 6 PM inversion buildup (210 µg/m³).',
    hourly: buildHourly(DELHI_PM25, 42, 28),
  },
  {
    id: 'bengaluru',
    name: 'Bengaluru',
    regionLabel: 'South India · Corridor Traffic',
    lat: 12.9716,
    lon: 77.5946,
    description:
      'Moderate urban traffic profile with clean afternoon dispersion (42–44 µg/m³) and rush-hour spikes.',
    hourly: buildHourly(BENGALURU_PM25, 34, 36),
  },
  {
    id: 'mumbai',
    name: 'Mumbai',
    regionLabel: 'West Coast · Sea Breeze Cycle',
    lat: 19.076,
    lon: 72.8777,
    description:
      'Midday sea breeze clears PM2.5 to ~56 µg/m³ before evening land-breeze trapping.',
    hourly: buildHourly(MUMBAI_PM25, 38, 34),
  },
  {
    id: 'severe',
    name: 'Severe Smog Day',
    regionLabel: 'Edge Case · PM2.5 > 250 All Day',
    lat: 28.6692,
    lon: 77.4538,
    description:
      'All-day severe smog episode where every hour exceeds 250 µg/m³—triggers indoor substitution instead of outdoor rescheduling.',
    hourly: buildHourly(SEVERE_PM25, 68, 24),
  },
];

export interface PersonaTemplate {
  id: PersonaId;
  name: string;
  tagline: string;
  dailyBudgetTargetUg: number;
  blocks: ScheduleBlock[];
}

export const PERSONA_TEMPLATES: Record<PersonaId, PersonaTemplate> = {
  commuter: {
    id: 'commuter',
    name: 'Two-Wheeler Commuter',
    tagline: 'Open-road rush-hour ride + evening workout',
    dailyBudgetTargetUg: 650,
    blocks: [
      {
        id: 'commute',
        title: 'Morning commute',
        category: 'commute',
        startHour: 9,
        durationHours: 0.75,
        ventilationRateM3Hr: 1.3,
        protectionMode: 'none',
        flexible: true,
        notes: 'Two-wheeler ride on arterial road (9 AM rush vs 10 AM + N95).',
      },
      {
        id: 'office',
        title: 'Office indoors (8 hr)',
        category: 'indoor_work',
        startHour: 10,
        durationHours: 8,
        ventilationRateM3Hr: 0.56,
        protectionMode: 'indoors_closed',
        flexible: false,
        notes: 'Fixed office hours inside closed AC/filtered workspace.',
      },
      {
        id: 'run',
        title: 'Outdoor run (45 min)',
        category: 'outdoor_exercise',
        startHour: 18,
        durationHours: 0.75,
        ventilationRateM3Hr: 2.8,
        protectionMode: 'none',
        flexible: true,
        canSubstituteIndoor: true,
        indoorSubstituteTitle: 'Indoor bodyweight & mobility (45 min)',
        notes: 'High breathing rate (2.8 m³/hr) makes peak-hour timing critical.',
      },
      {
        id: 'home',
        title: 'Home evening & sleep',
        category: 'home_evening',
        startHour: 19,
        durationHours: 12,
        ventilationRateM3Hr: 0.4,
        protectionMode: 'indoors_closed',
        flexible: true,
        notes: '7 PM window venting vs 2 PM midday flush + HEPA sleep mode.',
      },
    ],
  },
  runner: {
    id: 'runner',
    name: 'Morning Runner',
    tagline: 'High-ventilation endurance training + errands',
    dailyBudgetTargetUg: 550,
    blocks: [
      {
        id: 'morning-run',
        title: 'Morning tempo run (60 min)',
        category: 'outdoor_exercise',
        startHour: 6.5,
        durationHours: 1.0,
        ventilationRateM3Hr: 2.8,
        protectionMode: 'none',
        flexible: true,
        canSubstituteIndoor: true,
        indoorSubstituteTitle: 'Indoor treadmill / indoor cardio (45 min)',
        notes: 'Early morning inversion traps cold smog near ground level.',
      },
      {
        id: 'wfh',
        title: 'Remote work indoors (8 hr)',
        category: 'indoor_work',
        startHour: 9,
        durationHours: 8,
        ventilationRateM3Hr: 0.45,
        protectionMode: 'indoors_closed',
        flexible: false,
      },
      {
        id: 'errand',
        title: 'Evening market walk (45 min)',
        category: 'errand',
        startHour: 19,
        durationHours: 0.75,
        ventilationRateM3Hr: 1.15,
        protectionMode: 'none',
        flexible: true,
        canSubstituteIndoor: false,
      },
      {
        id: 'sleep',
        title: 'Home night & sleep (10 hr)',
        category: 'sleep',
        startHour: 21,
        durationHours: 10,
        ventilationRateM3Hr: 0.4,
        protectionMode: 'indoors_closed',
        flexible: true,
      },
    ],
  },
  senior: {
    id: 'senior',
    name: 'Senior Parent with Asthma',
    tagline: 'Stricter airway budget + indoor air sensitivity',
    dailyBudgetTargetUg: 380,
    blocks: [
      {
        id: 'morning-tea',
        title: 'Morning balcony & garden walk (45 min)',
        category: 'errand',
        startHour: 7,
        durationHours: 0.75,
        ventilationRateM3Hr: 1.0,
        protectionMode: 'none',
        flexible: true,
        canSubstituteIndoor: true,
        indoorSubstituteTitle: 'Indoor hallway stretching & pranayama',
        notes: '7 AM winter inversion traps cold smog; move to midday sunshine or indoor pranayama.',
      },
      {
        id: 'day-home',
        title: 'Daytime indoors (9 hr)',
        category: 'indoor_work',
        startHour: 9,
        durationHours: 9,
        ventilationRateM3Hr: 0.4,
        protectionMode: 'indoors_open',
        flexible: true,
        notes: 'Keeping windows open all day increases indoor PM2.5 infiltration.',
      },
      {
        id: 'clinic',
        title: 'Afternoon/evening clinic or temple visit (45 min)',
        category: 'errand',
        startHour: 18,
        durationHours: 0.75,
        ventilationRateM3Hr: 1.0,
        protectionMode: 'none',
        flexible: true,
        canSubstituteIndoor: false,
        notes: 'Flexible errand — shift from 6 PM peak to midday clean window for easier breathing.',
      },
      {
        id: 'night-rest',
        title: 'Evening & night sleep (11 hr)',
        category: 'sleep',
        startHour: 20,
        durationHours: 11,
        ventilationRateM3Hr: 0.38,
        protectionMode: 'indoors_closed',
        flexible: true,
      },
    ],
  },
};

