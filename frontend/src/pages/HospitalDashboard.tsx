import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, ArrowRight, BedDouble, DoorOpen, HeartPulse, Siren, Users } from 'lucide-react'
import { analyticsApi } from '../api/analytics'
import { useAsync } from '../lib/useAsync'
import { fmt, riskFromPct, riskHex } from '../lib/format'
import { Card, CardHeader, EmptyState, ErrorState, Meter, PageHeader, RiskBadge, Segmented, Skeleton, Stat } from '../ui/primitives'
import { AreaTrend, HBars, LineTrend, StackedBars } from '../charts/TrendChart'
import { C } from '../charts/palette'
import { CommandCenter } from '../components/command/CommandCenter'
import { useAuth } from '../context/AuthContext'

export default function HospitalDashboard() {
  const [days, setDays] = useState(60)
  const overview = useAsync(() => analyticsApi.overview(), [], 60_000)
  const daily = useAsync(() => analyticsApi.daily(days), [days])
  const mix = useAsync(() => analyticsApi.diagnosisMix(30), [])

  const o = overview.data
  const k = o?.kpis
  const { hasPermission } = useAuth()

  return (
    <>
      <PageHeader
        title="Hospital dashboard"
        description="Live bed state and admission activity across every department. All figures come from the operational database."
        actions={
          <Segmented
            value={days}
            onChange={setDays}
            options={[
              { value: 30, label: '30 days' },
              { value: 60, label: '60 days' },
              { value: 120, label: '120 days' },
            ]}
          />
        }
      />

      {overview.error ? (
        <Card><ErrorState error={overview.error} onRetry={overview.reload} /></Card>
      ) : o && !o.has_data ? (
        <Card>
          <EmptyState
            title="No operational data yet"
            body={<>Seed the demo hospital with <code className="font-mono text-brand">python scripts/seed_operational_data.py --reset</code> from <code className="font-mono">backend/</code>.</>}
          />
        </Card>
      ) : (
        <>
        {o && hasPermission('alerts.read') && <CommandCenter overview={o} />}
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
          {k ? (
            <>
              <Stat label="Inpatients" icon={<Users className="h-4 w-4" />} value={fmt.int(k.active_inpatients)} hint={`${fmt.pct(k.hospital_occupancy_pct)} of usable beds`} />
              <Stat label="ICU occupancy" icon={<HeartPulse className="h-4 w-4" />} value={fmt.pct(k.icu_occupancy_pct)} level={riskFromPct(k.icu_occupancy_pct)} hint={`${o!.groups.icu.occupied} of ${o!.groups.icu.usable_beds} beds`} />
              <Stat label="ICU beds free" icon={<BedDouble className="h-4 w-4" />} value={fmt.int(k.icu_available_beds)} level={k.icu_available_beds <= 2 ? 'CRITICAL' : undefined} hint="available now" />
              <Stat label="Emergency (24h)" icon={<Siren className="h-4 w-4" />} value={fmt.int(k.emergency_admissions_24h)} hint={`of ${k.admissions_24h} admissions`} />
              <Stat label="Admissions (24h)" icon={<Activity className="h-4 w-4" />} value={fmt.int(k.admissions_24h)} hint="all departments" />
              <Stat label="Discharges (24h)" icon={<DoorOpen className="h-4 w-4" />} value={fmt.int(k.discharges_24h)} hint={`net ${k.admissions_24h - k.discharges_24h >= 0 ? '+' : ''}${k.admissions_24h - k.discharges_24h}`} />
            </>
          ) : (
            Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-[118px] rounded-2xl" />)
          )}
        </div>
        </>
      )}

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Admission trend" subtitle="Daily admissions with the 7-day average" />
          <div className="p-3 pt-4">
            {daily.data ? (
              <LineTrend
                data={daily.data.data}
                series={[
                  { key: 'total_admissions', name: 'Admissions', color: C.brand },
                  { key: 'rolling_7_day_avg', name: '7-day average', color: C.violet },
                  { key: 'discharges', name: 'Discharges', color: C.pink },
                ]}
              />
            ) : daily.error ? <ErrorState error={daily.error} onRetry={daily.reload} /> : <Skeleton className="m-2 h-[260px]" />}
          </div>
        </Card>
        <Card>
          <CardHeader title="Department load" subtitle="Occupied share of usable beds" action={<Link to="/departments" className="flex items-center gap-1 text-[12.5px] text-brand hover:underline">Details <ArrowRight className="h-3 w-3" /></Link>} />
          <div className="space-y-3.5 p-5">
            {o?.departments.map((d) => (
              <Link to={`/departments/${d.department_id}`} key={d.department_id} className="block group">
                <div className="mb-1.5 flex items-center justify-between text-[13px]">
                  <span className="text-fg-2 group-hover:text-fg">{d.name}</span>
                  <span className="num flex items-center gap-2">
                    <span className="text-fg-3">{d.occupied}/{d.total_beds - d.maintenance}</span>
                    <span className="w-11 text-right font-semibold" style={{ color: riskHex[d.risk_level] }}>{fmt.pct(d.occupancy_pct)}</span>
                  </span>
                </div>
                <Meter value={d.occupancy_pct} level={d.risk_level} />
              </Link>
            )) ?? Array.from({ length: 7 }).map((_, i) => <Skeleton key={i} className="h-7" />)}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="ICU occupancy trend" subtitle="End-of-day occupied ICU beds as a share of ICU capacity" action={o && <RiskBadge level={o.groups.icu.risk_level} />} />
          <div className="p-3 pt-4">
            {daily.data ? (
              <AreaTrend data={daily.data.data} unit="%" refLine={{ y: 85, label: 'high-risk line 85%' }} series={[{ key: 'icu_occupancy_pct', name: 'ICU occupancy', color: C.pink }]} />
            ) : <Skeleton className="m-2 h-[260px]" />}
          </div>
        </Card>
        <Card>
          <CardHeader title="Emergency vs planned admissions" subtitle="Daily admissions by type" />
          <div className="p-3 pt-4">
            {daily.data ? (
              <StackedBars
                data={daily.data.data.map((r) => ({ date: r.date, emergency: r.emergency_admissions, planned: r.total_admissions - r.emergency_admissions }))}
                series={[
                  { key: 'planned', name: 'Planned / transfer', color: C.blue },
                  { key: 'emergency', name: 'Emergency', color: C.amber },
                ]}
              />
            ) : <Skeleton className="m-2 h-[260px]" />}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Admissions by diagnosis group" subtitle="Last 30 days, operational categories only" />
          <div className="p-3 pt-4">
            {mix.data ? (
              <HBars data={mix.data.data.slice(0, 10).map((r) => ({ ...r }))} labelKey="diagnosis_category" valueKey="admissions" height={300} colorFor={() => C.violet} />
            ) : <Skeleton className="m-2 h-[300px]" />}
          </div>
        </Card>
        <Card>
          <CardHeader title="Bed utilisation" subtitle="Ward census and occupancy outside ICU" />
          <div className="p-3 pt-4">
            {daily.data ? (
              <AreaTrend data={daily.data.data} unit="%" series={[{ key: 'ward_occupancy_pct', name: 'Ward occupancy', color: C.brand }]} height={300} />
            ) : <Skeleton className="m-2 h-[300px]" />}
          </div>
        </Card>
      </div>
    </>
  )
}
