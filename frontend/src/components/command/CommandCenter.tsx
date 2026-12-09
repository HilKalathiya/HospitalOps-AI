import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bot, CheckCircle2, ClipboardCheck, FlaskConical, Radar, Sparkles, XCircle } from 'lucide-react'
import { approvalsApi, severityLevel, type Recommendation } from '../../api/approvals'
import type { HospitalOverview } from '../../api/analytics'
import { useAuth } from '../../context/AuthContext'
import { useAsync } from '../../lib/useAsync'
import { useOnAlertsChanged } from '../../lib/liveFeed'
import { fmt } from '../../lib/format'
import { cn } from '../../lib/utils'
import { Badge, Button, Card, RiskBadge, Skeleton } from '../../ui/primitives'

function QuickDecision({ rec, onDone }: { rec: Recommendation; onDone: () => void }) {
  const [mode, setMode] = useState<'APPROVED' | 'REJECTED' | null>(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string>()

  async function submit() {
    if (!mode) return
    setBusy(true)
    setError(undefined)
    try {
      await approvalsApi.decide(rec.recommendation_id, { decision: mode, reason })
      window.dispatchEvent(new Event('hospitalops:alerts-changed'))
      onDone()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  if (!mode)
    return (
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="success" icon={<CheckCircle2 className="h-4 w-4" />} onClick={() => setMode('APPROVED')}>Approve</Button>
        <Button size="sm" variant="danger" icon={<XCircle className="h-4 w-4" />} onClick={() => setMode('REJECTED')}>Reject</Button>
        <Link to={`/approvals?id=${rec.recommendation_id}`} className="inline-flex h-8 items-center px-2 text-[13px] text-fg-2 hover:text-fg">Review or modify →</Link>
      </div>
    )
  return (
    <div className="space-y-2">
      <input
        className="input h-9"
        autoFocus
        placeholder={mode === 'APPROVED' ? 'Reason, e.g. agreed at bed huddle' : 'Reason, e.g. discharges will free beds'}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
      {error && <p className="text-[12px] text-risk-critical">{error}</p>}
      <div className="flex gap-2">
        <Button size="sm" variant={mode === 'APPROVED' ? 'success' : 'danger'} loading={busy} disabled={reason.trim().length < 3} onClick={submit}>
          Record {mode === 'APPROVED' ? 'approval' : 'rejection'}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setMode(null)}>Cancel</Button>
      </div>
    </div>
  )
}

/** Milestone 7: situation report, the reasons behind it, and the decision waiting for a person. */
export function CommandCenter({ overview }: { overview: HospitalOverview }) {
  const { hasPermission } = useAuth()
  const navigate = useNavigate()
  const canDecide = hasPermission('alerts.manage')
  const scan = useAsync(() => approvalsApi.scan(), [], 120_000)
  const pending = useAsync(() => approvalsApi.list('PENDING'), [], 60_000)
  useOnAlertsChanged(pending.reload)
  const [running, setRunning] = useState(false)
  const [note, setNote] = useState<string>()

  const pressured = overview.departments.filter((d) => d.risk_level === 'HIGH' || d.risk_level === 'CRITICAL')
  const focusId = scan.data?.focus_department ?? pressured[0]?.department_id
  const focus = overview.departments.find((d) => d.department_id === focusId)
  const rec = pending.data?.[0]

  const headline =
    pressured.length === 0
      ? `All departments are below 85% occupancy. The hospital is ${fmt.pct(overview.kpis.hospital_occupancy_pct)} full.`
      : `${pressured.length} department${pressured.length === 1 ? ' is' : 's are'} at 85% or more: ${pressured.map((d) => `${d.name} ${fmt.pct(d.occupancy_pct)}`).join(', ')}.`

  async function investigate() {
    setRunning(true)
    setNote(undefined)
    try {
      const r = await approvalsApi.run()
      if (r.status === 'no_findings') setNote('Nothing above the monitor thresholds; no recommendation created.')
      pending.reload()
      window.dispatchEvent(new Event('hospitalops:alerts-changed'))
    } catch (e) {
      setNote(e instanceof Error ? e.message : String(e))
    } finally {
      setRunning(false)
    }
  }

  return (
    <Card className="mb-4 overflow-hidden">
      <div className="grid lg:grid-cols-[1.25fr_1fr]">
        <div className="space-y-4 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="label flex items-center gap-1.5"><Radar className="h-3.5 w-3.5" /> Situation report</span>
            <RiskBadge level={overview.overall_risk} />
            <span className="text-[12px] text-fg-3">as of {fmt.ago(overview.as_of)}</span>
          </div>
          <p className="text-[15px] font-medium leading-relaxed text-fg">{headline}</p>
          <div>
            <div className="label mb-1.5">Why the monitor is concerned</div>
            {scan.error ? (
              <p className="text-[12.5px] text-fg-3">Monitor scan unavailable.</p>
            ) : !scan.data ? (
              <Skeleton className="h-20" />
            ) : scan.data.findings.length === 0 ? (
              <p className="text-[13px] text-fg-3">No occupancy, trend or forecast rule is triggered.</p>
            ) : (
              <ul className="space-y-1.5 text-[13px]">
                {scan.data.findings.slice(0, 4).map((f, i) => (
                  <li key={i} className="flex gap-2">
                    <span className={cn('mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full', f.severity === 'CRITICAL' ? 'bg-risk-critical' : f.severity === 'HIGH' ? 'bg-risk-high' : 'bg-risk-moderate')} />
                    <span className="text-fg-2">{f.message}</span>
                  </li>
                ))}
                {scan.data.findings.length > 4 && <li className="pl-3.5 text-[12px] text-fg-3">+{scan.data.findings.length - 4} more on the Approvals page</li>}
              </ul>
            )}
          </div>
          {focus && (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" icon={<Bot className="h-4 w-4" />} onClick={() => navigate(`/copilot?q=${encodeURIComponent(`Why is ${focus.name} under pressure right now?`)}`)}>
                Why {focus.name}?
              </Button>
              <Button size="sm" icon={<FlaskConical className="h-4 w-4" />} onClick={() => navigate(`/scenarios?dept=${focus.department_id}&surge=20`)}>
                What if +20% admissions?
              </Button>
              {canDecide && !rec && (
                <Button size="sm" variant="primary" loading={running} icon={<Sparkles className="h-4 w-4" />} onClick={investigate}>
                  Investigate now
                </Button>
              )}
            </div>
          )}
          {note && <p className="text-[12.5px] text-fg-3">{note}</p>}
        </div>

        <div className="border-t border-line bg-surface-2/40 p-5 lg:border-l lg:border-t-0">
          <div className="label mb-2 flex items-center gap-1.5"><ClipboardCheck className="h-3.5 w-3.5" /> Waiting for a decision</div>
          {pending.error ? (
            <p className="text-[12.5px] text-fg-3">Recommendations need the alerts.read permission.</p>
          ) : !pending.data ? (
            <Skeleton className="h-32" />
          ) : !rec ? (
            <div className="flex h-[calc(100%-2rem)] min-h-[140px] flex-col items-center justify-center gap-2 text-center">
              <CheckCircle2 className="h-8 w-8 text-risk-low" />
              <div className="text-[14px] font-medium text-fg">Nothing waiting</div>
              <p className="max-w-[260px] text-[12.5px] text-fg-3">{canDecide ? 'Use Investigate now to have the agent check the riskiest department.' : 'No plan needs a decision.'}</p>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <RiskBadge level={severityLevel(rec.severity)} />
                <span className="text-[12px] text-fg-3">{fmt.ago(rec.created_at)}</span>
                {pending.data.length > 1 && <Badge>{pending.data.length - 1} more pending</Badge>}
              </div>
              <div className="text-[14px] font-semibold text-fg">{rec.title}</div>
              <p className="text-[12.5px] leading-relaxed text-fg-2">{rec.summary}</p>
              <ul className="space-y-1 text-[12.5px] text-fg">
                {rec.actions.slice(0, 2).map((a, i) => (
                  <li key={i} className="flex gap-2"><span className="text-brand">{i + 1}.</span>{a}</li>
                ))}
              </ul>
              {canDecide ? (
                <QuickDecision key={rec.recommendation_id} rec={rec} onDone={pending.reload} />
              ) : (
                <Link to={`/approvals?id=${rec.recommendation_id}`} className="text-[13px] text-brand">View details →</Link>
              )}
            </div>
          )}
        </div>
      </div>
    </Card>
  )
}
