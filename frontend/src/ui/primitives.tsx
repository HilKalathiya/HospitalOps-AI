import { ReactNode, ButtonHTMLAttributes, forwardRef } from 'react'
import { AlertTriangle, Inbox, Loader2, RefreshCw } from 'lucide-react'
import { cn } from '../lib/utils'
import { RiskLevel, riskBg, riskColor, fmt } from '../lib/format'

export function Card({ className, children, ...rest }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn('card', className)} {...rest}>
      {children}
    </div>
  )
}

export function CardHeader({
  title,
  subtitle,
  action,
  icon,
  className,
}: {
  title: ReactNode
  subtitle?: ReactNode
  action?: ReactNode
  icon?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex items-start justify-between gap-4 px-5 pt-5', className)}>
      <div className="flex min-w-0 items-start gap-3">
        {icon && (
          <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-line bg-surface-2 text-fg-2">
            {icon}
          </div>
        )}
        <div className="min-w-0">
          <h3 className="truncate text-[15px] font-semibold text-fg">{title}</h3>
          {subtitle && <p className="mt-0.5 text-[13px] text-fg-3">{subtitle}</p>}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'success'
const buttonStyles: Record<ButtonVariant, string> = {
  primary: 'bg-brand text-canvas hover:bg-brand/90 shadow-glow',
  secondary: 'border border-line bg-surface-2 text-fg hover:bg-surface-3 hover:border-line-strong',
  ghost: 'text-fg-2 hover:bg-surface-2 hover:text-fg',
  danger: 'border border-risk-critical/40 bg-risk-critical/10 text-risk-critical hover:bg-risk-critical/20',
  success: 'border border-risk-low/40 bg-risk-low/10 text-risk-low hover:bg-risk-low/20',
}

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; size?: 'sm' | 'md'; loading?: boolean; icon?: ReactNode }
>(function Button({ variant = 'secondary', size = 'md', loading, icon, className, children, disabled, ...rest }, ref) {
  return (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-50',
        size === 'sm' ? 'h-8 px-3 text-[13px]' : 'h-10 px-4 text-sm',
        buttonStyles[variant],
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : icon}
      {children}
    </button>
  )
})

export function Badge({
  children,
  tone = 'neutral',
  className,
}: {
  children: ReactNode
  tone?: 'neutral' | 'brand' | 'violet' | 'low' | 'moderate' | 'high' | 'critical'
  className?: string
}) {
  const tones = {
    neutral: 'border-line bg-surface-2 text-fg-2',
    brand: 'border-brand/30 bg-brand/10 text-brand',
    violet: 'border-brand-2/30 bg-brand-2/10 text-brand-2',
    low: 'border-risk-low/30 bg-risk-low/10 text-risk-low',
    moderate: 'border-risk-moderate/30 bg-risk-moderate/10 text-risk-moderate',
    high: 'border-risk-high/30 bg-risk-high/10 text-risk-high',
    critical: 'border-risk-critical/30 bg-risk-critical/10 text-risk-critical',
  }
  return (
    <span className={cn('inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-semibold', tones[tone], className)}>
      {children}
    </span>
  )
}

export function RiskBadge({ level, className }: { level: RiskLevel | string; className?: string }) {
  const l = (level || 'UNKNOWN') as RiskLevel
  const tone = l === 'UNKNOWN' ? 'neutral' : (l.toLowerCase() as 'low' | 'moderate' | 'high' | 'critical')
  return (
    <Badge tone={tone} className={className}>
      <span className={cn('h-1.5 w-1.5 rounded-full', riskBg[l])} />
      {fmt.title(l)}
    </Badge>
  )
}

export function Meter({ value, level, className }: { value: number | null; level?: RiskLevel; className?: string }) {
  const v = Math.max(0, Math.min(100, value ?? 0))
  return (
    <div className={cn('h-2 w-full overflow-hidden rounded-full bg-surface-3', className)}>
      <div
        className={cn('h-full rounded-full transition-[width] duration-700', riskBg[level ?? 'UNKNOWN'])}
        style={{ width: `${v}%` }}
      />
    </div>
  )
}

export function Stat({
  label,
  value,
  hint,
  level,
  icon,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  level?: RiskLevel
  icon?: ReactNode
}) {
  return (
    <Card className="card-pad animate-fade-up">
      <div className="flex items-center justify-between">
        <span className="label">{label}</span>
        {icon && <span className="text-fg-3">{icon}</span>}
      </div>
      <div className={cn('num mt-3 text-[28px] font-semibold leading-none tracking-tight', level ? riskColor[level] : 'text-fg')}>
        {value}
      </div>
      {hint && <div className="mt-2 text-[12.5px] text-fg-3">{hint}</div>}
    </Card>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('skeleton', className)} />
}

export function EmptyState({ title, body, action }: { title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center">
      <div className="grid h-11 w-11 place-items-center rounded-xl border border-line bg-surface-2 text-fg-3">
        <Inbox className="h-5 w-5" />
      </div>
      <div>
        <p className="font-medium text-fg">{title}</p>
        {body && <p className="mt-1 max-w-md text-sm text-fg-3">{body}</p>}
      </div>
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : String(error)
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-10 text-center">
      <div className="grid h-11 w-11 place-items-center rounded-xl border border-risk-critical/30 bg-risk-critical/10 text-risk-critical">
        <AlertTriangle className="h-5 w-5" />
      </div>
      <div>
        <p className="font-medium text-fg">Could not load this data</p>
        <p className="mt-1 max-w-md text-sm text-fg-3">{message}</p>
      </div>
      {onRetry && (
        <Button size="sm" onClick={onRetry} icon={<RefreshCw className="h-3.5 w-3.5" />}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function Segmented<T extends string | number>({
  value,
  onChange,
  options,
  className,
}: {
  value: T
  onChange: (v: T) => void
  options: { value: T; label: ReactNode }[]
  className?: string
}) {
  return (
    <div className={cn('inline-flex rounded-lg border border-line bg-surface-2 p-0.5', className)}>
      {options.map((o) => (
        <button
          key={String(o.value)}
          onClick={() => onChange(o.value)}
          className={cn(
            'rounded-md px-3 py-1.5 text-[12.5px] font-medium transition',
            o.value === value ? 'bg-surface-3 text-fg shadow-sm' : 'text-fg-3 hover:text-fg-2',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
  eyebrow?: ReactNode
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="mb-2">{eyebrow}</div>}
        <h1 className="text-[26px] font-semibold tracking-tight text-fg">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-[14px] text-fg-2">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[12.5px] font-medium text-fg-2">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[12px] text-fg-3">{hint}</span>}
    </label>
  )
}
