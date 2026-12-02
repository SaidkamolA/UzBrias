import type { RiskLevel } from '@/api/types'
import { useI18n } from '@/i18n'
import { fmtScore } from '@/lib/format'
import { normLevel, riskKey } from '@/lib/risk'
import { cn } from '@/lib/utils'

const badgeTone: Record<RiskLevel, string> = {
  high: 'bg-risk-high-soft text-risk-high',
  medium: 'bg-risk-medium-soft text-risk-medium',
  low: 'bg-risk-low-soft text-risk-low',
}
const dotTone: Record<RiskLevel, string> = {
  high: 'bg-risk-high',
  medium: 'bg-risk-medium',
  low: 'bg-risk-low',
}

/** Бейдж уровня: цвет всегда вместе с подписью и маркером-формой. */
export function RiskBadge({ level, className }: { level: RiskLevel | string | null | undefined; className?: string }) {
  const { t } = useI18n()
  const l = normLevel(level)
  return (
    <span
      className={cn(
        'inline-flex h-5 items-center gap-1.5 rounded-sm px-1.5 text-xs font-medium whitespace-nowrap',
        badgeTone[l],
        className,
      )}
    >
      <RiskGlyph level={l} />
      {t(riskKey[l])}
    </span>
  )
}

/** Форма маркера различает уровни без цвета: ромб / треугольник / круг. */
export function RiskGlyph({ level, className }: { level: RiskLevel; className?: string }) {
  if (level === 'high')
    return <span aria-hidden className={cn('size-2 rotate-45 rounded-[1px]', dotTone.high, className)} />
  if (level === 'medium')
    return (
      <svg aria-hidden viewBox="0 0 8 8" className={cn('size-2 fill-current', className)}>
        <path d="M4 0.5 7.6 7.5H0.4Z" />
      </svg>
    )
  return <span aria-hidden className={cn('size-2 rounded-full', dotTone.low, className)} />
}

/** Скор 0..1: число + тонкая шкала с отметкой. */
export function ScoreMeter({
  score,
  level,
  className,
  showValue = true,
  neutral = false,
}: {
  score: number | null | undefined
  level?: RiskLevel | string | null
  className?: string
  showValue?: boolean
  /** Скор без шкалы уровней (например, компании) — нейтральный цвет. */
  neutral?: boolean
}) {
  const s = Math.max(0, Math.min(1, score ?? 0))
  const l = normLevel(level, score)
  return (
    <div className={cn('flex items-center gap-2', className)}>
      {showValue && <span className="tabular w-9 text-right text-sm font-medium">{fmtScore(score)}</span>}
      <div className="relative h-1.5 w-16 shrink-0 rounded-full bg-muted" aria-hidden>
        <div
          className={cn('absolute inset-y-0 left-0 rounded-full', neutral ? 'bg-foreground/60' : dotTone[l])}
          style={{ width: `${s * 100}%` }}
        />
      </div>
    </div>
  )
}
