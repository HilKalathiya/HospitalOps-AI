import { apiClient } from './client'

export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type RecStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'MODIFIED'

export interface Finding {
  type: 'OCCUPANCY' | 'ADMISSION_TREND' | 'FORECAST_BREACH'
  department_id: string
  department_name: string
  severity: Severity
  value: number
  message: string
}

export interface ComparisonMetric {
  metric_name: string
  unit: string
  simulation_value: number
  optimized_value: number
  improvement_pct: number | null
  notes: string
}

export interface Recommendation {
  recommendation_id: string
  status: RecStatus
  agent_id: string
  trigger: 'manual' | 'scheduled'
  department_id: string
  department_name: string
  severity: Severity
  title: string
  summary: string
  findings: Finding[]
  reasoning: string[]
  tools_used: string[]
  assumption: string
  actions: string[]
  evidence: {
    forecast: { model: string; capacity: number; current: number; point: number[]; upper: number[]; backtest_mae: number } | null
    simulation: {
      simulation_id: string
      peak_occupancy_pct: number
      first_breach_date: string | null
      days_in_shortage: number
      unmet_admissions: number
      peak_bed_deficit: number
    }
    optimization: { run_id: string; status: string; surge_beds_activated: number; metrics: ComparisonMetric[] }
  }
  decision: {
    decision: Exclude<RecStatus, 'PENDING'>
    reason: string
    by_name: string
    at: string
    modified_actions: string[] | null
  } | null
  created_at: string
}

export interface AuditEntry {
  audit_id: string
  action: string
  actor_id: string
  timestamp: string
  details: { reason: string; decided_by: string; human_decision: string; agent_id: string; modified_actions: string[] | null }
}

export interface Alert {
  alert_id: string
  alert_type: string
  severity: Severity
  title: string
  message: string
  department_id: string | null
  status: 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED' | 'DISMISSED'
  triggered_at: string
  metadata: { recommendation_id?: string }
}

export interface ScanResult {
  as_of: string
  overall_risk: string
  findings: Finding[]
  focus_department: string | null
}

export interface RunResult {
  status: 'created' | 'existing' | 'no_findings'
  recommendation?: Recommendation
}

const q = (status?: string) => (status ? `?status=${encodeURIComponent(status)}` : '')

export const approvalsApi = {
  scan: () => apiClient.get<ScanResult>('/monitoring/findings'),
  run: (departmentId?: string) =>
    apiClient.post<RunResult>(`/investigations/run${departmentId ? `?department_id=${encodeURIComponent(departmentId)}` : ''}`),
  list: (status?: RecStatus) => apiClient.get<Recommendation[]>(`/recommendations${q(status)}`),
  get: (id: string) => apiClient.get<Recommendation>(`/recommendations/${encodeURIComponent(id)}`),
  decide: (id: string, body: { decision: Exclude<RecStatus, 'PENDING'>; reason: string; modified_actions?: string[] }) =>
    apiClient.post<Recommendation>(`/recommendations/${encodeURIComponent(id)}/decision`, body),
  audit: (id: string) => apiClient.get<AuditEntry[]>(`/recommendations/${encodeURIComponent(id)}/audit`),
  alerts: (status?: Alert['status']) => apiClient.get<Alert[]>(`/alerts${q(status)}`),
  acknowledge: (id: string) => apiClient.post<Alert>(`/alerts/${encodeURIComponent(id)}/acknowledge`),
}

/** Backend severities use MEDIUM; the UI risk scale calls it MODERATE. */
export const severityLevel = (s: Severity) => (s === 'MEDIUM' ? 'MODERATE' : s)
