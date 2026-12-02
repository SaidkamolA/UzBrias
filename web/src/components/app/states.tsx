import type { ReactNode } from 'react'
import { AlertTriangle, Inbox, RotateCw } from 'lucide-react'
import { ApiError } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'

export function EmptyState({
  title,
  hint,
  icon,
  action,
  className,
}: {
  title: string
  hint?: ReactNode
  icon?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-2 px-6 py-12 text-center', className)}>
      <div className="mb-1 text-muted-foreground">{icon ?? <Inbox className="size-6" strokeWidth={1.5} />}</div>
      <p className="font-medium">{title}</p>
      {hint && <p className="max-w-md text-sm text-muted-foreground">{hint}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function errorMessage(error: unknown, t: ReturnType<typeof useI18n>['t']) {
  if (error instanceof ApiError) {
    if (error.status === 0 || error.status === 502 || error.status === 504) return t('err.network')
    if (error.status === 503) return t('err.no_artifacts')
    if (error.status === 404) return error.message || t('err.not_found')
    return error.message
  }
  return error instanceof Error ? error.message : String(error)
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const { t } = useI18n()
  return (
    <EmptyState
      className={className}
      icon={<AlertTriangle className="size-6 text-risk-medium" strokeWidth={1.5} />}
      title={t('err.title')}
      hint={<span className="break-words">{errorMessage(error, t)}</span>}
      action={
        onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            <RotateCw /> {t('common.retry')}
          </Button>
        )
      }
    />
  )
}

export function ChartSkeleton({ height = 240 }: { height?: number }) {
  return <Skeleton className="w-full" style={{ height }} />
}

export function TableSkeleton({ rows = 8, cols = 6 }: { rows?: number; cols?: number }) {
  return (
    <div className="flex flex-col gap-2">
      <Skeleton className="h-8 w-full" />
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="grid gap-3" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
          {Array.from({ length: cols }).map((__, j) => (
            <Skeleton key={j} className="h-5" />
          ))}
        </div>
      ))}
    </div>
  )
}
