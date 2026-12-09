import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BellRing, CheckCircle2, ClipboardCheck, History, Pencil, Radar, Search, Sparkles, XCircle } from 'lucide-react'
import { approvalsApi, severityLevel, type Alert, type RecStatus, type Recommendation } from '../api/approvals'
import { useAuth } from '../context/AuthContext'
import { useAsync } from '../lib/useAsync'
import { useOnAlertsChanged } from '../lib/liveFeed'
import { fmt } from '../lib/format'
import { cn } from '../lib/utils'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, PageHeader, RiskBadge, Segmented, Skeleton } from '../ui/primitives'

type Tab = 'PENDING' | 'DECIDED'

const STATUS_TONE: Record<RecStatus, 'brand' | 'low' | 'critical' | 'violet'> = {
  PENDING: 'brand',
  APPROVED: 'low',
  REJECTED: 'critical',
  MODIFIED: 'violet',
}

/** Bold the step's lead-in ("Forecast (model, MAE): ...") so the chain reads at a glance. */
function StepText({ text }: { text: string }) {
  const i = text.indexOf(': ')
  if (i < 0 || i > 120) return <>{text}</>
  return (
    <>
      <span className="font-semibold text-fg">{text.slice(0, i)}:</span> {text.slice(i + 2)}
    </>
  )
}

function errText(e: unknown) {
  return e instanceof Error ? e.message : String(e)
}

