import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, FlaskConical, Info, Trophy } from 'lucide-react'
import { forecastApi, type BenchmarkComparison } from '../api/forecast'
import { useAsync } from '../lib/useAsync'
import { fmt } from '../lib/format'
import { Badge, Card, CardHeader, ErrorState, PageHeader, Segmented, Skeleton } from '../ui/primitives'
import { cn } from '../lib/utils'

const DATASETS: Record<string, { name: string; blurb: string }> = {
  hero_dmc: { name: 'Hero DMC admissions', blurb: 'Daily admissions at one Indian teaching hospital (public research dataset)' },
  nhsn_hrd: { name: 'NHSN ICU occupancy', blurb: 'Weekly ICU beds occupied across U.S. hospitals (CDC public data)' },
}

const STATUS_TONE: Record<string, 'low' | 'critical' | 'neutral'> = { SUCCESS: 'low', FAILED: 'critical', MISSING: 'neutral' }

function Leaderboard({ c }: { c: BenchmarkComparison }) {
  const naive = c.leaderboard.find((r) => r.config_name === 'naive' && r.status === 'SUCCESS')
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]">
        <thead>
          <tr className="text-left">
            <th className="label pb-2 pr-2">#</th>
            <th className="label pb-2">Model</th>
            <th className="label pb-2 text-right">Validation MAE</th>
            <th className="label pb-2 text-right">Test MAE</th>
            <th className="label pb-2 text-right">Test RMSE</th>
            <th className="label pb-2 text-right">Test sMAPE</th>
            <th className="label pb-2 text-right">Status</th>
          </tr>
        </thead>
        <tbody>
          {c.leaderboard.map((r) => {
            const win = r.rank === 1
            const beatsNaive = naive?.test_metrics && r.test_metrics ? r.test_metrics.mae < naive.test_metrics.mae : null
            return (
              <tr key={r.config_name} className={cn('border-t border-line/60', r.status !== 'SUCCESS' && 'text-fg-3')}>
                <td className="num py-2 pr-2 text-fg-3">{r.rank ?? '—'}</td>
                <td className="py-2">
                  <span className="flex items-center gap-2">
                    {win && <Trophy className="h-3.5 w-3.5 text-brand" />}
                    <span className={cn(win && 'font-semibold text-fg')}>{r.config_name}</span>
                    <span className="text-[11.5px] text-fg-3">{r.model_type}</span>
                  </span>
                </td>
                <td className="num py-2 text-right">{fmt.dec(r.val_metrics?.mae, 2)}</td>
                <td className={cn('num py-2 text-right', beatsNaive === false && 'text-risk-high')}>{fmt.dec(r.test_metrics?.mae, 2)}</td>
                <td className="num py-2 text-right text-fg-3">{fmt.dec(r.test_metrics?.rmse, 2)}</td>
                <td className="num py-2 text-right text-fg-3">{r.test_metrics?.smape != null ? fmt.pct(r.test_metrics.smape, 1) : '—'}</td>
                <td className="py-2 text-right">
                  <Badge tone={STATUS_TONE[r.status] ?? 'neutral'}>{fmt.title(r.status)}</Badge>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function Models() {
  const report = useAsync(() => forecastApi.getBenchmarks().then((r) => r.data), [])
  const [dataset, setDataset] = useState('hero_dmc')
  const comps = useMemo(() => (report.data?.comparisons ?? []).filter((c) => c.dataset_name === dataset).sort((a, b) => a.horizon - b.horizon), [report.data, dataset])
  const [horizonIdx, setHorizonIdx] = useState(0)
  const c = comps[Math.min(horizonIdx, comps.length - 1)]
  const naive = c?.leaderboard.find((r) => r.config_name === 'naive' && r.status === 'SUCCESS')
  const winnerBeatsNaiveOnTest = c?.winner?.test_metrics && naive?.test_metrics ? c.winner.test_metrics.mae < naive.test_metrics.mae : null

  return (
    <>
      <PageHeader
        title="Model lab"
        description="Offline benchmarks of the forecasting pipeline on two public datasets. Models are chosen on the validation split and then scored once on a held-out test split. Failed and skipped runs are listed, not hidden."
        actions={report.data && <Badge>{report.data.successful_runs} of {report.data.total_runs_evaluated} runs succeeded</Badge>}
      />

      <Link to="/forecasts" className="card card-pad mb-4 flex items-center justify-between transition hover:border-line-strong">
        <span className="flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-lg bg-brand/15 text-brand"><FlaskConical className="h-4 w-4" /></span>
          <span>
            <span className="block text-[14px] font-medium">Looking for this hospital's forecasts?</span>
            <span className="text-[12.5px] text-fg-3">The live ICU and admissions forecasts are refitted on the hospital's own data and backtested on every request.</span>
          </span>
        </span>
        <ArrowRight className="h-4 w-4 text-fg-3" />
      </Link>

      <div className="mb-4 flex flex-wrap gap-2">
        {Object.entries(DATASETS).map(([k, d]) => (
          <button key={k} onClick={() => { setDataset(k); setHorizonIdx(0) }} className={cn('rounded-xl border px-4 py-2.5 text-left transition', k === dataset ? 'border-brand/50 bg-brand/10' : 'border-line bg-surface/70 hover:border-line-strong')}>
            <div className="text-[13.5px] font-semibold">{d.name}</div>
            <div className="text-[12px] text-fg-3">{d.blurb}</div>
          </button>
        ))}
      </div>

      {report.error ? (
        <Card><ErrorState error={report.error} onRetry={report.reload} /></Card>
      ) : !report.data ? (
        <Skeleton className="h-96" />
      ) : !c ? (
        <Card className="card-pad text-[13.5px] text-fg-3">No benchmark results for this dataset.</Card>
      ) : (
        <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
          <Card>
            <CardHeader
              title={`${DATASETS[dataset]?.name ?? dataset}: ${c.horizon}${c.horizon_unit} ahead`}
              subtitle={`Target ${c.target_column} (${c.target_units}) · ranked by ${c.selection_criterion.replace('_', ' ')}`}
              action={<Segmented value={horizonIdx} onChange={setHorizonIdx} options={comps.map((x, i) => ({ value: i, label: `${x.horizon}${x.horizon_unit}` }))} />}
            />
            <div className="p-5"><Leaderboard c={c} /></div>
          </Card>
          <div className="space-y-4">
            {c.winner && (
              <Card className="card-pad">
                <div className="label">Selected on validation</div>
                <div className="mt-2 text-[18px] font-semibold">{c.winner.config_name}</div>
                <div className="mt-3 grid grid-cols-2 gap-3 text-[13px]">
                  <div><div className="text-fg-3">Validation MAE</div><div className="num text-[18px] font-semibold">{fmt.dec(c.winner.val_metrics?.mae, 2)}</div></div>
                  <div><div className="text-fg-3">Test MAE</div><div className="num text-[18px] font-semibold">{fmt.dec(c.winner.test_metrics?.mae, 2)}</div></div>
                </div>
                {winnerBeatsNaiveOnTest !== null && (
                  <div className={cn('mt-3 rounded-lg border p-3 text-[12.5px]', winnerBeatsNaiveOnTest ? 'border-risk-low/30 bg-risk-low/10 text-risk-low' : 'border-risk-high/30 bg-risk-high/10 text-risk-high')}>
                    {winnerBeatsNaiveOnTest
                      ? `Beats the naive "same as last period" forecast on the test split (${fmt.dec(naive?.test_metrics?.mae, 2)}).`
                      : `Does not beat the naive "same as last period" forecast on the test split (${fmt.dec(naive?.test_metrics?.mae, 2)}). The validation winner did not generalise.`}
                  </div>
                )}
              </Card>
            )}
            <Card className="card-pad text-[12.5px] leading-relaxed text-fg-3">
              <div className="mb-2 flex items-center gap-2 text-fg-2"><Info className="h-4 w-4" /> How to read this</div>
              MAE is the average miss in {c.target_units}. The split is chronological: 70% train, 15% validation, 15% test, so no model sees the future. Prophet runs failed in this environment and the LSTM was not executed; they are shown so the gap is visible. Report generated {fmt.dateTime(report.data.generated_at)}.
            </Card>
          </div>
        </div>
      )}
    </>
  )
}
