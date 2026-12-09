export const C = {
  grid: 'rgba(148,163,184,0.10)',
  axis: '#687389',
  brand: '#2dd4bf',
  violet: '#818cf8',
  pink: '#f472b6',
  amber: '#facc15',
  blue: '#60a5fa',
  red: '#f87171',
}

export const axisProps = {
  stroke: C.axis,
  tick: { fill: C.axis, fontSize: 11 },
  tickLine: false,
  axisLine: false,
} as const
