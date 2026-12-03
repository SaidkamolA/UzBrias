/**
 * Небольшой набор элементов интерфейса UzBrias: уровень риска, подсказка «?», показатель, заголовки,
 * состояния загрузки / пустоты / ошибки. Все тексты — из i18n, все числа — из API.
 */
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { AlertTriangle, CircleHelp, Inbox, RotateCw, type LucideIcon } from 'lucide-react'
import { ApiError, type RiskLevel } from '@/api/types'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { useI18n } from '@/i18n'
import type { Level } from '@/api/types'
import { levelKey, levelSoftVar, levelVar } from '@/lib/risk'
import { LEVEL_PLAIN } from './plain'
import { cn } from '@/lib/utils'

/* ------------------------------------------------------------------ уровень риска */

/** Метка уровня: цвет всегда вместе с текстом и формой маркера (квадрат). */
export function LevelBadge({ level, className }: { level: RiskLevel; className?: string }) {
  const { t } = useI18n()
  return (
    <span
      title={level in LEVEL_PLAIN ? `${t(levelKey[level])}: ${t(LEVEL_PLAIN[level as Level])}` : undefined}
      className={cn('inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[0.75rem] font-semibold whitespace-nowrap', className)}
      style={{ color: levelVar[level], background: levelSoftVar[level], borderColor: `color-mix(in oklab, ${levelVar[level]} 45%, transparent)` }}
    >
      <span aria-hidden className="size-1.5 rounded-full" style={{ background: levelVar[level] }} />
      {t(levelKey[level])}
    </span>
  )
}

/* ------------------------------------------------------------------ подсказка «?» */

/** Кнопка «?» с объяснением: что это значит и откуда взято. Открывается кликом и с клавиатуры. */
export function HelpTip({ label, children, source }: { label: string; children: ReactNode; source?: ReactNode }) {
  const { t } = useI18n()
  return (
    <Popover>
      <PopoverTrigger
        className="no-print inline-flex size-5 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:text-primary"
        aria-label={t('help.what_is', { label })}
      >
        <CircleHelp className="size-4" strokeWidth={1.75} />
      </PopoverTrigger>
      <PopoverContent className="w-80 gap-0 text-sm leading-relaxed" align="start">
        <p className="font-semibold">{label}</p>
        <div className="mt-1 text-foreground">{children}</div>
        {source && (
          <p className="mt-2 border-t pt-2 text-xs text-muted-foreground">
            {t('help.source')}: {source}
          </p>
        )}
      </PopoverContent>
    </Popover>
  )
}

/* ------------------------------------------------------------------ раскладка */

export function Page({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('mx-auto w-full max-w-[1320px] px-4 py-6 md:px-8 lg:py-8', className)}>{children}</div>
}

/** Заголовок страницы — тёмный баннер в стиле обзора: иконка раздела, путь, заголовок, пояснение, действия. */
export function PageHeader({
  title,
  lead,
  actions,
  crumbs,
  eyebrow,
  icon: Icon,
  children,
}: {
  eyebrow?: ReactNode
  title: ReactNode
  lead?: ReactNode
  actions?: ReactNode
  crumbs?: { to: string; label: string }[]
  icon?: LucideIcon
  /** дополнительная строка внизу баннера (показатели, плашки) */
  children?: ReactNode
}) {
  return (
    <header className="page-banner relative mb-6 overflow-hidden rounded-2xl bg-gradient-to-br from-[#081a45] via-[#0b2a6b] to-[#0a3fd0] p-5 text-white shadow-xl shadow-blue-950/15 md:p-7 print:bg-none print:p-0 print:text-black print:shadow-none">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-[0.07] print:hidden"
        style={{
          backgroundImage: 'linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px)',
          backgroundSize: '36px 36px',
          maskImage: 'linear-gradient(90deg, transparent 35%, #000 85%)',
        }}
      />
      <span aria-hidden className="pointer-events-none absolute -top-24 -right-16 size-72 rounded-full bg-[#1a8cff]/25 blur-3xl print:hidden" />
      <div className="relative flex flex-col gap-5 @5xl:flex-row @5xl:items-end @5xl:justify-between">
        <div className="flex min-w-0 gap-4">
          {Icon && (
            <span className="no-print hidden size-12 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#0a3fd0] to-[#14b8ff] shadow-lg shadow-blue-950/40 sm:flex">
              <Icon className="size-6" aria-hidden />
            </span>
          )}
          <div className="min-w-0">
            {crumbs && (
              <nav aria-label="breadcrumb" className="no-print mb-1.5 text-xs font-semibold tracking-[0.08em] text-white/60 uppercase">
                {crumbs.map((c, i) => (
                  <span key={c.to}>
                    <Link to={c.to} className="hover:text-white hover:underline">
                      {c.label}
                    </Link>
                    {i < crumbs.length - 1 && <span className="mx-1.5">/</span>}
                  </span>
                ))}
              </nav>
            )}
            {eyebrow && !crumbs && <p className="mb-1.5 text-xs font-semibold tracking-[0.08em] text-white/60 uppercase">{eyebrow}</p>}
            <h1 className="text-[1.5rem] leading-tight font-bold tracking-tight text-balance md:text-[1.875rem]">{title}</h1>
            {lead && <div className="mt-2 max-w-3xl text-[0.9375rem] text-white/70 print:text-black">{lead}</div>}
          </div>
        </div>
        {actions && <div className="no-print flex shrink-0 flex-wrap gap-2">{actions}</div>}
      </div>
      {children && <div className="relative mt-5">{children}</div>}
    </header>
  )
}

