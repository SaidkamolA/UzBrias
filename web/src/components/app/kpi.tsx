import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

/** Крупное число тонким начертанием; хвост (единица, «/120», дробная часть) — серым. */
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
    <span className={cn('num-display text-[2.75rem]', className)}>
      {value}
      {tail !== undefined && tail !== null && tail !== '' && <span className={cn('num-tail', tailClassName)}>{tail}</span>}
    </span>
  )
}

export type BadgeTone = 'up' | 'down' | 'neutral'

/** KPI-карточка: подпись сверху, крупное число, бейдж доли, круглая иконка справа сверху. */
export function KpiCard({
  label,
  value,
  tail,
  badge,
  badgeTone = 'neutral',
  foot,
  icon: Icon,
  accent = false,
  to,
  loading = false,
}: {
  label: ReactNode
  value: ReactNode
  tail?: ReactNode
  badge?: ReactNode
  badgeTone?: BadgeTone
  foot?: ReactNode
  icon: LucideIcon
  accent?: boolean
  to?: string
  loading?: boolean
}) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <span className={cn('pt-1 text-[0.8125rem] leading-snug sm:text-[0.875rem]', accent ? 'text-white/80' : 'text-muted-foreground')}>{label}</span>
        <span
          className={cn(
            'flex size-9 shrink-0 items-center justify-center rounded-full sm:size-11',
            accent ? 'bg-white text-primary' : 'bg-foreground text-background',
          )}
          aria-hidden
        >
          <Icon className="size-4 sm:size-[1.125rem]" strokeWidth={1.75} />
        </span>
      </div>
      <div className="flex flex-wrap items-end gap-x-3 gap-y-2">
        {loading ? (
          <span className={cn('h-9 w-24 animate-pulse rounded-lg sm:h-11 sm:w-28', accent ? 'bg-white/20' : 'bg-tile')} />
        ) : (
          <BigNumber
            value={value}
            tail={tail}
            className={cn('text-[1.875rem] sm:text-[2.625rem] md:text-[2.875rem]', accent && 'text-white')}
            tailClassName={accent ? 'text-white/55' : undefined}
          />
        )}
        {badge && !loading && (
          <span
            className={cn(
              'mb-1 inline-flex h-6 items-center rounded-full px-2.5 text-[0.6875rem] font-medium whitespace-nowrap sm:mb-1.5 sm:text-xs',
              accent
                ? 'bg-white/18 text-white'
                : badgeTone === 'up'
                  ? 'bg-risk-high-soft text-risk-high'
                  : badgeTone === 'down'
                    ? 'bg-risk-low-soft text-risk-low'
                    : 'bg-tile text-muted-foreground',
            )}
          >
            {badge}
          </span>
        )}
      </div>
      {foot && <span className={cn('text-[0.6875rem] leading-relaxed sm:text-xs', accent ? 'text-white/75' : 'text-muted-foreground')}>{foot}</span>}
    </>
  )
  const cls = cn(
    'flex min-w-0 flex-col justify-between gap-4 rounded-xl p-4 outline-none sm:gap-5 sm:p-5 md:p-6',
    accent ? 'bg-[linear-gradient(140deg,#4f78ff_0%,#2f5bff_48%,#1f45e6_100%)] text-white dark:bg-[linear-gradient(140deg,#5577ff_0%,#3557f0_55%,#2440c8_100%)]' : 'bg-card',
    to && 'transition-transform focus-visible:ring-3 focus-visible:ring-ring/40 hover:-translate-y-0.5',
  )
  return to ? (
    <Link to={to} className={cls}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  )
}
