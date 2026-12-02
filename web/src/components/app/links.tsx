import { ExternalLink, FileText } from 'lucide-react'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'

/** Компактная ссылка на протокол (PDF) — пилюля в таблицах и списках. */
export function ProtocolLink({ url, className, label }: { url?: string | null; className?: string; label?: string }) {
  const { t } = useI18n()
  if (!url) return <span className="text-faint">—</span>
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      onClick={(e) => e.stopPropagation()}
      className={cn(
        'inline-flex h-7 items-center gap-1.5 rounded-md border bg-card px-2 text-xs font-medium whitespace-nowrap text-foreground transition-colors hover:border-primary/40 hover:text-primary focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none',
        className,
      )}
      title={t('common.protocol_pdf')}
    >
      <FileText className="size-3.5" />
      {label ?? 'PDF'}
    </a>
  )
}

export function SourceLink({ url, className, label }: { url?: string | null; className?: string; label?: string }) {
  const { t } = useI18n()
  if (!url) return null
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      onClick={(e) => e.stopPropagation()}
      className={cn(
        'inline-flex items-center gap-1 text-xs font-medium text-muted-foreground underline-offset-2 hover:text-foreground hover:underline',
        className,
      )}
    >
      {label ?? t('common.portal')}
      <ExternalLink className="size-3" />
    </a>
  )
}
