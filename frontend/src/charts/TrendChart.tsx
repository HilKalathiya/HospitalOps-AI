import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt } from '../lib/format'
import { axisProps, C } from './palette'
import { ChartTooltip } from './theme'

type Row = object

export interface Series {
  key: string
  name: string
  color: string
}

export function AreaTrend({ data, series, height = 260, unit, refLine }: { data: Row[]; series: Series[]; height?: number; unit?: string; refLine?: { y: number; label: string } }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 10, right: 8, left: -12, bottom: 0 }}>
        <defs>
          {series.map((s) => (
            <linearGradient key={s.key} id={`g-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity={0.35} />
              <stop offset="100%" stopColor={s.color} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="date" {...axisProps} tickFormatter={fmt.day} minTickGap={28} />
        <YAxis {...axisProps} width={44} unit={unit} />
        <Tooltip content={<ChartTooltip labelFormatter={fmt.weekday} valueFormatter={(v) => (unit ? `${v.toFixed(1)}${unit}` : v.toLocaleString('en-IN', { maximumFractionDigits: 1 }))} />} />
        {refLine && <ReferenceLine y={refLine.y} stroke={C.red} strokeDasharray="4 4" label={{ value: refLine.label, fill: C.red, fontSize: 10, position: 'insideTopLeft' }} />}
        {series.map((s) => (
          <Area key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2} fill={`url(#g-${s.key})`} connectNulls />
        ))}
        {series.length > 1 && <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: C.axis }} />}
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function LineTrend({ data, series, height = 260 }: { data: Row[]; series: Series[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 10, right: 8, left: -12, bottom: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="date" {...axisProps} tickFormatter={fmt.day} minTickGap={28} />
        <YAxis {...axisProps} width={44} />
        <Tooltip content={<ChartTooltip labelFormatter={fmt.weekday} />} />
        {series.map((s) => (
          <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2} dot={false} connectNulls />
        ))}
        <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: C.axis }} />
      </LineChart>
    </ResponsiveContainer>
  )
}

export function HBars({ data, labelKey, valueKey, height = 260, colorFor, unit }: { data: Row[]; labelKey: string; valueKey: string; height?: number; colorFor?: (row: Row) => string; unit?: string }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }} barSize={14}>
        <CartesianGrid stroke={C.grid} horizontal={false} />
        <XAxis type="number" {...axisProps} unit={unit} />
        <YAxis type="category" dataKey={labelKey} {...axisProps} width={130} />
        <Tooltip cursor={{ fill: 'rgba(148,163,184,0.06)' }} content={<ChartTooltip valueFormatter={(v) => (unit ? `${v}${unit}` : String(v))} />} />
        <Bar dataKey={valueKey} radius={[0, 6, 6, 0]} name={valueKey.replace(/_/g, ' ')}>
          {data.map((row, i) => (
            <Cell key={i} fill={colorFor ? colorFor(row) : C.brand} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

export function StackedBars({ data, series, height = 260 }: { data: Row[]; series: Series[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 10, right: 8, left: -12, bottom: 0 }} barSize={10}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="date" {...axisProps} tickFormatter={fmt.day} minTickGap={28} />
        <YAxis {...axisProps} width={44} />
        <Tooltip cursor={{ fill: 'rgba(148,163,184,0.06)' }} content={<ChartTooltip labelFormatter={fmt.weekday} />} />
        {series.map((s, i) => (
          <Bar key={s.key} dataKey={s.key} name={s.name} stackId="a" fill={s.color} radius={i === series.length - 1 ? [4, 4, 0, 0] : 0} />
        ))}
        <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: C.axis }} />
      </BarChart>
    </ResponsiveContainer>
  )
}
