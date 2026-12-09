import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CheckCircle2, FlaskConical, History, Play, Sparkles, Target } from 'lucide-react'
import { analyticsApi } from '../api/analytics'
import { simulationApi, type SimulationResponse } from '../api/simulations'
import { decisionApi, type DecisionComparison } from '../api/decision'
import type { OptimizationResponse } from '../api/optimizations'
import { useAsync } from '../lib/useAsync'
import { fmt, riskFromPct } from '../lib/format'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, PageHeader, RiskBadge, Skeleton, Stat } from '../ui/primitives'
import { axisProps, C } from '../charts/palette'
import { ChartTooltip } from '../charts/theme'
import { cn } from '../lib/utils'

interface FormState {
  department_id: string
  admission_surge_pct: number
  discharge_change_pct: number
  capacity_delta_beds: number
  horizon_days: number
}

const PRESETS: { label: string; blurb: string; patch: Partial<FormState> }[] = [
  { label: 'Flu season', blurb: '+30% admissions for two weeks', patch: { admission_surge_pct: 30, discharge_change_pct: 0, capacity_delta_beds: 0, horizon_days: 14 } },
  { label: 'Mass casualty', blurb: '+80% ER admissions for a week', patch: { department_id: 'ER', admission_surge_pct: 80, discharge_change_pct: 0, capacity_delta_beds: 0, horizon_days: 7 } },
  { label: 'Slow discharges', blurb: 'Discharges 20% slower', patch: { admission_surge_pct: 0, discharge_change_pct: -20, capacity_delta_beds: 0, horizon_days: 14 } },
  { label: 'ICU surge, 4 beds added', blurb: '+40% ICU, +4 surge beds', patch: { department_id: 'ICU', admission_surge_pct: 40, discharge_change_pct: 0, capacity_delta_beds: 4, horizon_days: 14 } },
]

const DEFAULT_FORM: FormState = { department_id: 'ICU', admission_surge_pct: 30, discharge_change_pct: 0, capacity_delta_beds: 0, horizon_days: 14 }

