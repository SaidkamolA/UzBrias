import { type CSSProperties, useState } from 'react'
import { CircleAlert, CircleCheck, CircleDashed } from 'lucide-react'
import type { DictKey } from '@/i18n'
import { useI18n } from '@/i18n'
import { fmtInt } from '@/lib/format'
import { cn } from '@/lib/utils'
import { CHECK_BY_ID, CHECKS, type CheckId, type CheckResult, type GroupId, groupOf, type LotScore, type Phase, PHASES } from '@/lib/uzscore'
import { CountUp, Ring } from './motion'
import { Segmented } from './segmented'

/** Цвет темы проверки по букве (A–D) — общий для всех страниц */
export const groupVar: Record<GroupId, string> = {
  A: 'var(--group-a)',
  B: 'var(--group-b)',
  C: 'var(--group-c)',
  D: 'var(--group-d)',
}
/** Цвет балла: 1 — во время тендера, 2 — после тендера */
export const phaseVar: Record<Phase, string> = { during: 'var(--group-a)', after: 'var(--group-c)' }
export const checkKey = (id: CheckId) => `uz.check.${id}` as DictKey
export const groupKey = (g: GroupId) => `uz.group.${g}` as DictKey
export const phaseKey = (p: Phase) => `uz.phase.${p}` as DictKey

/** Два балла рядом: «во время тендера · после тендера». */
export function UzPair({ score, className }: { score: LotScore | undefined; className?: string }) {
  const { t } = useI18n()
  if (!score) return <span className={cn('text-faint', className)}>—</span>
  return (
    <span className={cn('tabular inline-flex items-center gap-1.5 text-xs whitespace-nowrap', className)}>
      <span className="rounded bg-tile px-1.5 py-0.5" title={t('uz.phase.during')}>
        <span className="text-muted-foreground">{t('uz.short.during')} </span>
        <span className="font-semibold">{score.during}</span>
      </span>
      <span className="rounded bg-tile px-1.5 py-0.5" title={t('uz.phase.after')}>
        <span className="text-muted-foreground">{t('uz.short.after')} </span>
        <span className="font-semibold">{score.after}</span>
      </span>
    </span>
  )
}

/** Балл 0..100 и короткая шкала (по умолчанию — балл во время тендера). */
export function UzScoreCell({ score, phase = 'during', className }: { score: LotScore | undefined; phase?: Phase; className?: string }) {
  if (!score) return <span className={cn('tabular text-sm text-faint', className)}>—</span>
  const v = phase === 'during' ? score.during : score.after
  return (
    <div className={cn('flex items-center gap-2', className)}>
      <span className="tabular w-7 text-right text-sm font-semibold">{v}</span>
      <div className="relative h-1.5 w-14 shrink-0 overflow-hidden rounded-full bg-bar" aria-hidden>
        <div className="grow-x absolute inset-y-0 left-0 rounded-full" style={{ width: `${Math.max(v, 2)}%`, background: phaseVar[phase] }} />
      </div>
    </div>
  )
}

/** Коды сработавших проверок. */
export function CheckChips({ score, max = 4, className }: { score: LotScore | undefined; max?: number; className?: string }) {
  const { t } = useI18n()
  if (!score || !score.hits.length) return <span className="text-faint">—</span>
  const shown = score.hits.slice(0, max)
  return (
    <span className={cn('flex flex-wrap gap-1', className)}>
      {shown.map((id) => (
        <span
          key={id}
          title={t(checkKey(id))}
          className="tabular inline-flex h-5 items-center rounded border bg-tile px-1.5 text-[0.6875rem] font-semibold text-foreground"
          style={{ borderLeft: `3px solid ${groupVar[groupOf(id)]}` }}
        >
          {id}
        </span>
      ))}
      {score.hits.length > max && <span className="text-[0.6875rem] text-muted-foreground">+{score.hits.length - max}</span>}
    </span>
  )
}

function StatusIcon({ c }: { c: CheckResult }) {
  const { t } = useI18n()
  const label = t(`uz.status.${c.status}` as DictKey)
  if (c.status === 'hit') return <CircleAlert aria-label={label} className="size-4 shrink-0 text-risk-high" />
  if (c.status === 'clear') return <CircleCheck aria-label={label} className="size-4 shrink-0 text-risk-low" />
  return <CircleDashed aria-label={label} className="size-4 shrink-0 text-faint" />
}

