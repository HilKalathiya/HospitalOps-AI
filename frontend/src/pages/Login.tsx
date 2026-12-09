import { FormEvent, useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, BedDouble, Bot, LineChart, Lock } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { apiClient, ApiClientError } from '../api/client'
import { Logo } from '../layout/AppShell'
import { Button, Field } from '../ui/primitives'

/** Local demo accounts created by the backend on first start (see app/main.py). */
const DEMO_ACCOUNTS = [
  { label: 'Administrator', email: 'admin@hospitalops.local', password: 'adminpassword123' },
  { label: 'Operations manager', email: 'manager@hospitalops.local', password: 'managerpassword123' },
  { label: 'Doctor (ER)', email: 'doctor@hospitalops.local', password: 'doctorpassword123' },
]
const SHOW_DEMO = import.meta.env.VITE_SHOW_DEMO_ACCOUNTS !== 'false'

const FEATURES = [
  { icon: BedDouble, title: 'Live bed and ICU status', body: 'Occupancy, risk level and free beds for every department.' },
  { icon: LineChart, title: 'Backtested forecasts', body: 'Models trained on this hospital and scored before they are shown.' },
  { icon: Bot, title: 'Copilot with a paper trail', body: 'Every answer lists the tools it ran and the data it used.' },
]

export function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const { isAuthenticated, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || '/'

  if (isAuthenticated) return <Navigate to={from} replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      const res = await apiClient.post<{ access_token: string }>('/auth/login', { email, password })
      await login(res.access_token)
      navigate(from, { replace: true })
    } catch (err) {
      const detail = err instanceof ApiClientError ? err.apiError?.detail : null
      setError(typeof detail === 'string' ? detail : err instanceof ApiClientError ? err.message : 'Could not reach the server.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden flex-col justify-between overflow-hidden border-r border-line p-12 lg:flex">
        <div className="pointer-events-none absolute -left-40 -top-40 h-[520px] w-[520px] rounded-full bg-brand/10 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-48 right-0 h-[460px] w-[460px] rounded-full bg-brand-2/10 blur-3xl" />
        <Logo />
        <div className="relative max-w-lg">
          <h1 className="text-[38px] font-semibold leading-tight tracking-tight">See the bed crunch coming, and plan for it.</h1>
          <p className="mt-4 text-[15px] text-fg-2">Hospital operations in one place: live capacity, forecasts, what-if scenarios and a response planner.</p>
          <div className="mt-10 space-y-5">
            {FEATURES.map((f) => (
              <div key={f.title} className="flex gap-4">
                <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-line bg-surface-2 text-brand"><f.icon className="h-5 w-5" /></div>
                <div>
                  <div className="text-[14.5px] font-medium">{f.title}</div>
                  <div className="text-[13.5px] text-fg-3">{f.body}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
        <p className="relative text-[12px] text-fg-3">Decision support only. No change is made to hospital systems without a person approving it.</p>
      </div>

      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden"><Logo /></div>
          <h2 className="text-[22px] font-semibold tracking-tight">Sign in</h2>
          <p className="mt-1 text-[13.5px] text-fg-3">Use your hospital account.</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            <Field label="Email"><input className="input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <Field label="Password"><input className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            {error && <p className="rounded-lg border border-risk-critical/30 bg-risk-critical/10 px-3 py-2 text-[13px] text-risk-critical">{error}</p>}
            <Button type="submit" variant="primary" className="w-full" loading={busy} icon={!busy && <Lock className="h-4 w-4" />}>Continue</Button>
          </form>
          {SHOW_DEMO && (
            <div className="mt-8">
              <div className="label mb-2">Local demo accounts</div>
              <div className="space-y-1.5">
                {DEMO_ACCOUNTS.map((a) => (
                  <button
                    key={a.email}
                    type="button"
                    onClick={() => { setEmail(a.email); setPassword(a.password); setError(null) }}
                    className="flex w-full items-center justify-between rounded-lg border border-line bg-surface-2 px-3 py-2 text-left text-[13px] transition hover:border-line-strong"
                  >
                    <span><span className="font-medium">{a.label}</span> <span className="text-fg-3">{a.email}</span></span>
                    <ArrowRight className="h-3.5 w-3.5 text-fg-3" />
                  </button>
                ))}
              </div>
              <p className="mt-2 text-[11.5px] text-fg-3">Fills the form only; you still sign in through the API. Hide with VITE_SHOW_DEMO_ACCOUNTS=false.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
