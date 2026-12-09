import { useEffect, useMemo, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { BellRing, Bot, ChevronsLeft, LogOut, Menu, Search, X } from 'lucide-react'
import { cn } from '../lib/utils'
import { useAuth } from '../context/AuthContext'
import { NAV } from './nav'
import { analyticsApi } from '../api/analytics'
import { approvalsApi } from '../api/approvals'
import { useAsync } from '../lib/useAsync'
import { useLiveFeed, useOnAlertsChanged } from '../lib/liveFeed'
import { RiskBadge } from '../ui/primitives'
import { fmt } from '../lib/format'
import { CommandPalette } from './CommandPalette'

export function Logo({ compact }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="relative grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-brand to-brand-2 text-white shadow-glow">
        <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" stroke="currentColor" strokeWidth={2.6} strokeLinecap="round">
          <path d="M3 12h4l2-5 4 10 2-5h6" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight">
          <div className="text-[15px] font-semibold tracking-tight">HospitalOps</div>
          <div className="text-[10.5px] font-medium uppercase tracking-[0.14em] text-fg-3">Operations AI</div>
        </div>
      )}
    </div>
  )
}

export function AppShell() {
  const { user, logout, hasPermission } = useAuth()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const status = useAsync(() => analyticsApi.overview(), [], 60_000)
  const canSeeAlerts = hasPermission('alerts.read')
  const alertFeed = useAsync(() => (canSeeAlerts ? approvalsApi.alerts('OPEN') : Promise.resolve(undefined)), [canSeeAlerts], 60_000)
  const openAlerts = alertFeed.data?.length
  useOnAlertsChanged(alertFeed.reload)
  const live = useLiveFeed(canSeeAlerts)

  useEffect(() => {
    setMobileOpen(false)
  }, [location.pathname])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((o) => !o)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const groups = useMemo(
    () =>
      NAV.map((g) => ({
        ...g,
        items: g.items.filter((i) => !i.permission || hasPermission(i.permission) || user?.role === 'ADMIN'),
      })).filter((g) => g.items.length),
    [hasPermission, user],
  )

  const sidebar = (
    <aside
      className={cn(
        'flex h-full flex-col border-r border-line bg-surface transition-[width] duration-200',
        collapsed ? 'w-[72px]' : 'w-[248px]',
      )}
    >
      <div className="flex h-16 items-center justify-between px-4">
        <Logo compact={collapsed} />
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="hidden rounded-md p-1.5 text-fg-3 hover:bg-surface-2 hover:text-fg lg:block"
          aria-label="Collapse sidebar"
        >
          <ChevronsLeft className={cn('h-4 w-4 transition', collapsed && 'rotate-180')} />
        </button>
      </div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-2">
        {groups.map((g) => (
          <div key={g.label}>
            {!collapsed && <div className="label mb-1.5 px-2">{g.label}</div>}
            <ul className="space-y-0.5">
              {g.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === '/'}
                    title={collapsed ? item.label : undefined}
                    className={({ isActive }) =>
                      cn(
                        'group relative flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13.5px] font-medium transition',
                        isActive ? 'bg-brand/[0.08] text-brand' : 'text-fg-2 hover:bg-surface-2 hover:text-fg',
                        collapsed && 'justify-center',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && <span className="absolute left-0 top-1.5 h-[calc(100%-12px)] w-[3px] rounded-r bg-brand" />}
                        <item.icon className={cn('h-[18px] w-[18px] shrink-0', isActive ? 'text-brand' : 'text-fg-3 group-hover:text-fg-2')} />
                        {!collapsed && item.label}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="border-t border-line p-3">
        <div className={cn('flex items-center gap-3 rounded-lg p-2', collapsed && 'justify-center')}>
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-surface-3 text-[12px] font-semibold">
            {user?.name?.split(' ').map((p) => p[0]).slice(0, 2).join('') ?? '?'}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="truncate text-[13px] font-medium">{user?.name}</div>
              <div className="truncate text-[11px] text-fg-3">{fmt.title(user?.role ?? '')}</div>
            </div>
          )}
          {!collapsed && (
            <button onClick={() => logout()} className="rounded-md p-1.5 text-fg-3 hover:bg-surface-2 hover:text-fg" aria-label="Sign out">
              <LogOut className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </aside>
  )

  return (
    <div className="flex h-full">
      <div className="hidden h-full lg:block">{sidebar}</div>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <div className="relative h-full w-[248px]">{sidebar}</div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-surface/95 px-4 backdrop-blur lg:px-8">
          <button className="rounded-md p-2 text-fg-2 hover:bg-surface-2 lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu">
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <button
            onClick={() => setPaletteOpen(true)}
            className="flex h-9 w-full max-w-md items-center gap-2 rounded-lg border border-line bg-surface-2/70 px-3 text-[13px] text-fg-3 transition hover:border-line-strong"
          >
            <Search className="h-4 w-4" />
            <span className="flex-1 text-left">Search pages or ask the copilot…</span>
            <kbd className="hidden rounded border border-line bg-surface-3 px-1.5 py-0.5 font-mono text-[10px] sm:block">Ctrl K</kbd>
          </button>
          <div className="ml-auto flex items-center gap-3">
            {status.data && (
              <button
                onClick={() => navigate('/')}
                className="hidden items-center gap-2 rounded-lg border border-line bg-surface-2/70 px-3 py-1.5 text-[12.5px] md:flex"
                title={`Updated ${fmt.ago(status.data.as_of)}`}
              >
                <span
                  className="relative flex h-2 w-2"
                  title={live === 'live' ? 'Live updates on' : 'Live updates off: refreshing every minute'}
                >
                  {live === 'live' && (
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand opacity-50" />
                  )}
                  <span className={`relative inline-flex h-2 w-2 rounded-full ${live === 'live' ? 'bg-brand' : 'bg-fg-3/50'}`} />
                </span>
                <span className="text-fg-2">Hospital</span>
                <RiskBadge level={status.data.overall_risk} />
                <span className="num text-fg-3">ICU {fmt.pct(status.data.kpis.icu_occupancy_pct)}</span>
              </button>
            )}
            {openAlerts !== undefined && (
              <button
                onClick={() => navigate('/approvals')}
                className="relative grid h-9 w-9 place-items-center rounded-lg border border-line bg-surface-2/70 text-fg-2 hover:text-fg"
                title={openAlerts ? `${openAlerts} open alert${openAlerts === 1 ? '' : 's'}` : 'No open alerts'}
                aria-label="Alerts"
              >
                <BellRing className="h-4 w-4" />
                {openAlerts > 0 && (
                  <span className="num absolute -right-1.5 -top-1.5 grid h-4 min-w-4 place-items-center rounded-full bg-risk-critical px-1 text-[10px] font-bold text-white">
                    {openAlerts}
                  </span>
                )}
              </button>
            )}
            <button
              onClick={() => navigate('/copilot')}
              className="flex h-9 items-center gap-2 rounded-lg bg-brand px-3 text-[13px] font-semibold text-white hover:bg-brand-2"
            >
              <Bot className="h-4 w-4" />
              <span className="hidden sm:inline">Ask copilot</span>
            </button>
          </div>
        </header>
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1480px] px-4 py-6 lg:px-8 lg:py-8">
            <Outlet />
          </div>
        </main>
      </div>
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  )
}
