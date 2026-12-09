import { useMemo, useState } from 'react'
import { bedsApi, type BedResponse } from '../api/beds'
import { analyticsApi } from '../api/analytics'
import { useAsync } from '../lib/useAsync'
import { cn } from '../lib/utils'
import { Card, CardHeader, ErrorState, PageHeader, Segmented, Skeleton } from '../ui/primitives'

const STATUS_STYLE: Record<BedResponse['status'], string> = {
  OCCUPIED: 'border-chart-2/40 bg-chart-2/20 text-chart-2',
  AVAILABLE: 'border-risk-low/40 bg-risk-low/15 text-risk-low',
  RESERVED: 'border-risk-moderate/40 bg-risk-moderate/15 text-risk-moderate',
  MAINTENANCE: 'border-line bg-surface-3 text-fg-3',
}

export function BedGrid({ beds }: { beds: BedResponse[] }) {
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(64px,1fr))] gap-2">
      {beds.map((b) => (
        <div
          key={b.bed_id}
          title={`${b.bed_id} · ${b.status.toLowerCase()}${b.room ? ` · room ${b.room}` : ''}`}
          className={cn('rounded-lg border px-2 py-2 text-center font-mono text-[11px] transition hover:scale-[1.04]', STATUS_STYLE[b.status])}
        >
          {b.bed_id.split('-').pop()}
        </div>
      ))}
    </div>
  )
}

function Legend() {
  return (
    <div className="flex flex-wrap gap-3 text-[12px] text-fg-3">
      {(Object.keys(STATUS_STYLE) as BedResponse['status'][]).map((s) => (
        <span key={s} className="flex items-center gap-1.5">
          <span className={cn('h-3 w-3 rounded border', STATUS_STYLE[s])} /> {s.charAt(0) + s.slice(1).toLowerCase()}
        </span>
      ))}
    </div>
  )
}

export default function BedBoard() {
  const [status, setStatus] = useState<'ALL' | BedResponse['status']>('ALL')
  const beds = useAsync(() => bedsApi.list({ page_size: 500 }), [], 60_000)
  const overview = useAsync(() => analyticsApi.overview(), [])
  const byDept = useMemo(() => {
    const m = new Map<string, BedResponse[]>()
    for (const b of beds.data?.data ?? []) {
      if (status !== 'ALL' && b.status !== status) continue
      m.set(b.department_id, [...(m.get(b.department_id) ?? []), b])
    }
    return m
  }, [beds.data, status])
  const names = Object.fromEntries((overview.data?.departments ?? []).map((d) => [d.department_id, d.name]))

  return (
    <>
      <PageHeader
        title="Bed board"
        description="Every bed in the hospital, grouped by department. Refreshes every minute."
        actions={
          <Segmented
            value={status}
            onChange={setStatus}
            options={[
              { value: 'ALL', label: 'All' },
              { value: 'AVAILABLE', label: 'Available' },
              { value: 'OCCUPIED', label: 'Occupied' },
              { value: 'RESERVED', label: 'Reserved' },
              { value: 'MAINTENANCE', label: 'Maintenance' },
            ]}
          />
        }
      />
      <div className="mb-4"><Legend /></div>
      {beds.error ? (
        <Card><ErrorState error={beds.error} onRetry={beds.reload} /></Card>
      ) : !beds.data ? (
        <Skeleton className="h-96 rounded-2xl" />
      ) : (
        <div className="space-y-4">
          {[...byDept.entries()].map(([dept, list]) => (
            <Card key={dept}>
              <CardHeader title={names[dept] ?? dept} subtitle={`${list.length} beds shown`} />
              <div className="p-5"><BedGrid beds={list} /></div>
            </Card>
          ))}
        </div>
      )}
    </>
  )
}
