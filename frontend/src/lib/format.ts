export type RiskLevel = 'LOW' | 'MODERATE' | 'HIGH' | 'CRITICAL' | 'UNKNOWN'

export const RISK_ORDER: RiskLevel[] = ['LOW', 'MODERATE', 'HIGH', 'CRITICAL']

/** Same bands as the backend (app/services/analytics.py). */
export function riskFromPct(pct: number | null | undefined): RiskLevel {
  if (pct === null || pct === undefined || Number.isNaN(pct)) return 'UNKNOWN'
  if (pct >= 95) return 'CRITICAL'
  if (pct >= 85) return 'HIGH'
  if (pct >= 75) return 'MODERATE'
  return 'LOW'
}

export const riskColor: Record<RiskLevel, string> = {
  LOW: 'text-risk-low',
  MODERATE: 'text-risk-moderate',
  HIGH: 'text-risk-high',
  CRITICAL: 'text-risk-critical',
  UNKNOWN: 'text-fg-3',
}

export const riskBg: Record<RiskLevel, string> = {
  LOW: 'bg-risk-low',
  MODERATE: 'bg-risk-moderate',
  HIGH: 'bg-risk-high',
  CRITICAL: 'bg-risk-critical',
  UNKNOWN: 'bg-fg-3',
}

export const riskHex: Record<RiskLevel, string> = {
  LOW: '#16a34a',
  MODERATE: '#ca8a04',
  HIGH: '#ea580c',
  CRITICAL: '#dc2626',
  UNKNOWN: '#94a3b8',
}

export const fmt = {
  int: (n: number | null | undefined) => (n === null || n === undefined ? '—' : Math.round(n).toLocaleString('en-IN')),
  dec: (n: number | null | undefined, d = 1) =>
    n === null || n === undefined ? '—' : n.toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d }),
  pct: (n: number | null | undefined, d = 0) => (n === null || n === undefined ? '—' : `${n.toFixed(d)}%`),
  day: (iso: string) => new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }),
  weekday: (iso: string) => new Date(iso).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric' }),
  dateTime: (iso: string) =>
    new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }),
  ago: (iso: string) => {
    const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
    if (s < 60) return 'just now'
    if (s < 3600) return `${Math.floor(s / 60)} min ago`
    if (s < 86400) return `${Math.floor(s / 3600)} h ago`
    return `${Math.floor(s / 86400)} d ago`
  },
  title: (s: string) =>
    s
      .toLowerCase()
      .replace(/_/g, ' ')
      .replace(/\b\w/g, (c) => c.toUpperCase())
      .replace(/\b(Sop|Icu|Er|Ai)\b/g, (w) => w.toUpperCase()),
}
