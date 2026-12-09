import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { OpsForecast } from '../api/analytics'
import { fmt } from '../lib/format'
import { axisProps, C } from './palette'
import { ChartTooltip } from './theme'

/** History + forecast with 80% band, optional capacity line. */
export function ForecastChart({ forecast, height = 280, historyDays = 28 }: { forecast: OpsForecast; height?: number; historyDays?: number }) {
  const hist = forecast.history.slice(-historyDays)
  const last = hist[hist.length - 1]
  const data = [
    ...hist.map((h) => ({ date: h.date, actual: h.value })),
    ...forecast.predictions.map((p) => ({
      date: p.date,
      forecast: p.value,
      band: [p.lower, p.upper] as [number, number],
    })),
  ] as { date: string; actual?: number; forecast?: number; band?: [number, number] }[]
  // Start the forecast line at the last observed point so the two lines connect.
  if (last) data[hist.length - 1] = { ...data[hist.length - 1], forecast: last.value, band: [last.value, last.value] }
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data} margin={{ top: 10, right: 8, left: -12, bottom: 0 }}>
        <defs>
          <linearGradient id="bandFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={C.violet} stopOpacity={0.35} />
            <stop offset="100%" stopColor={C.violet} stopOpacity={0.08} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="date" {...axisProps} tickFormatter={fmt.day} minTickGap={24} />
        <YAxis {...axisProps} width={44} domain={[0, (max: number) => Math.ceil(Math.max(max, forecast.capacity ?? 0) * 1.1)]} />
        <Tooltip content={<ChartTooltip labelFormatter={fmt.weekday} />} />
        <Area dataKey="band" name="80% range" stroke="none" fill="url(#bandFill)" isAnimationActive={false} />
        <Line dataKey="actual" name="Observed" stroke={C.brand} strokeWidth={2} dot={false} />
        <Line dataKey="forecast" name="Forecast" stroke={C.violet} strokeWidth={2} strokeDasharray="5 4" dot={{ r: 2.5, fill: C.violet }} />
        {last && <ReferenceLine x={last.date} stroke={C.axis} strokeDasharray="2 3" label={{ value: 'today', fill: C.axis, fontSize: 10, position: 'insideTopRight' }} />}
        {forecast.capacity ? (
          <ReferenceLine y={forecast.capacity} stroke={C.red} strokeDasharray="4 4" label={{ value: `capacity ${forecast.capacity}`, fill: C.red, fontSize: 10, position: 'insideTopLeft' }} />
        ) : null}
      </ComposedChart>
    </ResponsiveContainer>
  )
}
