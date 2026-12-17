import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const esbuild = require('esbuild')
const React = require('react')
const { renderToString } = require('react-dom/server')

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

/** Bundle a TS/TSX module with esbuild and load it in Node (SSR only, no DOM). */
function load(rel) {
  const res = esbuild.buildSync({
    entryPoints: [path.resolve(root, rel)],
    bundle: true,
    write: false,
    format: 'cjs',
    target: 'node18',
    jsx: 'automatic',
    define: { 'import.meta.env': '{}' },
    external: ['react', 'react-dom', 'react/jsx-runtime', 'lucide-react', 'react-router-dom', 'recharts'],
    logLevel: 'silent',
  })
  const mod = { exports: {} }
  new Function('require', 'module', 'exports', res.outputFiles[0].text)(require, mod, mod.exports)
  return mod.exports
}

const html = (el) => renderToString(el)

// ── Risk bands must match the backend (app/services/analytics.py: 75/85/95) ──
const { riskFromPct, fmt } = load('src/lib/format.ts')

test('riskFromPct uses the same 75/85/95 bands as the backend', () => {
  assert.equal(riskFromPct(null), 'UNKNOWN')
  assert.equal(riskFromPct(Number.NaN), 'UNKNOWN')
  assert.equal(riskFromPct(74.9), 'LOW')
  assert.equal(riskFromPct(75), 'MODERATE')
  assert.equal(riskFromPct(85), 'HIGH')
  assert.equal(riskFromPct(95), 'CRITICAL')
  assert.equal(riskFromPct(130), 'CRITICAL')
})

test('formatters show a dash for missing values instead of inventing zero', () => {
  assert.equal(fmt.int(null), '—')
  assert.equal(fmt.pct(undefined), '—')
  assert.equal(fmt.dec(null), '—')
  assert.equal(fmt.pct(87.25, 1), '87.3%')
  assert.equal(fmt.title('OPERATIONS_MANAGER'), 'Operations Manager')
})

// ── Primitives ────────────────────────────────────────────────────────────────
const ui = load('src/ui/primitives.tsx')

test('RiskBadge renders a readable label and the matching tone', () => {
  const out = html(React.createElement(ui.RiskBadge, { level: 'CRITICAL' }))
  assert.match(out, /Critical/)
  assert.match(out, /text-risk-critical/)
})

test('ErrorState shows the real error message, not placeholder data', () => {
  const out = html(React.createElement(ui.ErrorState, { error: new Error('Mongo is down') }))
  assert.match(out, /Could not load this data/)
  assert.match(out, /Mongo is down/)
})

test('Meter clamps values to 0..100', () => {
  assert.match(html(React.createElement(ui.Meter, { value: 140, level: 'HIGH' })), /width:100%/)
  assert.match(html(React.createElement(ui.Meter, { value: -5 })), /width:0%/)
})

// ── Copilot answer rendering is injection-safe ───────────────────────────────
const { RichText } = load('src/pages/Copilot.tsx')

test('copilot RichText escapes HTML and renders bold and bullet lists', () => {
  const out = html(
    React.createElement(RichText, {
      text: 'ICU is **92%** full <img src=x onerror=alert(1)>\n\n- Open 2 surge beds\n- Delay elective surgery',
    }),
  )
  assert.ok(!out.includes('<img'), 'raw HTML must not be rendered')
  assert.match(out, /&lt;img/)
  assert.match(out, /<strong[^>]*>92%<\/strong>/)
  assert.equal((out.match(/<li/g) || []).length, 2)
})

// ── Every sidebar link has a route ────────────────────────────────────────────
test('every navigation item points at a route defined in App.tsx', () => {
  const app = fs.readFileSync(path.resolve(root, 'src/App.tsx'), 'utf8')
  const nav = fs.readFileSync(path.resolve(root, 'src/layout/nav.ts'), 'utf8')
  const routes = new Set([...app.matchAll(/path="([^"]+)"/g)].map((m) => '/' + m[1].replace(/^\//, '')))
  routes.add('/') // index route
  const links = [...nav.matchAll(/to: '([^']+)'/g)].map((m) => m[1])
  assert.ok(links.length >= 10)
  for (const l of links) assert.ok(routes.has(l), `no route for ${l}`)
})

// ── No fabricated benchmark tables left in the bundle ─────────────────────────
test('model lab reads the real benchmark report, not hard-coded numbers', () => {
  assert.equal(fs.existsSync(path.resolve(root, 'src/data/benchmarkData.ts')), false)
  const models = fs.readFileSync(path.resolve(root, 'src/pages/Models.tsx'), 'utf8')
  assert.match(models, /forecastApi\.getBenchmarks/)
})

// ── Approvals: backend MEDIUM maps onto the UI MODERATE band; nav entry is permission-gated ──
test('approvals severity mapping and nav gating', () => {
  const { severityLevel } = load('src/api/approvals.ts')
  assert.equal(severityLevel('MEDIUM'), 'MODERATE')
  assert.equal(severityLevel('CRITICAL'), 'CRITICAL')
  const { NAV } = load('src/layout/nav.ts')
  const item = NAV.flatMap((g) => g.items).find((i) => i.to === '/approvals')
  assert.equal(item.permission, 'alerts.read')
})

// ── Live feed: URL, reconnect backoff, which events refresh the alert views ──
test('live feed url, backoff and event filter', () => {
  const { liveUrl, backoffMs, changesAlerts } = load('src/lib/liveFeed.ts')
  assert.equal(liveUrl('/api/v1', { protocol: 'https:', host: 'ops.example' }), 'wss://ops.example/api/v1/live/ws')
  assert.equal(liveUrl('/api/v1/', { protocol: 'http:', host: 'localhost:5173' }), 'ws://localhost:5173/api/v1/live/ws')
  assert.equal(liveUrl('https://api.example/api/v1', { protocol: 'http:', host: 'x' }), 'wss://api.example/api/v1/live/ws')
  assert.deepEqual([0, 1, 2, 10].map(backoffMs), [1000, 2000, 4000, 30000])
  assert.equal(changesAlerts('recommendation.created'), true)
  assert.equal(changesAlerts('alert.acknowledged'), true)
  assert.equal(changesAlerts('ping'), false)
  assert.equal(changesAlerts(undefined), false)
})

// ── Background jobs: poll quickly, then back off ──
test('job poll delay backs off to 2 s', () => {
  const { pollDelayMs } = load('src/api/jobs.ts')
  assert.deepEqual([0, 1, 2, 3, 9].map(pollDelayMs), [250, 500, 1000, 2000, 2000])
})