function NumberInput({ value, onChange, min, max, step = 1, suffix }: { value: number; onChange: (v: number) => void; min: number; max: number; step?: number; suffix?: string }) {
  return (
    <div className="flex items-center gap-3">
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="h-1.5 flex-1 cursor-pointer accent-[rgb(var(--brand))]" />
      <div className="relative w-24">
        <input type="number" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="input num pr-7 text-right" />
        {suffix && <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[12px] text-fg-3">{suffix}</span>}
      </div>
    </div>
  )
}

function TrajectoryChart({ sim }: { sim: SimulationResponse }) {
  const data = sim.outcome.projections.map((p) => ({
    date: p.date,
    occupancy: Number(p.projected_occupancy_pct.toFixed(1)),
    deficit: p.projected_bed_deficit,
    admissions: Number(p.projected_admissions.toFixed(1)),
  }))
  return (
    <ResponsiveContainer width="100%" height={320}>
      <ComposedChart data={data} margin={{ top: 10, right: 8, left: -12, bottom: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="date" {...axisProps} tickFormatter={fmt.day} minTickGap={24} />
        <YAxis yAxisId="pct" {...axisProps} width={52} unit="%" domain={[0, (max: number) => Math.max(110, Math.ceil(max / 10) * 10)]} />
        <YAxis yAxisId="beds" orientation="right" {...axisProps} width={40} domain={[0, (max: number) => Math.max(1, Math.ceil(max))]} />
        <Tooltip content={<ChartTooltip labelFormatter={fmt.weekday} />} />
        <ReferenceLine yAxisId="pct" y={100} stroke={C.red} strokeDasharray="4 4" label={{ value: 'Full', fill: C.red, fontSize: 10, position: 'insideTopLeft' }} />
        <ReferenceLine yAxisId="pct" y={85} stroke={C.amber} strokeDasharray="2 6" />
        <Bar yAxisId="beds" dataKey="deficit" name="Beds short" fill={C.red} fillOpacity={0.55} radius={[3, 3, 0, 0]} barSize={12} />
        <Line yAxisId="pct" type="monotone" dataKey="occupancy" name="Occupancy %" stroke={C.brand} strokeWidth={2.5} dot={false} />
        <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: C.axis }} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

function PlanPanel({ sim }: { sim: SimulationResponse }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  const [plan, setPlan] = useState<{ run: OptimizationResponse; cmp: DecisionComparison; rationale: string }>()

  async function findPlan() {
    setBusy(true)
    setError(undefined)
    try {
      const preview = (await decisionApi.prepareFromSimulation(sim.simulation_id)).data
      const run = (await decisionApi.solveFromPreview(preview)).data
      const cmp = (await decisionApi.getDecisionComparison(sim.simulation_id, run.run_id)).data
      setPlan({ run, cmp, rationale: preview.demand_derivation_rationale })
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader
        icon={<Target className="h-4 w-4" />}
        title="Response plan"
        subtitle="Integer program (HiGHS) that decides where to open surge beds and how to share equipment across departments"
        action={!plan && <Button variant="primary" size="sm" loading={busy} onClick={findPlan} icon={<Sparkles className="h-3.5 w-3.5" />}>Find response plan</Button>}
      />
      <div className="p-5">
        {error ? (
          <ErrorState error={error} onRetry={findPlan} />
        ) : !plan ? (
          <p className="text-[13.5px] text-fg-3">
            Turns this scenario into a staffing and bed plan. The optimizer minimises unmet demand first, then equipment gaps, then the number of surge beds opened.
          </p>
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={plan.cmp.is_optimal ? 'low' : 'moderate'}>
                <CheckCircle2 className="h-3 w-3" /> {plan.cmp.solver_status}
              </Badge>
              <Badge>{fmt.int(plan.cmp.surge_beds_activated)} surge bed-days of {fmt.int(plan.cmp.max_surge_pool)} pool</Badge>
              <Badge>solved in {fmt.dec(plan.run.result.solve_time_seconds, 2)} s</Badge>
            </div>
            <p className="text-[14px] leading-relaxed text-fg-2">{plan.cmp.decision_summary}</p>
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead>
                  <tr className="text-left">
                    <th className="label pb-2">Metric</th>
                    <th className="label pb-2 text-right">Today</th>
                    <th className="label pb-2 text-right">Scenario, no action</th>
                    <th className="label pb-2 text-right">With plan</th>
                  </tr>
                </thead>
                <tbody>
                  {plan.cmp.metrics.map((m) => (
                    <tr key={m.metric_name} className="border-t border-line/60">
                      <td className="py-2 pr-2 text-fg-2">{m.metric_name} <span className="text-fg-3">({m.unit})</span></td>
                      <td className="num py-2 text-right text-fg-3">{fmt.dec(m.baseline_value)}</td>
                      <td className="num py-2 text-right text-risk-high">{fmt.dec(m.simulation_value)}</td>
                      <td className="num py-2 text-right font-semibold text-risk-low">{fmt.dec(m.optimized_value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {plan.run.result.recommendations.length > 0 && (
              <div>
                <div className="label mb-2">Recommended actions</div>
                <ul className="space-y-1.5 text-[13.5px] text-fg-2">
                  {plan.run.result.recommendations.slice(0, 6).map((r, i) => (
                    <li key={i} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand" />{r}</li>
                  ))}
                </ul>
              </div>
            )}
            <p className="text-[12px] leading-relaxed text-fg-3">{plan.rationale}</p>
            <p className="text-[12px] italic text-fg-3">{plan.cmp.operational_disclaimer}</p>
          </div>
        )}
      </div>
    </Card>
  )
}

export default function Scenarios() {
  const [params] = useSearchParams()
  // Deep links from the command center, e.g. /scenarios?dept=ER&surge=20
  const [form, setForm] = useState<FormState>(() => {
    const dept = params.get('dept')
    const surge = Number(params.get('surge'))
    return {
      ...DEFAULT_FORM,
      ...(dept ? { department_id: dept } : {}),
      ...(Number.isFinite(surge) && params.has('surge') ? { admission_surge_pct: Math.max(-50, Math.min(200, surge)) } : {}),
    }
  })
  const [running, setRunning] = useState(false)
  const [runError, setRunError] = useState<unknown>()
  const [sim, setSim] = useState<SimulationResponse>()
  const overview = useAsync(() => analyticsApi.overview(), [])
  const history = useAsync(() => simulationApi.listSimulations({ page_size: 8 }).then((r) => r.data), [sim?.simulation_id])
  const set = (patch: Partial<FormState>) => setForm((f) => ({ ...f, ...patch }))

  async function run() {
    setRunning(true)
    setRunError(undefined)
    const dept = overview.data?.departments.find((d) => d.department_id === form.department_id)
    const scope = dept ? dept.name : 'Whole hospital'
    const parts = [
      form.admission_surge_pct ? `${form.admission_surge_pct > 0 ? '+' : ''}${form.admission_surge_pct}% admissions` : null,
      form.discharge_change_pct ? `${form.discharge_change_pct > 0 ? '+' : ''}${form.discharge_change_pct}% discharges` : null,
      form.capacity_delta_beds ? `${form.capacity_delta_beds > 0 ? '+' : ''}${form.capacity_delta_beds} beds` : null,
    ].filter(Boolean)
    try {
      const res = await simulationApi.runSimulation({
        scenario_name: `${scope}: ${parts.join(', ') || 'no change'}`,
        parameters: {
          scenario_type: 'ADMISSION_SURGE',
          horizon_days: form.horizon_days,
          department_id: form.department_id || null,
          admission_surge_pct: form.admission_surge_pct,
          discharge_change_pct: form.discharge_change_pct,
          capacity_delta_beds: form.capacity_delta_beds,
        },
      })
      setSim(res.data)
    } catch (e) {
      setRunError(e)
    } finally {
      setRunning(false)
    }
  }

  const o = sim?.outcome
  const peakLevel = riskFromPct(o?.peak_occupancy_pct)

  return (
    <>
      <PageHeader
        title="Scenarios & plans"
        description="Ask what happens if admissions jump, discharges slow down or beds are added. The simulation starts from today's real occupancy and the length of stay observed in each department."
      />
      <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
        <div className="space-y-4">
          <Card className="card-pad space-y-4">
            <div className="flex items-center gap-2 text-[15px] font-semibold"><FlaskConical className="h-4 w-4 text-brand" /> Scenario</div>
            <div className="grid grid-cols-2 gap-2">
              {PRESETS.map((p) => (
                <button key={p.label} onClick={() => set(p.patch)} className="rounded-lg border border-line bg-surface-2 px-3 py-2 text-left transition hover:border-line-strong">
                  <div className="text-[12.5px] font-semibold">{p.label}</div>
                  <div className="text-[11.5px] text-fg-3">{p.blurb}</div>
                </button>
              ))}
            </div>
            <Field label="Department">
              <select className="input" value={form.department_id} onChange={(e) => set({ department_id: e.target.value })}>
                <option value="">Whole hospital</option>
                {overview.data?.departments.map((d) => (
                  <option key={d.department_id} value={d.department_id}>{d.name} ({d.total_beds} beds, {fmt.pct(d.occupancy_pct)} full)</option>
                ))}
              </select>
            </Field>
            <Field label="Change in admissions"><NumberInput value={form.admission_surge_pct} onChange={(v) => set({ admission_surge_pct: v })} min={-50} max={200} step={5} suffix="%" /></Field>
            <Field label="Change in discharges" hint="Negative means patients stay longer"><NumberInput value={form.discharge_change_pct} onChange={(v) => set({ discharge_change_pct: v })} min={-50} max={50} step={5} suffix="%" /></Field>
            <Field label="Beds added or closed"><NumberInput value={form.capacity_delta_beds} onChange={(v) => set({ capacity_delta_beds: v })} min={-20} max={40} suffix="beds" /></Field>
            <Field label="Horizon"><NumberInput value={form.horizon_days} onChange={(v) => set({ horizon_days: v })} min={3} max={30} suffix="days" /></Field>
            <Button variant="primary" className="w-full" loading={running} onClick={run} icon={<Play className="h-4 w-4" />}>Run simulation</Button>
          </Card>

          <Card>
            <CardHeader icon={<History className="h-4 w-4" />} title="Recent runs" />
            <div className="p-3">
              {history.error ? (
                <ErrorState error={history.error} onRetry={history.reload} />
              ) : !history.data ? (
                <Skeleton className="h-32" />
              ) : history.data.length === 0 ? (
                <p className="px-2 py-4 text-[13px] text-fg-3">No scenarios run yet.</p>
              ) : (
                history.data.map((h) => (
                  <button
                    key={h.simulation_id}
                    onClick={() => setSim(h)}
                    className={cn('flex w-full items-center justify-between gap-2 rounded-lg px-2 py-2 text-left text-[13px] transition hover:bg-surface-2', sim?.simulation_id === h.simulation_id && 'bg-surface-2')}
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-fg">{h.scenario_name}</span>
                      <span className="text-[11.5px] text-fg-3">{fmt.ago(h.created_at)}</span>
                    </span>
                    <RiskBadge level={riskFromPct(h.outcome.peak_occupancy_pct)} />
                  </button>
                ))
              )}
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          {runError ? (
            <Card><ErrorState error={runError} onRetry={run} /></Card>
          ) : !sim || !o ? (
            <Card>
              <EmptyState title="Pick a scenario and run it" body="Results show the day-by-day occupancy, when the department first runs out of beds, and how many patients could not be admitted." />
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <Stat label="Peak occupancy" value={fmt.pct(o.peak_occupancy_pct)} level={peakLevel} hint={`${sim.baseline_summary.total_beds} usable beds`} />
                <Stat label="First day full" value={o.first_breach_date ? fmt.weekday(o.first_breach_date) : 'Never'} level={o.first_breach_date ? 'CRITICAL' : 'LOW'} hint={o.first_breach_date ? 'Occupancy reaches 100%' : 'Stays under capacity'} />
                <Stat label="Days short of beds" value={fmt.int(o.days_in_shortage)} hint={`of ${sim.parameters.horizon_days} days`} level={o.days_in_shortage > 0 ? 'HIGH' : 'LOW'} />
                <Stat label="Patients not admitted" value={fmt.dec(o.total_unmet_admissions)} hint={`Peak ${fmt.dec(o.peak_bed_deficit)} beds short`} level={o.total_unmet_admissions > 0 ? 'CRITICAL' : 'LOW'} />
              </div>
              <Card>
                <CardHeader
                  title={sim.scenario_name}
                  subtitle={`Starts from ${fmt.int(sim.baseline_summary.occupied_beds)} occupied beds and ${fmt.dec(sim.baseline_summary.daily_admission_baseline)} admissions a day (last 14 days)`}
                  action={<RiskBadge level={peakLevel} />}
                />
                <div className="p-3 pt-4"><TrajectoryChart sim={sim} /></div>
                <div className="border-t border-line px-5 py-4">
                  <p className="text-[14px] text-fg-2">{o.summary}</p>
                  {o.operational_implications.length > 0 && (
                    <ul className="mt-3 space-y-1.5 text-[13px] text-fg-3">
                      {o.operational_implications.map((x, i) => (
                        <li key={i} className="flex gap-2"><span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-fg-3" />{x}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </Card>
              <PlanPanel key={sim.simulation_id} sim={sim} />
            </>
          )}
        </div>
      </div>
    </>
  )
}
