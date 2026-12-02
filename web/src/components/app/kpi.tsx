import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { ChevronRight, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

/** Крупное число; единица («/120», « лотов», «%») — мельче и приглушённо. */
export function BigNumber({
  value,
  tail,
  className,
  tailClassName,
}: {
  value: ReactNode
  tail?: ReactNode
  className?: string
  tailClassName?: string
}) {
  return (
    <span className={cn('num-display text-[2rem]', className)}>
      {value}
      {tail !== undefined && tail !== null && tail !== '' && <span className={cn('num-tail', tailClassName)}>{tail}</span>}
    </span>
  )
}

export type BadgeTone = 'up' | 'down' | 'neutral'
export type KpiTone = 'urgent' | 'high' | 'medium' | 'low' | 'brand'


/**
 * Карточка показателя: подпись, значение, пояснение снизу.
 * `children` — небольшая визуализация под числом (например, полоса долей).
 * `accent` — лишь тонкая цветная полоса слева, чтобы выделить главный показатель.
 */
export function KpiCard({
  label,
  value,
  tail,
  badge,
  badgeTone = 'neutral',
  foot,
  icon: Icon,
  accent = false,
  tone,
  to,
  loading = false,
  children,
}: {
  label: ReactNode
  value: ReactNode
  tail?: ReactNode
  badge?: ReactNode
  badgeTone?: BadgeTone
  foot?: ReactNode
  icon?: LucideIcon
  accent?: boolean
  /** Цвет значка и полосы сверху */
  tone?: KpiTone
  to?: string
  loading?: boolean
  children?: ReactNode
}) {
  const body = (
    <>
      <div className="flex items-center gap-2 text-[0.8125rem] leading-snug text-muted-foreground">
        {Icon &&
          (tone ? (
            <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/18 text-white ring-1 ring-white/25 backdrop-blur transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-6">
              <Icon className="size-4" strokeWidth={2} aria-hidden />
            </span>
          ) : (
            <Icon className="size-4 shrink-0 opacity-70" strokeWidth={1.75} aria-hidden />
          ))}
        <span className="min-w-0 flex-1">{label}</span>
        {to && <ChevronRight className="size-4 shrink-0 opacity-60 transition-transform group-hover:translate-x-0.5" aria-hidden />}
      </div>
      <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
        {loading ? (
          <span className={cn('h-8 w-24 rounded-md', tone ? 'animate-pulse bg-white/20' : 'sheen')} />
        ) : (
          <BigNumber value={value} tail={tail} className="text-[1.75rem] md:text-[2rem]" />
        )}
        {badge && !loading && (
          <span
            className={cn(
              'inline-flex h-5 items-center rounded px-1.5 text-xs font-medium whitespace-nowrap',
              badgeTone === 'up'
                ? 'bg-risk-high-soft text-risk-high'
                : badgeTone === 'down'
                  ? 'bg-risk-low-soft text-risk-low'
                  : 'bg-muted text-muted-foreground',
            )}
          >
            {badge}
          </span>
        )}
      </div>
      {children && !loading && <div className="flex flex-col gap-2">{children}</div>}
      {foot && <span className="text-xs leading-relaxed text-muted-foreground">{foot}</span>}
    </>
  )
  const cls = cn(
    'group relative flex min-w-0 flex-col gap-2.5 overflow-hidden rounded-xl border p-4 outline-none md:p-5',
    accent && 'before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-primary',
    'shadow-[0_1px_2px_rgb(16_24_40/0.04)]',
    tone ? `kpi-solid kpi-${tone} shadow-[0_14px_30px_-16px_rgb(30_40_90/0.55)]` : 'bg-card',
    to && 'lift hover:border-bar-strong focus-visible:ring-3 focus-visible:ring-ring/40',
  )
  return to ? (
    <Link to={to} className={cls}>
      {body}
    </Link>
  ) : (
    <div className={cls}>
      {body}
    </div>
  )
}
