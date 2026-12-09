import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, BedDouble, Wrench } from 'lucide-react'
import { analyticsApi } from '../api/analytics'
import { bedsApi } from '../api/beds'
import { admissionsApi } from '../api/admissions'
import { useAsync } from '../lib/useAsync'
import { fmt, riskHex } from '../lib/format'
import { Badge, Card, CardHeader, ErrorState, Meter, PageHeader, RiskBadge, Skeleton, Stat } from '../ui/primitives'
import { BedGrid } from './BedBoard'

const TYPE_LABEL: Record<string, string> = {
  ICU: 'Critical care',
  EMERGENCY: 'Emergency',
  GENERAL_WARD: 'General medicine',
  CARDIOLOGY: 'Cardiology',
  SURGERY: 'Surgery',
  MATERNITY: 'Maternity',
  PEDIATRICS: 'Paediatrics',
}

export default function Departments() {
  const overview = useAsync(() => analyticsApi.overview(), [], 60_000)
  if (overview.error) return <Card><ErrorState error={overview.error} onRetry={overview.reload} /></Card>
  return (
    <>
      <PageHeader title="Departments" description="Capacity and load for every unit. Select a department for its bed map and current admissions." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {overview.data
          ? overview.data.departments.map((d) => (
              <Link key={d.department_id} to={`/departments/${d.department_id}`} className="card card-pad group block transition hover:border-line-strong hover:bg-surface-2/60 animate-fade-up">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="label">{TYPE_LABEL[d.department_type] ?? d.department_type}</div>
                    <div className="mt-1 text-[17px] font-semibold group-hover:text-brand">{d.name}</div>
                  </div>
                  <RiskBadge level={d.risk_level} />
                </div>
                <div className="mt-5 flex items-end justify-between">
                  <div className="num text-[34px] font-semibold leading-none" style={{ color: riskHex[d.risk_level] }}>{fmt.pct(d.occupancy_pct)}</div>
                  <div className="num text-right text-[12.5px] text-fg-3">
                    <div><span className="text-fg">{d.occupied}</span> occupied</div>
                    <div><span className="text-fg">{d.available}</span> free · {d.reserved} reserved</div>
                  </div>
                </div>
                <Meter className="mt-4" value={d.occupancy_pct} level={d.risk_level} />
                {d.maintenance > 0 && (
                  <div className="mt-3 flex items-center gap-1.5 text-[12px] text-fg-3"><Wrench className="h-3 w-3" /> {d.maintenance} bed in maintenance</div>
                )}
              </Link>
            ))
          : Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-[190px] rounded-2xl" />)}
      </div>
    </>
  )
}

export function DepartmentDetail() {
  const { id = '' } = useParams()
  const overview = useAsync(() => analyticsApi.overview(), [])
  const beds = useAsync(() => bedsApi.list({ department_id: id, page_size: 200 }), [id])
  const admissions = useAsync(() => admissionsApi.list({ department_id: id, status: 'ACTIVE', page_size: 100 }), [id])
  const dept = overview.data?.departments.find((d) => d.department_id === id)

  return (
    <>
      <Link to="/departments" className="mb-4 inline-flex items-center gap-1.5 text-[13px] text-fg-3 hover:text-fg"><ArrowLeft className="h-3.5 w-3.5" /> All departments</Link>
      <PageHeader
        title={dept?.name ?? id}
        eyebrow={dept && <RiskBadge level={dept.risk_level} />}
        description={dept ? `${TYPE_LABEL[dept.department_type] ?? dept.department_type} · ${dept.total_beds} beds` : undefined}
      />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {dept ? (
          <>
            <Stat label="Occupancy" value={fmt.pct(dept.occupancy_pct)} level={dept.risk_level} />
            <Stat label="Occupied" value={dept.occupied} />
            <Stat label="Available" value={dept.available} level={dept.available <= 2 ? 'CRITICAL' : undefined} />
            <Stat label="Reserved / maintenance" value={`${dept.reserved} / ${dept.maintenance}`} />
          </>
        ) : Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[110px] rounded-2xl" />)}
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader title="Bed map" icon={<BedDouble className="h-4 w-4" />} subtitle="Every physical bed and its current state" />
          <div className="p-5">
            {beds.data ? <BedGrid beds={beds.data.data} /> : beds.error ? <ErrorState error={beds.error} /> : <Skeleton className="h-40" />}
          </div>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader title="Current admissions" subtitle={admissions.data ? `${admissions.data.meta.total} active` : undefined} />
          <div className="max-h-[460px] overflow-y-auto p-2">
            {admissions.data?.data.map((a) => (
              <div key={a.admission_id} className="flex items-center justify-between rounded-lg px-3 py-2.5 hover:bg-surface-2">
                <div>
                  <div className="font-mono text-[12.5px] text-fg">{a.bed_id ?? '—'}</div>
                  <div className="text-[12px] text-fg-3">Admitted {fmt.ago(a.admitted_at)}</div>
                </div>
                <div className="flex items-center gap-2">
                  {a.emergency && <Badge tone="moderate">Emergency</Badge>}
                  <Badge tone={a.severity === 'CRITICAL' ? 'critical' : a.severity === 'HIGH' ? 'high' : 'neutral'}>{fmt.title(a.severity)}</Badge>
                </div>
              </div>
            )) ?? <Skeleton className="m-3 h-40" />}
          </div>
        </Card>
      </div>
    </>
  )
}