function DecisionForm({ rec, onDone }: { rec: Recommendation; onDone: () => void }) {
  const [mode, setMode] = useState<'APPROVED' | 'REJECTED' | 'MODIFIED' | null>(null)
  const [reason, setReason] = useState('')
  const [actions, setActions] = useState(rec.actions.join('\n'))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string>()

  async function submit() {
    if (!mode) return
    setBusy(true)
    setError(undefined)
    try {
      await approvalsApi.decide(rec.recommendation_id, {
        decision: mode,
        reason,
        modified_actions: mode === 'MODIFIED' ? actions.split('\n').map((a) => a.trim()).filter(Boolean) : undefined,
      })
      onDone()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-3 border-t border-line p-5">
      <div className="label">Your decision</div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant={mode === 'APPROVED' ? 'success' : 'secondary'} icon={<CheckCircle2 className="h-4 w-4" />} onClick={() => setMode('APPROVED')}>
          Approve
        </Button>
        <Button size="sm" variant={mode === 'MODIFIED' ? 'primary' : 'secondary'} icon={<Pencil className="h-4 w-4" />} onClick={() => setMode('MODIFIED')}>
          Modify
        </Button>
        <Button size="sm" variant={mode === 'REJECTED' ? 'danger' : 'secondary'} icon={<XCircle className="h-4 w-4" />} onClick={() => setMode('REJECTED')}>
          Reject
        </Button>
      </div>
      {mode && (
        <>
          {mode === 'MODIFIED' && (
            <Field label="Actions you will actually take" hint="One per line">
              <textarea className="input min-h-[110px] py-2" value={actions} onChange={(e) => setActions(e.target.value)} />
            </Field>
          )}
          <Field label="Reason" hint="Saved to the audit log with your name">
            <textarea
              className="input min-h-[70px] py-2"
              placeholder={mode === 'REJECTED' ? 'e.g. Discharges planned this afternoon free 6 beds' : 'e.g. Agreed at the 9 am bed huddle'}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </Field>
          {error && <p className="text-[12.5px] text-risk-critical">{error}</p>}
          <Button variant="primary" loading={busy} disabled={reason.trim().length < 3} onClick={submit}>
            Record {mode.toLowerCase()} decision
          </Button>
        </>
      )}
    </div>
  )
}

function AuditTrail({ id }: { id: string }) {
  const audit = useAsync(() => approvalsApi.audit(id), [id])
  if (audit.error) return <p className="px-5 pb-5 text-[12.5px] text-fg-3">Audit log needs the audit.read permission.</p>
  if (!audit.data?.length) return null
  return (
    <div className="border-t border-line p-5">
      <div className="label mb-2 flex items-center gap-1.5"><History className="h-3.5 w-3.5" /> Audit log</div>
      <ul className="space-y-2 text-[12.5px]">
        {audit.data.map((a) => (
          <li key={a.audit_id} className="rounded-lg border border-line bg-surface-2/60 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-fg-2">{a.audit_id}</span>
              <Badge>{fmt.title(a.action)}</Badge>
              <span className="text-fg-3">{fmt.dateTime(a.timestamp + (a.timestamp.endsWith('Z') || a.timestamp.includes('+') ? '' : 'Z'))}</span>
            </div>
            <div className="mt-1 text-fg-2">
              {a.details.decided_by}: “{a.details.reason}”. Agent: <span className="font-mono">{a.details.agent_id}</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

function RecommendationDetail({ rec, canDecide, onChanged }: { rec: Recommendation; canDecide: boolean; onChanged: () => void }) {
  const ev = rec.evidence
  const opt = ev.optimization
  return (
    <Card className="overflow-hidden">
      <div className="space-y-3 p-5">
        <div className="flex flex-wrap items-center gap-2">
          <RiskBadge level={severityLevel(rec.severity)} />
          <Badge tone={STATUS_TONE[rec.status]}>{fmt.title(rec.status)}</Badge>
          <span className="font-mono text-[12px] text-fg-3">{rec.recommendation_id}</span>
          <span className="text-[12px] text-fg-3">
            {rec.trigger === 'scheduled' ? 'Raised by the background monitor' : 'Run on request'} · {fmt.ago(rec.created_at)}
          </span>
        </div>
        <h2 className="text-lg font-semibold text-fg">{rec.title}</h2>
        <p className="text-[13.5px] leading-relaxed text-fg-2">{rec.summary}</p>
      </div>

      <div className="grid gap-px border-t border-line bg-line sm:grid-cols-4">
        {[
          ['Peak occupancy', fmt.pct(ev.simulation.peak_occupancy_pct)],
          ['First full', ev.simulation.first_breach_date ? fmt.day(ev.simulation.first_breach_date) : 'Never'],
          ['Patients not admitted', fmt.dec(ev.simulation.unmet_admissions)],
          ['Surge beds (plan)', fmt.int(opt.surge_beds_activated)],
        ].map(([label, value]) => (
          <div key={label} className="bg-surface p-4">
            <div className="label">{label}</div>
            <div className="num mt-1 text-xl font-semibold text-fg">{value}</div>
          </div>
        ))}
      </div>
      <p className="border-t border-line px-5 py-2.5 text-[12px] text-fg-3">
        Assumption: {rec.assumption}. Figures come from the simulation ({ev.simulation.simulation_id}) and optimizer run ({opt.run_id}, {opt.status}); they are
        model outputs, not measurements.
      </p>

      <div className="grid gap-5 border-t border-line p-5 lg:grid-cols-2">
        <div>
          <div className="label mb-2">Recommended actions</div>
          <ol className="space-y-2 text-[13px] text-fg">
            {(rec.decision?.modified_actions ?? rec.actions).map((a, i) => (
              <li key={i} className="flex gap-2">
                <span className="num mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-brand/15 text-[11px] text-brand">{i + 1}</span>
                <span>{a}</span>
              </li>
            ))}
          </ol>
          {rec.decision?.modified_actions && <p className="mt-2 text-[12px] text-fg-3">Edited by {rec.decision.by_name}; the agent's original list is in the audit log.</p>}
        </div>
        <div>
          <div className="label mb-2">How the agent got here</div>
          <ol className="relative space-y-3 border-l border-line pl-4 text-[12.5px] text-fg-2">
            {rec.reasoning.map((s, i) => (
              <li key={i} className="relative">
                <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full border-2 border-surface bg-brand" />
                <StepText text={s} />
              </li>
            ))}
          </ol>
        </div>
      </div>

      {opt.metrics.length > 0 && (
        <div className="overflow-x-auto border-t border-line p-5">
          <div className="label mb-2">Before and after the plan (model)</div>
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="text-left text-fg-3">
                <th className="pb-1 font-medium">Metric</th>
                <th className="pb-1 text-right font-medium">Without plan</th>
                <th className="pb-1 text-right font-medium">With plan</th>
              </tr>
            </thead>
            <tbody>
              {opt.metrics.map((m) => (
                <tr key={m.metric_name} className="border-t border-line/60">
                  <td className="py-1.5 text-fg-2">{m.metric_name} <span className="text-fg-3">({m.unit})</span></td>
                  <td className="num py-1.5 text-right">{fmt.dec(m.simulation_value)}</td>
                  <td className="num py-1.5 text-right text-risk-low">{fmt.dec(m.optimized_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {rec.decision && (
        <div className="border-t border-line p-5 text-[13px]">
          <div className="label mb-1">Decision</div>
          <span className="font-semibold text-fg">{fmt.title(rec.decision.decision)}</span> by {rec.decision.by_name}, {fmt.dateTime(rec.decision.at)}: “
          {rec.decision.reason}”
        </div>
      )}
      {rec.status === 'PENDING' && canDecide && <DecisionForm key={rec.recommendation_id} rec={rec} onDone={onChanged} />}
      {rec.status === 'PENDING' && !canDecide && (
        <p className="border-t border-line p-5 text-[12.5px] text-fg-3">An operations manager or admin decides on this recommendation.</p>
      )}
      {rec.status !== 'PENDING' && <AuditTrail id={rec.recommendation_id} />}
    </Card>
  )
}

function AlertsCard({ alerts, canManage, onChanged, onOpen }: { alerts: Alert[]; canManage: boolean; onChanged: () => void; onOpen: (id: string) => void }) {
  const open = alerts.filter((a) => a.status === 'OPEN' || a.status === 'ACKNOWLEDGED')
  return (
    <Card>
      <CardHeader icon={<BellRing className="h-4 w-4" />} title="Active alerts" subtitle={open.length ? `${open.length} need attention` : 'None open'} />
      <div className="space-y-2 p-4">
        {open.length === 0 && <p className="text-[12.5px] text-fg-3">Alerts close automatically once their recommendation is decided.</p>}
        {open.map((a) => (
          <div key={a.alert_id} className="rounded-lg border border-line bg-surface-2/60 p-3 text-[12.5px]">
            <div className="flex items-center gap-2">
              <RiskBadge level={severityLevel(a.severity)} />
              <span className="truncate font-medium text-fg">{a.title}</span>
            </div>
            <div className="mt-1 flex items-center gap-2 text-fg-3">
              <span>{fmt.title(a.alert_type)}</span>·<span>{fmt.ago(a.triggered_at)}</span>
              {a.status === 'ACKNOWLEDGED' && <Badge>Acknowledged</Badge>}
            </div>
            <div className="mt-2 flex gap-2">
              {a.metadata.recommendation_id && (
                <Button size="sm" variant="ghost" onClick={() => onOpen(a.metadata.recommendation_id!)}>Open</Button>
              )}
              {canManage && a.status === 'OPEN' && (
                <Button size="sm" variant="ghost" onClick={() => approvalsApi.acknowledge(a.alert_id).then(onChanged)}>Acknowledge</Button>
              )}
            </div>
          </div>
        ))}
      </div>
    </Card>
  )
}

export default function Approvals() {
  const { hasPermission } = useAuth()
  const canDecide = hasPermission('alerts.manage')
  const [params, setParams] = useSearchParams()
  const [tab, setTab] = useState<Tab>('PENDING')
  const [query, setQuery] = useState('')
  const [running, setRunning] = useState(false)
  const [runMsg, setRunMsg] = useState<string>()
  const recs = useAsync(() => approvalsApi.list(), [], 60_000)
  const alerts = useAsync(() => approvalsApi.alerts(), [], 60_000)
  const reloadRecs = recs.reload
  const reloadAlertList = alerts.reload
  useOnAlertsChanged(
    useCallback(() => {
      reloadRecs()
      reloadAlertList()
    }, [reloadRecs, reloadAlertList]),
  )
  const scan = useAsync(() => approvalsApi.scan(), [])

  const selectedId = params.get('id')
  const list = useMemo(() => {
    const all = recs.data ?? []
    const byTab = all.filter((r) => (tab === 'PENDING' ? r.status === 'PENDING' : r.status !== 'PENDING'))
    const ql = query.trim().toLowerCase()
    return ql ? byTab.filter((r) => `${r.title} ${r.department_name} ${r.recommendation_id}`.toLowerCase().includes(ql)) : byTab
  }, [recs.data, tab, query])
  const selected = recs.data?.find((r) => r.recommendation_id === selectedId) ?? list[0]

  useEffect(() => {
    if (selectedId && recs.data?.some((r) => r.recommendation_id === selectedId)) {
      const r = recs.data.find((x) => x.recommendation_id === selectedId)!
      setTab(r.status === 'PENDING' ? 'PENDING' : 'DECIDED')
    }
  }, [selectedId, recs.data])

  const select = (id: string) => setParams({ id }, { replace: true })
  const reloadAll = () => {
    recs.reload()
    alerts.reload()
    window.dispatchEvent(new Event('hospitalops:alerts-changed'))
  }

  async function runNow() {
    setRunning(true)
    setRunMsg(undefined)
    try {
      const r = await approvalsApi.run()
      if (r.status === 'no_findings') setRunMsg('The monitor found nothing above its thresholds. No recommendation created.')
      else if (r.status === 'existing') setRunMsg(`A pending recommendation for ${r.recommendation!.department_name} already exists from the last 6 hours.`)
      else setRunMsg(undefined)
      if (r.recommendation) select(r.recommendation.recommendation_id)
      setTab('PENDING')
      reloadAll()
      scan.reload()
    } catch (e) {
      setRunMsg(errText(e))
    } finally {
      setRunning(false)
    }
  }

  const pendingCount = recs.data?.filter((r) => r.status === 'PENDING').length ?? 0

  return (
    <>
      <PageHeader
        title="Approvals"
        description="Plans from the monitoring agent wait here for a person. Nothing is applied automatically."
        actions={
          canDecide && (
            <Button variant="primary" icon={<Sparkles className="h-4 w-4" />} loading={running} onClick={runNow}>
              Investigate now
            </Button>
          )
        }
      />
      {runMsg && <div className="mb-4 rounded-lg border border-line bg-surface-2 px-4 py-2.5 text-[13px] text-fg-2">{runMsg}</div>}

      <div className="grid gap-4 xl:grid-cols-[340px_1fr_300px]">
        <Card className="flex max-h-[calc(100vh-220px)] flex-col">
          <div className="space-y-3 p-4">
            <Segmented<Tab>
              value={tab}
              onChange={setTab}
              options={[
                { value: 'PENDING', label: `Pending${pendingCount ? ` (${pendingCount})` : ''}` },
                { value: 'DECIDED', label: 'Decided' },
              ]}
            />
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-fg-3" />
              <input className="input pl-9" placeholder="Filter" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
          </div>
          <div className="flex-1 space-y-1.5 overflow-y-auto px-3 pb-3">
            {recs.error ? (
              <ErrorState error={recs.error} onRetry={recs.reload} />
            ) : !recs.data ? (
              <Skeleton className="h-40" />
            ) : list.length === 0 ? (
              <p className="p-3 text-[12.5px] text-fg-3">{tab === 'PENDING' ? 'Nothing waiting for a decision.' : 'No decisions yet.'}</p>
            ) : (
              list.map((r) => (
                <button
                  key={r.recommendation_id}
                  onClick={() => select(r.recommendation_id)}
                  className={cn(
                    'w-full rounded-lg border p-3 text-left transition',
                    selected?.recommendation_id === r.recommendation_id ? 'border-brand/50 bg-brand/5' : 'border-transparent hover:bg-surface-2',
                  )}
                >
                  <div className="flex items-center gap-2">
                    <RiskBadge level={severityLevel(r.severity)} />
                    {r.status !== 'PENDING' && <Badge tone={STATUS_TONE[r.status]}>{fmt.title(r.status)}</Badge>}
                    <span className="ml-auto text-[11px] text-fg-3">{fmt.ago(r.created_at)}</span>
                  </div>
                  <div className="mt-1.5 text-[13px] font-medium text-fg">{r.title}</div>
                  <div className="mt-0.5 line-clamp-2 text-[12px] text-fg-3">{r.summary}</div>
                </button>
              ))
            )}
          </div>
        </Card>

        <div className="min-w-0">
          {selected ? (
            <RecommendationDetail rec={selected} canDecide={canDecide} onChanged={reloadAll} />
          ) : (
            recs.data && (
              <Card>
                <EmptyState
                  title={recs.data.length ? 'Nothing waiting for a decision' : 'No recommendations yet'}
                  body={recs.data.length ? 'Past decisions are under Decided.' : canDecide ? 'Run an investigation to have the agent check the hospital now.' : 'The monitoring agent has not raised anything.'}
                />
              </Card>
            )
          )}
        </div>

        <div className="space-y-4">
          {alerts.data && (
            <AlertsCard alerts={alerts.data} canManage={canDecide} onChanged={reloadAll} onOpen={select} />
          )}
          <Card>
            <CardHeader icon={<Radar className="h-4 w-4" />} title="Monitor scan" subtitle={scan.data ? `As of ${fmt.ago(scan.data.as_of)}` : 'Checking…'} />
            <div className="space-y-2 p-4 text-[12.5px]">
              {scan.error ? <ErrorState error={scan.error} onRetry={scan.reload} /> : null}
              {!scan.data && !scan.error && <Skeleton className="h-24" />}
              {scan.data?.findings.length === 0 && <p className="text-fg-3">All departments within thresholds.</p>}
              {scan.data?.findings.slice(0, 8).map((f, i) => (
                <div key={i} className="flex gap-2">
                  <span className={cn('mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full', f.severity === 'CRITICAL' ? 'bg-risk-critical' : f.severity === 'HIGH' ? 'bg-risk-high' : 'bg-risk-moderate')} />
                  <span className="text-fg-2">{f.message}</span>
                </div>
              ))}
              <p className="pt-1 text-[11.5px] text-fg-3">
                <ClipboardCheck className="mr-1 inline h-3.5 w-3.5" />
                Rules: occupancy ≥85%, admissions up ≥20% week on week, forecast upper range reaching usable beds.
              </p>
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
