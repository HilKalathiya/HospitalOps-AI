import { apiClient, toQuery } from './client'
import type { RiskLevel } from '../lib/format'

export interface DepartmentOccupancy {
  department_id: string
  name: string
  department_type: string
  total_beds: number
  occupied: number
  available: number
  reserved: number
  maintenance: number
  occupancy_pct: number | null
  risk_level: RiskLevel
}

export interface OccupancyGroup {
  occupied: number
  usable_beds: number
  available: number
  occupancy_pct: number | null
  risk_level: RiskLevel
}

export interface HospitalOverview {
  as_of: string
  has_data: boolean
  overall_risk: RiskLevel
  kpis: {
    active_inpatients: number
    admissions_24h: number
    emergency_admissions_24h: number
    discharges_24h: number
    icu_occupancy_pct: number | null
    icu_available_beds: number
    hospital_occupancy_pct: number | null
    available_beds: number
  }
  groups: { icu: OccupancyGroup; emergency: OccupancyGroup; wards: OccupancyGroup; hospital: OccupancyGroup }
  departments: DepartmentOccupancy[]
}

export interface DailyRow {
  date: string
  total_admissions: number
  emergency_admissions: number
  icu_admissions: number
  discharges: number
  icu_census: number
  ward_census: number
  icu_occupancy_pct: number | null
  ward_occupancy_pct: number | null
  day_of_week: number
  month: number
  is_weekend: boolean
  is_holiday: boolean
  rolling_7_day_avg: number | null
  rolling_14_day_avg: number | null
  rolling_30_day_avg: number | null
}

export interface DiagnosisRow {
  diagnosis_category: string
  admissions: number
  share_pct: number | null
}

export type OpsTarget = 'icu_census' | 'total_admissions' | 'emergency_admissions'

export interface OpsForecastPoint {
  date: string
  value: number
  lower: number
  upper: number
  occupancy_pct?: number | null
  upper_occupancy_pct?: number | null
  risk_level?: RiskLevel
}

export interface OpsForecast {
  target: OpsTarget
  units: string
  horizon_days: number
  forecast_origin: string
  generated_at: string
  model: string
  selection: {
    method: string
    backtest_mae: number
    backtest_rmse: number
    seasonal_naive_mae: number | null
    beats_seasonal_naive: boolean | null
    candidates: { model: string; mae: number; rmse: number }[]
  }
  interval: string
  history: { date: string; value: number }[]
  predictions: OpsForecastPoint[]
  capacity?: number
  summary?: {
    peak_date: string
    peak_census: number
    peak_occupancy_pct: number | null
    peak_risk_level: RiskLevel
    first_possible_breach_date: string | null
  }
}

export const analyticsApi = {
  overview: () => apiClient.get<HospitalOverview>('/analytics/overview'),
  daily: (days = 90) => apiClient.get<{ days: number; data: DailyRow[] }>(`/analytics/daily${toQuery({ days })}`),
  diagnosisMix: (days = 30) =>
    apiClient.get<{ days: number; data: DiagnosisRow[] }>(`/analytics/diagnosis-mix${toQuery({ days })}`),
  forecast: (target: OpsTarget, horizon = 7) =>
    apiClient.get<OpsForecast>(`/forecast/operational${toQuery({ target, horizon })}`),
}

export const MODEL_LABELS: Record<string, string> = {
  seasonal_naive_7: 'Seasonal naive (weekly)',
  moving_average_7: '7-day moving average',
  holt_winters_damped: 'Holt-Winters (damped)',
  sarima_101_101_7: 'SARIMA (1,0,1)(1,0,1)₇',
}
