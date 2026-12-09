import type { ReactNode } from 'react'


interface TipPayload {
  name?: string
  value?: number | string | [number, number]
  color?: string
  dataKey?: string | number
}

export function ChartTooltip({
  active,
  payload,
  label,
  labelFormatter,
  valueFormatter,
}: {
  active?: boolean
  payload?: TipPayload[]
  label?: string | number
  labelFormatter?: (l: string) => ReactNode
  valueFormatter?: (v: number, name?: string) => ReactNode
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-line-strong bg-surface-2/95 px-3 py-2 text-[12px] shadow-xl backdrop-blur">
      <div className="mb-1 font-medium text-fg">{labelFormatter ? labelFormatter(String(label)) : label}</div>
      {payload
        .filter((p) => p.value !== null && p.value !== undefined)
        .map((p) => (
          <div key={String(p.dataKey)} className="flex items-center gap-2 text-fg-2">
            <span className="h-2 w-2 rounded-full" style={{ background: p.color }} />
            <span>{p.name}</span>
            <span className="num ml-auto pl-4 font-medium text-fg">
              {Array.isArray(p.value)
                ? `${p.value[0].toFixed(1)} – ${p.value[1].toFixed(1)}`
                : valueFormatter && typeof p.value === 'number'
                  ? valueFormatter(p.value, p.name)
                  : typeof p.value === 'number'
                    ? p.value.toLocaleString('en-IN', { maximumFractionDigits: 1 })
                    : p.value}
            </span>
          </div>
        ))}
    </div>
  )
}
