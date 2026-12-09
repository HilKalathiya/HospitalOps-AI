import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { patientsApi } from '../api/patients'
import { analyticsApi } from '../api/analytics'
import { useAsync } from '../lib/useAsync'
import { fmt } from '../lib/format'
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Segmented, Skeleton } from '../ui/primitives'

const SEVERITY_TONE = { LOW: 'neutral', MEDIUM: 'brand', HIGH: 'high', CRITICAL: 'critical' } as const

export default function Admissions() {
  const [status, setStatus] = useState<'ADMITTED' | 'DISCHARGED' | ''>('ADMITTED')
  const [dept, setDept] = useState('')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  useEffect(() => {
    const t = setTimeout(() => {
      setQuery(search)
      setPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [search])

  const overview = useAsync(() => analyticsApi.overview(), [])
  const list = useAsync(
    () => patientsApi.list({ page, page_size: 25, status: status || undefined, department_id: dept || undefined, search: query || undefined }),
    [page, status, dept, query],
  )
  const names = Object.fromEntries((overview.data?.departments ?? []).map((d) => [d.department_id, d.name]))

  return (
    <>
      <PageHeader
        title="Admissions"
        description="Patients in the operational record. Clinical details are limited to the operational category and severity this system needs for capacity planning."
      />
      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" />
            <input className="input pl-9" placeholder="Search by name or patient ID" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <select className="input w-auto" value={dept} onChange={(e) => { setDept(e.target.value); setPage(1) }}>
            <option value="">All departments</option>
            {overview.data?.departments.map((d) => <option key={d.department_id} value={d.department_id}>{d.name}</option>)}
          </select>
          <Segmented value={status} onChange={(v) => { setStatus(v); setPage(1) }} options={[{ value: 'ADMITTED', label: 'In hospital' }, { value: 'DISCHARGED', label: 'Discharged' }, { value: '', label: 'All' }]} />
        </div>
        {list.error ? (
          <ErrorState error={list.error} onRetry={list.reload} />
        ) : !list.data ? (
          <div className="space-y-2 p-4">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
        ) : !list.data.data.length ? (
          <EmptyState title="No admissions match these filters" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[13.5px]">
              <thead>
                <tr className="border-b border-line text-left">
                  {['Patient', 'Department', 'Category', 'Severity', 'Admitted', 'Status'].map((h) => (
                    <th key={h} className="label px-4 py-3 font-semibold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {list.data.data.map((p) => (
                  <tr key={p.patient_id} className="border-b border-line/60 transition hover:bg-surface-2/60">
                    <td className="px-4 py-3">
                      <div className="font-medium text-fg">{p.name}</div>
                      <div className="font-mono text-[11.5px] text-fg-3">{p.patient_id}</div>
                    </td>
                    <td className="px-4 py-3 text-fg-2">{names[p.department_id ?? ''] ?? p.department_id}</td>
                    <td className="px-4 py-3 text-fg-2">{p.diagnosis_category ?? '—'}</td>
                    <td className="px-4 py-3">{p.severity ? <Badge tone={SEVERITY_TONE[p.severity]}>{fmt.title(p.severity)}</Badge> : '—'}</td>
                    <td className="num px-4 py-3 text-fg-2">{p.admitted_at ? fmt.dateTime(p.admitted_at) : '—'}</td>
                    <td className="px-4 py-3">
                      <Badge tone={p.admission_status === 'ADMITTED' ? 'brand' : 'neutral'}>{p.admission_status === 'ADMITTED' ? 'In hospital' : fmt.title(p.admission_status)}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {list.data && list.data.meta.pages > 1 && (
          <div className="flex items-center justify-between p-4 text-[13px] text-fg-3">
            <span className="num">{fmt.int(list.data.meta.total)} patients · page {page} of {list.data.meta.pages}</span>
            <div className="flex gap-2">
              <Button size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} icon={<ChevronLeft className="h-4 w-4" />}>Previous</Button>
              <Button size="sm" disabled={page >= list.data.meta.pages} onClick={() => setPage((p) => p + 1)}>Next <ChevronRight className="h-4 w-4" /></Button>
            </div>
          </div>
        )}
      </Card>
    </>
  )
}
