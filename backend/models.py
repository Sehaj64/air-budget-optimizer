from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

CityId = Literal["delhi", "bengaluru", "mumbai", "severe", "custom"]
PersonaId = Literal["commuter", "runner", "senior"]
ActivityCategory = Literal[
    "sleep",
    "indoor_work",
    "commute",
    "outdoor_exercise",
    "errand",
    "home_evening",
]
ProtectionMode = Literal[
    "none",
    "n95",
    "indoors_closed",
    "indoors_open",
    "indoors_basic_purifier",
    "indoors_hepa",
]
AirDataSource = Literal["preset", "open-meteo", "google-aq", "openaq"]
PurifierTier = Literal["none", "basic", "hepa"]
RoomPresetId = Literal["bedroom", "living", "studio", "custom"]
NotificationSlotId = Literal["morning", "afternoon", "evening", "night"]


class HourlyForecastPoint(BaseModel):
    hour: int = Field(ge=0, le=23)
    label: str
    pm25: float = Field(ge=0)
    pm10: float = Field(ge=0)
    no2: float = Field(ge=0)
    o3: float = Field(ge=0)
    aqi: int = Field(ge=0, le=500)
    source: AirDataSource = "preset"


class CityPreset(BaseModel):
    id: CityId
    name: str
    regionLabel: str
    lat: float
    lon: float
    description: str
    hourly: list[HourlyForecastPoint]


class ScheduleBlock(BaseModel):
    id: str
    title: str
    category: ActivityCategory
    startHour: float = Field(ge=0, le=23.5)
    durationHours: float = Field(gt=0, le=24)
    ventilationRateM3Hr: float = Field(gt=0, le=10)
    protectionMode: ProtectionMode
    flexible: bool = True
    canSubstituteIndoor: Optional[bool] = False
    indoorSubstituteTitle: Optional[str] = None
    notes: Optional[str] = None


class AqiBand(BaseModel):
    label: str
    shortLabel: str
    tone: Literal["good", "moderate", "poor", "verypoor", "severe"]


class ComputedBlockDose(ScheduleBlock):
    avgPm25: int
    avgAqi: int
    protectionFactor: float
    doseUg: int
    aqiCategory: AqiBand


class SwapOption(BaseModel):
    id: str
    activityId: str
    activityTitle: str
    swapType: Literal["reschedule", "mask", "indoor_substitute", "ventilation_purifier"]
    suggestedStartHour: float
    suggestedProtectionMode: ProtectionMode
    suggestedTitle: Optional[str] = None
    baselineDoseUg: int
    optimizedDoseUg: int
    estimatedSavingsUg: int
    plainReason: str


class CleanestWindow(BaseModel):
    startHour: float
    endHour: float
    avgPm25: int
    avgAqi: int
    label: str


class PeakHourInfo(BaseModel):
    hour: int
    pm25: int
    aqi: int
    label: str


class DailyBudgetResult(BaseModel):
    baselineBlocks: list[ComputedBlockDose]
    optimizedBlocks: list[ComputedBlockDose]
    baselineDoseUg: int
    optimizedDoseUg: int
    savingsUg: int
    savingsPercent: int
    dailyBudgetTargetUg: int
    baselineStatus: Literal["within", "near", "over"]
    optimizedStatus: Literal["within", "near", "over"]
    cleanestWindow: CleanestWindow
    isAllDaySevere: bool
    peakHour: PeakHourInfo
    swapOptions: list[SwapOption]


class EvaluateRequest(BaseModel):
    blocks: list[ScheduleBlock]
    hourly: list[HourlyForecastPoint] = Field(min_length=1)
    dailyBudgetTargetUg: int = Field(default=650, ge=100, le=2000)


class HomeAdvisorConfig(BaseModel):
    roomPreset: RoomPresetId = "bedroom"
    areaSqFt: float = Field(default=120, ge=40, le=5000)
    ceilingFt: float = Field(default=9.5, ge=7, le=20)
    purifierTier: PurifierTier = "hepa"
    customCadrM3Hr: Optional[float] = Field(default=None, ge=0, le=1500)


class HomeAdvisorRequest(BaseModel):
    config: HomeAdvisorConfig
    hourly: list[HourlyForecastPoint] = Field(min_length=1)


class HomeAdvisorResult(BaseModel):
    roomVolumeM3: int
    cadrM3Hr: float
    achPurifier: float
    safestVentWindow: CleanestWindow
    baselineIndoorEveningPm25: int
    optimizedIndoorEveningPm25: int
    recommendedPurifierHours: int
    recommendedModeSchedule: str
    minutesToHalveIndoorPm25: Optional[int]
    actionChecklist: list[str]


class NotificationSlot(BaseModel):
    id: NotificationSlotId
    label: str
    time24: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    enabled: bool


class IcsExportRequest(BaseModel):
    cityName: str = Field(min_length=1, max_length=120)
    slots: list[NotificationSlot]
    hourly: list[HourlyForecastPoint] = Field(min_length=1)
    cleanestWindowLabel: str = Field(max_length=120)


class CoachContextSwap(BaseModel):
    activityId: str
    activityTitle: str
    suggestedHourLabel: str
    maskAction: str
    estimatedSavingsUg: int
    plainReason: str


class CoachContextPayload(BaseModel):
    cityName: str
    personaName: str
    baselineDoseUg: int
    optimizedDoseUg: int
    savingsUg: int
    savingsPercent: int
    dailyBudgetTargetUg: int
    isAllDaySevere: bool
    cleanestWindow: CleanestWindow
    peakHour: PeakHourInfo
    homeVentWindowLabel: str
    purifierSummary: str
    swapOptions: list[CoachContextSwap]


class CoachRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    context: CoachContextPayload
    geminiApiKey: Optional[str] = Field(default=None, max_length=256)


class HighlightedSwap(BaseModel):
    activityId: str
    suggestedHour: float
    maskAction: str
    estimatedSavingsUg: int
    plainReason: str


class CoachStructuredResponse(BaseModel):
    language: Literal["en", "hi", "hinglish"]
    spokenReply: str
    summaryPoints: list[str]
    highlightedSwaps: list[HighlightedSwap]
    groundedNumbersCited: list[str]
    source: Literal["gemini", "deterministic-grounded"]
