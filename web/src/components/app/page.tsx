import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { ArrowUpRight } from 'lucide-react'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'

export function Page({ children, className }: { children: ReactNode; className?: string }) {
  const { t } = useI18n()
  return (
    <div className={cn('mx-auto flex w-full max-w-[1440px] flex-col gap-4 px-3 pt-4 pb-10 md:gap-5 md:px-6 md:pt-6', className)}>
      {children}
      <p className="mt-6 max-w-[90ch] text-xs leading-relaxed text-muted-foreground">{t('app.disclaimer')}</p>
    </div>
  )
}

/** Заголовок страницы: вторая часть заголовка — серым (как «Overview Panel» в референсе). */
export function PageHeader({
  title,
  tail,
  description,
  actions,
  back,
}: {
  title: ReactNode
  tail?: ReactNode
  description?: ReactNode
  actions?: ReactNode
  back?: ReactNode
}) {
  return (
    <header className="flex flex-col gap-4 px-1 pt-2 pb-2 lg:flex-row lg:items-end lg:justify-between">
      <div className="flex min-w-0 flex-col gap-2">
        {back}
        <h1 className="text-[1.875rem] leading-[1.1] font-medium tracking-[-0.03em] text-balance md:text-[2.5rem]">
          {title}
          {tail && <span className="text-faint"> {tail}</span>}
        </h1>
        {description && <div className="max-w-[78ch] text-[0.9375rem] leading-relaxed text-muted-foreground">{description}</div>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

/** Круглая кнопка-стрелка ↗ в углу карточки — переход к деталям. */
export function ArrowLink({ to, href, label, className }: { to?: string; href?: string; label: string; className?: string }) {
  const cls = cn(
    'inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-tile text-foreground transition-colors outline-none hover:bg-foreground hover:text-background focus-visible:ring-3 focus-visible:ring-ring/40',
    className,
  )
  if (href)
    return (
      <a href={href} target="_blank" rel="noreferrer" className={cls} aria-label={label} title={label}>
        <ArrowUpRight className="size-4.5" />
      </a>
    )
  return (
    <Link to={to ?? '/'} className={cls} aria-label={label} title={label}>
      <ArrowUpRight className="size-4.5" />
    </Link>
  )
}

/** Белая карточка с крупным скруглением: заголовок, пояснение, действия и стрелка ↗. */
export function Panel({
  title,
  description,
  action,
  to,
  toLabel,
  children,
  className,
  contentClassName,
  id,
}: {
  title?: ReactNode
  description?: ReactNode
  action?: ReactNode
  to?: string
  toLabel?: string
  children: ReactNode
  className?: string
  contentClassName?: string
  id?: string
}) {
  const { t } = useI18n()
  return (
    <section id={id} className={cn('flex min-w-0 flex-col gap-5 rounded-xl bg-card p-5 md:p-6', className)}>
      {(title || action || to) && (
        <div className="flex items-start gap-3">
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            {title && <h2 className="text-[1.0625rem] leading-snug font-medium tracking-[-0.01em]">{title}</h2>}
            {description && <div className="text-[0.8125rem] leading-relaxed text-muted-foreground">{description}</div>}
          </div>
          {action && <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">{action}</div>}
          {to && <ArrowLink to={to} label={toLabel ?? t('common.open')} />}
        </div>
      )}
      <div className={cn('flex min-w-0 flex-col', contentClassName)}>{children}</div>
    </section>
  )
}

/** Пара «подпись — значение» для реквизитов. */
export function Field({ label, children, className }: { label: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={cn('flex min-w-0 flex-col gap-1', className)}>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm leading-snug font-medium break-words">{children}</dd>
    </div>
  )
}

/** Внутренняя плитка карточки (как «Number of Sales» в референсе). */
export function Tile({ label, children, className }: { label: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={cn('flex min-w-0 flex-col gap-2 rounded-lg bg-tile p-4', className)}>
      <span className="text-xs text-muted-foreground">{label}</span>
      {children}
    </div>
  )
}
