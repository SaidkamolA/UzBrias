import type { Contribution } from '@/api/types'
import { useI18n } from '@/i18n'
import { fmtNum } from '@/lib/format'
import { reasonTone } from '@/lib/risk'
import { cn } from '@/lib/utils'
import { Legend } from './chart'

export function useFeatureLabel() {
  const { tx } = useI18n()
  return (feature: string) => tx(`feat.${feature}`, feature)
}

/** Расходящиеся столбцы вкладов SHAP: вправо — к сговору, влево — к норме. */
export function ShapBars({ items, className }: { items: Contribution[]; className?: string }) {
  const { t, locale } = useI18n()
  const label = useFeatureLabel()
  const rows = items
    .filter((c) => typeof c.contribution === 'number')
    .sort((a, b) => Math.abs(b.contribution!) - Math.abs(a.contribution!))
  const maxPos = Math.max(0, ...rows.map((r) => r.contribution!))
  const maxNeg = Math.max(0, ...rows.map((r) => -r.contribution!))
  // ноль оси сдвигается: если все вклады одного знака, полоса использует всю ширину
  const total = maxPos + maxNeg || 1e-9
  const zero = maxNeg === 0 ? 0 : maxPos === 0 ? 100 : (maxNeg / total) * 100
  const scale = 78 // % ширины трека под столбцы, остальное — подписи значений

  return (
    <div className={cn('flex flex-col gap-3', className)}>
      <div className="flex text-[0.6875rem] text-muted-foreground">
        <span className="w-[46%] shrink-0" />
        <div className="flex flex-1 justify-between">
          <span>{maxNeg > 0 ? `← ${t('tender.toward_norm')}` : ''}</span>
          <span>{maxPos > 0 ? `${t('tender.toward_risk')} →` : ''}</span>
        </div>
      </div>
      <ul className="flex flex-col gap-2">
        {rows.map((r) => {
          const c = r.contribution!
          const w = (Math.abs(c) / total) * scale
          const z = zero * (scale / 100) + (maxNeg > 0 && maxPos > 0 ? (100 - scale) / 2 : maxPos === 0 ? 100 - scale : 0)
          const pos = c > 0
          return (
            <li key={r.feature} className="flex items-center text-[0.8125rem]" title={r.text ?? undefined}>
              <div className="flex w-[46%] shrink-0 flex-col pr-3">
                <span className="line-clamp-2 leading-tight">{label(r.feature)}</span>
                <span className="tabular truncate text-[0.6875rem] text-muted-foreground">
                  {typeof r.value === 'number' ? fmtNum(r.value, 3, locale) : (r.value ?? '—')}
                </span>
              </div>
              <div className="relative h-7 flex-1">
                <div className="absolute inset-y-0 border-l border-foreground/25" style={{ left: `${z}%` }} />
                <div
                  className="absolute top-1/2 h-3.5 -translate-y-1/2"
                  style={{
                    left: pos ? `${z}%` : `${z - w}%`,
                    width: `${Math.max(w, 0.6)}%`,
                    background: pos ? 'var(--risk-high)' : 'var(--chart-1)',
                    borderRadius: pos ? '0 3px 3px 0' : '3px 0 0 3px',
                  }}
                />
                <span
                  className="tabular absolute top-1/2 -translate-y-1/2 text-[0.6875rem] whitespace-nowrap text-muted-foreground"
                  style={pos ? { left: `calc(${z + w}% + 4px)` } : { right: `calc(${100 - z + w}% + 4px)` }}
                >
                  {c > 0 ? '+' : '−'}
                  {fmtNum(Math.abs(c), 3, locale)}
                </span>
              </div>
            </li>
          )
        })}
      </ul>
      <Legend
        items={[
          { label: t('tender.toward_risk'), color: 'var(--risk-high)' },
          { label: t('tender.toward_norm'), color: 'var(--chart-1)' },
        ]}
      />
    </div>
  )
}

/** Причины текстом: ▲ — повышает риск, ▼ — снижает. Берём тексты из объяснения, иначе top_reasons. */
export function ReasonList({ explanation, reasons }: { explanation?: Contribution[]; reasons?: string[] }) {
  const { t } = useI18n()
  const items =
    explanation && explanation.some((e) => e.text)
      ? explanation.filter((e) => e.text).map((e) => ({ text: e.text!, tone: reasonTone(e.text!, e.contribution) }))
      : (reasons ?? []).map((r) => ({ text: r, tone: reasonTone(r) }))
  if (!items.length) return <p className="text-sm text-muted-foreground">{t('tender.no_reasons')}</p>
  const sorted = [...items.filter((i) => i.tone === 'up'), ...items.filter((i) => i.tone === 'down')]
  return (
    <ul className="flex flex-col gap-2.5">
      {sorted.map((r, i) => (
        <li key={i} className="flex gap-2.5 text-sm leading-snug">
          <span
            className="mt-[0.2rem] shrink-0 text-[0.625rem]"
            style={{ color: r.tone === 'up' ? 'var(--risk-high)' : 'var(--chart-1)' }}
            aria-label={r.tone === 'up' ? t('tender.toward_risk') : t('tender.toward_norm')}
          >
            {r.tone === 'up' ? '▲' : '▼'}
          </span>
          <span className={r.tone === 'down' ? 'text-muted-foreground' : undefined}>{r.text}</span>
        </li>
      ))}
    </ul>
  )
}
