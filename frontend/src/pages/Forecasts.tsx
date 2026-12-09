import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Info, Trophy } from 'lucide-react'
import { analyticsApi, MODEL_LABELS, type OpsForecast, type OpsTarget } from '../api/analytics'
import { useAsync } from '../lib/useAsync'
import { fmt } from '../lib/format'
import { Badge, Card, CardHeader, ErrorState, PageHeader, RiskBadge, Segmented, Skeleton } from '../ui/primitives'
import { ForecastChart } from '../charts/ForecastChart'
import { cn } from '../lib/utils'

const TARGETS: { value: OpsTarget; label: string; blurb: string }[] = [
  { value: 'icu_census', label: 'ICU occupancy', blurb: 'Occupied ICU beds at the end of each day' },
  { value: 'total_admissions', label: 'Admissions', blurb: 'All admissions per day' },
  { value: 'emergency_admissions', label: 'Emergency admissions', blurb: 'Emergency admissions per day' },
]

function ModelTable({ f }: { f: OpsForecast }) {
  return (
    <table className="w-full text-[13px]">
      <thead>
        <tr className="text-left">
          <th className="label pb-2">Model</th>
          <th className="label pb-2 text-right">Backtest MAE</th>
          <th className="label pb-2 text-right">RMSE</th>
        </tr>
      </thead>
      <tbody>
        {f.selection.candidates.map((c, i) => (
          <tr key={c.model} className={cn('border-t border-line/60', i === 0 && 'text-fg')}>
            <td className="py-2 pr-2 text-fg-2">
              <span className="flex items-center gap-2">
                {i === 0 && <Trophy className="h-3.5 w-3.5 text-brand" />}
                <span className={i === 0 ? 'font-medium text-fg' : ''}>{MODEL_LABELS[c.model] ?? c.model}</span>
              </span>
            </td>
            <td className="num py-2 text-right">{fmt.dec(c.mae, 2)}</td>
            <td className="num py-2 text-right text-fg-3">{fmt.dec(c.rmse, 2)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function Forecasts() {
  const [target, setTarget] = useState<OpsTarget>('icu_census')
  const [horizon, setHorizon] = useState(7)
  const fc = useAsync(() => analyticsApi.forecast(target, horizon), [target, horizon])
  const f = fc.data
  const meta = TARGETS.find((t) => t.value === target)!

  return (
    <>
      <PageHeader
        title="Forecasts"
        description="Forecasts for this hospital, trained on its own admission history. Each model is scored on the last four weeks before it is trusted."
        actions={<Segmented value={horizon} onChange={setHorizon} options={[{ value: 7, label: '7 days' }, { value: 14, label: '14 days' }]} />}
      />
      <div className="mb-4 flex flex-wrap gap-2">
        {TARGETS.map((t) => (
          <button
            key={t.value}
            onClick={() => setTarget(t.value)}
            className={cn('rounded-xl border px-4 py-2.5 text-left transition', t.value === target ? 'border-brand/50 bg-brand/10' : 'border-line bg-surface/70 hover:border-line-strong')}
          >
            <div className="text-[13.5px] font-semibold">{t.label}</div>
            <div className="text-[12px] text-fg-3">{t.blurb}</div>
          </button>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader
            title={`${meta.label}: next ${horizon} days`}
            subtitle={f ? `Model: ${MODEL_LABELS[f.model] ?? f.model} · shaded band = 80% range` : 'Fitting models…'}
            action={f?.summary && <RiskBadge level={f.summary.peak_risk_level} />}
          />
          <div className="p-3 pt-4">
            {fc.error ? <ErrorState error={fc.error} onRetry={fc.reload} /> : f ? <ForecastChart forecast={f} height={340} /> : <Skeleton className="m-2 h-[340px]" />}
          </div>
        </Card>
        <div className="space-y-4">
          {f?.summary && (
            <Card className="card-pad">
              <div className="label">Peak in this window</div>
              <div className="num mt-2 text-[30px] font-semibold">{fmt.dec(f.summary.peak_census)} <span className="text-[15px] font-normal text-fg-3">of {f.capacity} beds</span></div>
              <div className="mt-1 text-[13px] text-fg-2">{fmt.pct(f.summary.peak_occupancy_pct, 1)} on {fmt.weekday(f.summary.peak_date)}</div>
              <div className="mt-3 rounded-lg border border-line bg-surface-2 p-3 text-[13px]">
                {f.summary.first_possible_breach_date ? (
                  <span className="text-risk-high">The upper end of the range reaches full capacity on {fmt.weekday(f.summary.first_possible_breach_date)}.</span>
                ) : (
                  <span className="text-fg-2">Even the upper end of the range stays below full ICU capacity.</span>
                )}
              </div>
            </Card>
          )}
          <Card className="card-pad">
            <div className="mb-3 flex items-center justify-between">
              <div className="label">Model selection</div>
              {f && f.selection.beats_seasonal_naive !== null && (
                <Badge tone={f.selection.beats_seasonal_naive ? 'low' : 'moderate'}>
                  {f.selection.beats_seasonal_naive ? 'Beats naive baseline' : 'Naive baseline wins'}
                </Badge>
              )}
            </div>
            {f ? <ModelTable f={f} /> : <Skeleton className="h-32" />}
            {f && (
              <p className="mt-3 flex gap-2 text-[12px] leading-relaxed text-fg-3">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                {f.selection.method}. MAE is in {f.units}. Forecast origin {fmt.day(f.forecast_origin)}.
              </p>
            )}
          </Card>
          <Link to="/models" className="card card-pad flex items-center justify-between text-[13.5px] transition hover:border-line-strong">
            <span>
              <span className="font-medium">Research benchmarks</span>
              <span className="block text-[12.5px] text-fg-3">ARIMA, Prophet and LSTM on public datasets</span>
            </span>
            <ArrowRight className="h-4 w-4 text-fg-3" />
          </Link>
        </div>
      </div>

      {f && (
        <Card className="mt-4 overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="border-b border-line text-left">
                <th className="label px-5 py-3">Day</th>
                <th className="label px-5 py-3 text-right">Forecast</th>
                <th className="label px-5 py-3 text-right">80% range</th>
                {target === 'icu_census' && <th className="label px-5 py-3 text-right">Occupancy</th>}
                {target === 'icu_census' && <th className="label px-5 py-3 text-right">Risk</th>}
              </tr>
            </thead>
            <tbody>
              {f.predictions.map((p) => (
                <tr key={p.date} className="border-b border-line/50">
                  <td className="px-5 py-2.5 text-fg-2">{fmt.weekday(p.date)}</td>
                  <td className="num px-5 py-2.5 text-right font-medium">{fmt.dec(p.value)}</td>
                  <td className="num px-5 py-2.5 text-right text-fg-3">{fmt.dec(p.lower)} – {fmt.dec(p.upper)}</td>
                  {target === 'icu_census' && <td className="num px-5 py-2.5 text-right">{fmt.pct(p.occupancy_pct, 1)}</td>}
                  {target === 'icu_census' && <td className="px-5 py-2.5 text-right"><RiskBadge level={p.risk_level ?? 'UNKNOWN'} /></td>}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  )
}
