import type { RiskLevel } from '@/api/types'
import { useI18n } from '@/i18n'
import { fmtScore } from '@/lib/format'
import { normLevel, riskKey, SCORE_MAX } from '@/lib/risk'
import { cn } from '@/lib/utils'

const pillTone: Record<RiskLevel, string> = {
  urgent: 'bg-risk-urgent text-white',
  high: 'bg-risk-high-soft text-risk-high',
  medium: 'bg-risk-medium-soft text-risk-medium',
  low: 'bg-risk-low-soft text-risk-low',
  insufficient_data: 'bg-risk-none-soft text-risk-none',
}
const fillTone: Record<RiskLevel, string> = {
  urgent: 'bg-risk-urgent',
  high: 'bg-risk-high',
  medium: 'bg-risk-medium',
  low: 'bg-risk-low',
  insufficient_data: 'bg-risk-none',
}

/** Пилюля уровня: приглушённый цвет всегда вместе с подписью и формой маркера. */
export function RiskBadge({ level, className }: { level: RiskLevel | string | null | undefined; className?: string }) {
  const { t } = useI18n()
  const l = normLevel(level)
  return (
    <span
      className={cn(
        'inline-flex h-6 items-center gap-1.5 rounded-full px-2.5 text-xs font-medium whitespace-nowrap',
        pillTone[l],
        className,
      )}
    >
      <RiskGlyph level={l} />
      {t(riskKey[l])}
    </span>
  )
}

/** Форма маркера различает уровни без цвета: ромб / треугольник / круг / кольцо. */
export function RiskGlyph({ level, className }: { level: RiskLevel; className?: string }) {
  if (level === 'urgent') return <span aria-hidden className={cn('size-[8px] rounded-[1px]', 'bg-white', className)} />
  if (level === 'high') return <span aria-hidden className={cn('size-[7px] rotate-45 rounded-[1px]', fillTone.high, className)} />
  if (level === 'medium')
    return (
      <svg aria-hidden viewBox="0 0 8 8" className={cn('size-2 fill-current', className)}>
        <path d="M4 0.5 7.6 7.5H0.4Z" />
      </svg>
    )
  if (level === 'low') return <span aria-hidden className={cn('size-[7px] rounded-full', fillTone.low, className)} />
  return <span aria-hidden className={cn('size-[7px] rounded-full border-[1.5px] border-current', className)} />
}

/** Балл 0..100 (шкала v1.1): число + тонкая шкала. Без балла — прочерк. */
export function ScoreMeter({
  score,
  level,
  className,
  showValue = true,
}: {
  score: number | null | undefined
  level?: RiskLevel | string | null
  className?: string
  showValue?: boolean
}) {
  const l = normLevel(level, score)
  if (score === null || score === undefined) {
    return <span className={cn('tabular text-sm text-faint', className)}>—</span>
  }
  const s = Math.max(0, Math.min(1, score / SCORE_MAX))
  return (
    <div className={cn('flex items-center gap-2', className)}>
      {showValue && <span className="tabular w-9 text-right text-sm font-medium">{fmtScore(score)}</span>}
      <div className="relative h-1.5 w-14 shrink-0 overflow-hidden rounded-full bg-bar" aria-hidden>
        <div className={cn('absolute inset-y-0 left-0 rounded-full', fillTone[l])} style={{ width: `${Math.max(s * 100, 2)}%` }} />
      </div>
    </div>
  )
}
