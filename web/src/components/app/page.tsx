import type { CSSProperties, ReactNode } from 'react'
import { Link } from 'react-router'
import { ArrowRight, ArrowUpRight } from 'lucide-react'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'

export function Page({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn('stagger mx-auto flex w-full max-w-[1360px] flex-col gap-4 px-4 pt-5 pb-10 md:gap-5 md:px-8 md:pt-7', className)}>
      {children}
    </div>
  )
}

/** Заголовок страницы: заголовок, пояснение под ним, действия справа. */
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
    <header className="flex flex-col gap-3 pb-1 lg:flex-row lg:items-end lg:justify-between">
      <div className="flex min-w-0 flex-col gap-1.5">
        {back}
        <h1 className="text-[1.5rem] leading-tight font-semibold tracking-[-0.015em] text-balance md:text-[1.75rem]">
          {title}
          {tail && <> {tail}</>}
        </h1>
        {description && <div className="max-w-[80ch] text-sm leading-relaxed text-muted-foreground">{description}</div>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

/** Ссылка-переход в шапке карточки: текст + стрелка (понятнее, чем значок без подписи). */
export function ArrowLink({ to, href, label, className }: { to?: string; href?: string; label: string; className?: string }) {
  const cls = cn(
    'inline-flex h-8 shrink-0 items-center gap-1 rounded-md px-2 text-[0.8125rem] font-medium whitespace-nowrap text-primary transition-colors outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/40',
    className,
  )
  if (href)
    return (
      <a href={href} target="_blank" rel="noreferrer" className={cls}>
        {label}
        <ArrowUpRight className="size-3.5" />
      </a>
    )
  return (
    <Link to={to ?? '/'} className={cls}>
      {label}
      <ArrowRight className="size-3.5" />
    </Link>
  )
}

/** Карточка-раздел: тонкая рамка, заголовок с пояснением, действия и ссылка справа. */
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
  tint,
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
  /** Цвет подсветки карточки (CSS-цвет); по умолчанию — синий */
  tint?: string
}) {
  const { t } = useI18n()
  return (
    <section
      id={id}
      className={cn('panel flex min-w-0 flex-col gap-4 rounded-xl border p-4 shadow-[0_1px_2px_rgb(16_24_40/0.04)] md:p-5', className)}
      style={tint ? ({ '--panel-tint': tint } as CSSProperties) : undefined}
    >
      {(title || action || to) && (
        <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
          <div className="flex min-w-0 flex-1 basis-56 flex-col gap-0.5">
            {title && (
              <h2 className="flex items-center gap-2 text-[0.9375rem] leading-snug font-semibold">
                <span aria-hidden className="panel-mark shrink-0" />
                {title}
              </h2>
            )}
            {description && <div className="text-[0.8125rem] leading-relaxed text-muted-foreground">{description}</div>}
          </div>
          {(action || to) && (
            <div className="-mt-1 -mr-1 flex shrink-0 flex-wrap items-center justify-end gap-2">
              {action}
              {to && <ArrowLink to={to} label={toLabel ?? t('common.open')} />}
            </div>
          )}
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

/** Внутренний блок карточки с подписью и значением. */
export function Tile({ label, children, className }: { label: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={cn('flex min-w-0 flex-col gap-1.5 rounded-md border bg-tile p-3', className)}>
      <span className="text-xs text-muted-foreground">{label}</span>
      {children}
    </div>
  )
}
