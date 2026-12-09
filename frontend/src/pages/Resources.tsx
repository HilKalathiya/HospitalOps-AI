import { Boxes, Fan, HeartPulse, type LucideIcon, Syringe, UserRound, Wind } from 'lucide-react'
import { resourcesApi, type ResourceResponse } from '../api/resources'
import { analyticsApi } from '../api/analytics'
import { useAsync } from '../lib/useAsync'
import { fmt, riskFromPct, riskHex } from '../lib/format'
import { Badge, Card, ErrorState, Meter, PageHeader, Skeleton, Stat } from '../ui/primitives'

const ICONS: Record<ResourceResponse['resource_type'], LucideIcon> = {
  VENTILATOR: Fan,
  MONITOR: HeartPulse,
  OXYGEN: Wind,
  STAFFING: UserRound,
  EQUIPMENT: Syringe,
  OTHER: Boxes,
}

export default function Resources() {
  const list = useAsync(() => resourcesApi.list({ page_size: 100 }), [], 60_000)
  const summary = useAsync(() => resourcesApi.getSummary(), [])
  const overview = useAsync(() => analyticsApi.overview(), [])
  const names = Object.fromEntries((overview.data?.departments ?? []).map((d) => [d.department_id, d.name]))

  return (
    <>
      <PageHeader title="Resources" description="Equipment pools and nursing capacity per shift. Utilisation = units in use ÷ total." />
      <div className="mb-4 grid grid-cols-2 gap-4 md:grid-cols-4">
        {summary.data ? (
          <>
            <Stat label="Resource pools" value={summary.data.types_count} />
            <Stat label="Units in service" value={fmt.int(summary.data.total_quantity)} />
            <Stat label="Available now" value={fmt.int(summary.data.available_quantity)} />
            <Stat label="Reserved" value={fmt.int(summary.data.reserved_quantity)} />
          </>
        ) : Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[110px] rounded-2xl" />)}
      </div>
      {list.error ? (
        <Card><ErrorState error={list.error} onRetry={list.reload} /></Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {list.data?.data.map((r) => {
            const inUse = r.quantity_total - r.quantity_available - r.quantity_reserved
            const util = r.quantity_total ? (100 * (inUse + r.quantity_reserved)) / r.quantity_total : null
            const level = riskFromPct(util)
            const Icon = ICONS[r.resource_type]
            return (
              <Card key={r.resource_id} className="card-pad animate-fade-up">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="grid h-10 w-10 place-items-center rounded-xl border border-line bg-surface-2 text-fg-2"><Icon className="h-5 w-5" /></div>
                    <div>
                      <div className="font-semibold">{r.name}</div>
                      <div className="text-[12.5px] text-fg-3">{r.department_id ? names[r.department_id] ?? r.department_id : 'Hospital-wide'}</div>
                    </div>
                  </div>
                  <Badge tone={r.criticality === 'CRITICAL' ? 'critical' : r.criticality === 'HIGH' ? 'high' : 'neutral'}>{fmt.title(r.criticality)}</Badge>
                </div>
                <div className="mt-5 flex items-end justify-between">
                  <div className="num text-[28px] font-semibold leading-none" style={{ color: riskHex[level] }}>{fmt.pct(util)}</div>
                  <div className="num text-right text-[12.5px] text-fg-3">
                    <div><span className="text-fg">{inUse}</span> in use · <span className="text-fg">{r.quantity_reserved}</span> reserved</div>
                    <div><span className="text-fg">{r.quantity_available}</span> of {r.quantity_total} {r.unit ?? 'units'} free</div>
                  </div>
                </div>
                <Meter className="mt-4" value={util} level={level} />
              </Card>
            )
          }) ?? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-[170px] rounded-2xl" />)}
        </div>
      )}
    </>
  )
}