function PhaseRing({ phase, value }: { phase: Phase; value: number }) {
  const { t } = useI18n()
  return (
    <div className="flex items-center gap-3">
      <Ring value={value} max={100} size={96} stroke={8} color={phaseVar[phase]} label={`${value} ${t('uz.of100')}`}>
        <span className="num-display text-[1.875rem]">
          <CountUp value={value} />
        </span>
        <span className="mt-0.5 text-[0.625rem] text-muted-foreground">{t('uz.of100')}</span>
      </Ring>
      <div className="flex flex-col gap-0.5">
        <span className="text-sm font-semibold">{t(phaseKey(phase))}</span>
        <span className="text-xs text-muted-foreground">{t(`uz.phase_hint.${phase}` as DictKey)}</span>
      </div>
    </div>
  )
}

/** Полная раскладка: два балла и все 18 проверок (14 во время тендера, 4 после). */
export function ScoreBreakdown({ score }: { score: LotScore }) {
  const { t, locale } = useI18n()
  const [view, setView] = useState<'hits' | 'all'>(score.hits.length ? 'hits' : 'all')
  const byId = new Map(score.checks.map((c) => [c.id, c]))
  const rows = CHECKS.filter((d) => view === 'all' || byId.get(d.id)?.status === 'hit')

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <PhaseRing phase="during" value={score.during} />
        <PhaseRing phase="after" value={score.after} />
      </div>

      <div className="flex flex-col gap-3 border-t pt-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Segmented<'hits' | 'all'>
            label={t('uz.all_checks')}
            value={view}
            onChange={setView}
            options={[
              { value: 'hits', label: t('uz.only_hits'), count: fmtInt(score.hits.length, locale) },
              { value: 'all', label: t('uz.all_checks'), count: fmtInt(CHECKS.length, locale) },
            ]}
          />
          <span className="text-xs text-muted-foreground">
            {t('uz.evaluated2', { n: score.evaluated, m: score.evaluatedAfter })}
          </span>
        </div>

        {rows.length === 0 ? (
          <p className="rounded-md bg-tile px-3 py-3 text-[0.8125rem] text-muted-foreground">{t('uz.no_hits')}</p>
        ) : (
          <ul className="flex flex-col divide-y rounded-md border">
            {rows.map((d, i) => {
              const c = byId.get(d.id) ?? { id: d.id, phase: d.phase, status: 'na' as const, points: 0 }
              const phaseStart = i === 0 || rows[i - 1].phase !== d.phase
              return (
                <li
                  key={`${view}-${d.id}`}
                  className={cn('rise relative flex flex-col', c.status === 'na' && 'bg-tile/60')}
                  style={{ '--i': Math.min(i, 12) } as CSSProperties}
                >
                  {c.status === 'hit' && <span aria-hidden className="absolute inset-y-0 left-0 w-[3px]" style={{ background: groupVar[groupOf(d.id)] }} />}
                  {phaseStart && (
                    <div className="flex items-baseline justify-between gap-3 border-b bg-muted/60 px-3 py-1.5 text-xs font-medium text-muted-foreground">
                      <span>{t(phaseKey(d.phase))}</span>
                      <span className="tabular">{t('method.total100')}</span>
                    </div>
                  )}
                  <div className="flex items-start gap-3 px-3 py-2.5">
                    <StatusIcon c={c} />
                    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className={cn('text-[0.8125rem] leading-snug', c.status === 'na' ? 'text-muted-foreground' : 'text-foreground')}>
                        <span className="tabular mr-1.5 text-xs font-semibold text-muted-foreground">{d.id}</span>
                        {t(checkKey(d.id))}
                      </span>
                      {c.status === 'hit' && c.reason && (
                        <span className="text-xs text-muted-foreground">
                          {c.reason}
                          {c.law && c.law !== '—' && <span className="text-faint"> · {c.law}</span>}
                        </span>
                      )}
                      {c.status === 'na' && <span className="text-xs text-faint">{t('uz.needs', { src: t(`src.${d.source}` as DictKey) })}</span>}
                    </div>
                    <span className={cn('tabular shrink-0 pt-px text-sm', c.status === 'hit' ? 'font-semibold text-foreground' : 'text-faint')}>
                      {c.status === 'hit' ? `+${c.points}` : CHECK_BY_ID.get(d.id)?.points}
                    </span>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </div>
  )
}

export { PHASES, groupOf }