export function Section({
  title,
  help,
  aside,
  children,
  className,
  id,
  card,
}: {
  title: ReactNode
  help?: ReactNode
  aside?: ReactNode
  children: ReactNode
  className?: string
  id?: string
  /** содержимое на белой карточке */
  card?: boolean
}) {
  return (
    <section id={id} className={cn('mt-8 first:mt-0', className)} aria-labelledby={id ? `${id}-h` : undefined}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id={id ? `${id}-h` : undefined} className="flex items-center gap-2 text-[1.0625rem] font-semibold before:h-4 before:w-1 before:rounded-full before:bg-gradient-to-b before:from-[#0a3fd0] before:to-[#14b8ff]">
          {title}
          {help}
        </h2>
        {aside}
      </div>
      {card ? <div className="sheet p-5">{children}</div> : children}
    </section>
  )
}

/* ------------------------------------------------------------------ показатель */

export function Stat({
  label,
  value,
  sub,
  help,
}: {
  label: ReactNode
  value: ReactNode
  sub?: ReactNode
  help?: ReactNode
}) {
  return (
    <div className="sheet flex flex-col gap-1.5 p-4">
      <div className="eyebrow flex items-center gap-1">
        {label}
        {help}
      </div>
      <div className="num text-[2rem] leading-none font-bold tracking-tight">{value}</div>
      {sub && <div className="text-[0.8125rem] text-muted-foreground">{sub}</div>}
    </div>
  )
}

/* ------------------------------------------------------------------ состояния */

export function Loading({ rows = 6, label }: { rows?: number; label?: string }) {
  const { t } = useI18n()
  return (
    <div role="status" aria-live="polite" className="py-2">
      <span className="sr-only">{label ?? t('state.loading')}</span>
      <div className="flex flex-col gap-2" aria-hidden>
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="h-5 animate-pulse rounded-md bg-muted" style={{ width: `${92 - (i % 3) * 14}%` }} />
        ))}
      </div>
    </div>
  )
}

export function Empty({ title, hint, action }: { title: string; hint?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-xl border border-dashed border-input bg-paper px-5 py-6">
      <Inbox className="size-5 text-muted-foreground" strokeWidth={1.75} aria-hidden />
      <p className="text-[1.0625rem] font-semibold">{title}</p>
      {hint && <p className="max-w-xl text-sm text-muted-foreground">{hint}</p>}
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n()
  const status = error instanceof ApiError ? error.status : -1
  const [title, hint] =
    status === 0 || status === 502 || status === 504
      ? [t('state.offline_title'), t('state.offline_hint')]
      : status === 503
        ? [t('state.no_artifacts_title'), t('state.no_artifacts_hint')]
        : status === 404
          ? [t('state.not_found_title'), t('state.not_found_hint')]
          : [t('state.error_title'), t('state.error_hint')]
  return (
    <div role="alert" className="flex flex-col items-start gap-2 rounded-xl border border-l-4 border-l-stamp bg-paper px-5 py-4">
      <p className="flex items-center gap-2 font-semibold">
        <AlertTriangle className="size-4 text-destructive" aria-hidden />
        {title}
      </p>
      <p className="max-w-2xl text-sm text-muted-foreground">{hint}</p>
      {error instanceof Error && error.message && error.message !== 'network' && (
        <p className="font-mono text-xs text-muted-foreground">{error.message}</p>
      )}
      {onRetry && status !== 404 && (
        <button type="button" onClick={onRetry} className="mt-1 inline-flex items-center gap-1.5 text-sm font-medium text-primary underline">
          <RotateCw className="size-3.5" aria-hidden />
          {t('state.retry')}
        </button>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ прочее */

/** Внешняя ссылка (протокол, карточка на портале). */
export function ExtLink({ href, children }: { href: string; children: ReactNode }) {
  const { t } = useI18n()
  return (
    <a href={href} target="_blank" rel="noreferrer noopener" className="text-primary underline hover:no-underline">
      {children}
      <span className="sr-only"> ({t('common.new_tab')})</span>
    </a>
  )
}
