import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { AlertTriangle, CheckCircle2, Lock, RotateCcw, Save, SlidersHorizontal, Undo2 } from 'lucide-react'
import { useCriteria, useSaveCriteria } from '@/api/hooks'
import type { Criteria, CriteriaCheck, CriteriaInput, CriteriaParam, Phase } from '@/api/types'
import { ErrorState, Loading, Page, PageHeader, Section } from '@/components/app/kit'
import { btnPrimary, btnSecondary, fieldCls } from '@/lib/ui'
import { useI18n, type DictKey } from '@/i18n'
import { fmtDateTime, fmtInt } from '@/lib/format'
import { cn } from '@/lib/utils'

/* Черновик: что набрано в полях (строки — чтобы можно было стереть и ввести заново). */
interface Draft {
  checks: Record<string, { enabled: boolean; points: string }>
  params: Record<string, string>
}

const PHASES: Phase[] = ['during', 'after']

/** Доли (0,7) показываем в процентах (70). */
const toShown = (p: CriteriaParam, v: number) => (p.kind === 'share' ? +(v * 100).toFixed(2) : v)
const fromShown = (p: CriteriaParam, v: number) => (p.kind === 'share' ? +(v / 100).toFixed(4) : v)
const num = (s: string) => (s.trim() === '' ? NaN : Number(s.replace(',', '.')))

function draftOf(c: Criteria): Draft {
  return {
    checks: Object.fromEntries(c.checks.map((x) => [x.id, { enabled: x.enabled, points: String(x.points) }])),
    params: Object.fromEntries(c.checks.flatMap((x) => x.params.map((p) => [p.key, String(toShown(p, p.value))]))),
  }
}

function pointsError(s: string, max: number): boolean {
  const v = num(s)
  return !Number.isInteger(v) || v < 1 || v > max
}

function paramError(p: CriteriaParam, s: string): boolean {
  const v = num(s)
  if (Number.isNaN(v)) return true
  if (p.kind === 'int' && !Number.isInteger(v)) return true
  return v < toShown(p, p.min) || v > toShown(p, p.max)
}

/* ------------------------------------------------------------------ одна проверка */

function CheckCard({
  c,
  d,
  maxPoints,
  readOnly,
  onToggle,
  onPoints,
  onParam,
}: {
  c: CriteriaCheck
  d: Draft
  maxPoints: number
  readOnly: boolean
  onToggle: (v: boolean) => void
  onPoints: (v: string) => void
  onParam: (key: string, v: string) => void
}) {
  const { t, l } = useI18n()
  const row = d.checks[c.id]
  const on = row.enabled
  const badPoints = pointsError(row.points, maxPoints)
  return (
    <li className={cn('sheet flex flex-col gap-3 p-4 transition-opacity', !on && 'opacity-60')}>
      <div className="flex items-start gap-3">
        <button
          type="button"
          role="switch"
          aria-checked={on}
          aria-label={t(on ? 'crit.turn_off' : 'crit.turn_on', { id: c.id })}
          disabled={readOnly}
          onClick={() => onToggle(!on)}
          className={cn(
            'mt-0.5 inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors focus-visible:ring-3 focus-visible:ring-primary/30 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60',
            on ? 'bg-primary' : 'bg-muted-foreground/30',
          )}
        >
          <span className={cn('block size-5 rounded-full bg-white shadow transition-transform', on ? 'translate-x-5' : 'translate-x-0')} />
        </button>
        <div className="min-w-0 flex-1">
          <p className="font-semibold">
            <span className="ident mr-2">{c.id}</span>
            {l(c.title)}
          </p>
          <p className="text-[0.8125rem] text-muted-foreground">
            {c.law}
            {!on && <> · <span className="font-semibold text-foreground">{t('crit.off')}</span></>}
          </p>
        </div>
        <label className="flex shrink-0 flex-col items-end gap-1 text-[0.8125rem]">
          <span className="text-muted-foreground">{t('crit.points')}</span>
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={maxPoints}
            step={1}
            value={row.points}
            disabled={readOnly || !on}
            onChange={(e) => onPoints(e.target.value)}
            aria-invalid={badPoints}
            aria-label={t('crit.points_of', { id: c.id })}
            className={cn(fieldCls, 'num h-9 w-20 text-right font-semibold', badPoints && 'border-destructive')}
          />
          {String(c.default_points) !== row.points && (
            <button type="button" disabled={readOnly} className="text-primary underline disabled:no-underline" onClick={() => onPoints(String(c.default_points))}>
              {t('crit.default_val', { v: c.default_points })}
            </button>
          )}
        </label>
      </div>
      {c.params.length > 0 && (
        <div className="grid gap-3 border-t pt-3 @2xl:grid-cols-2">
          {c.params.map((p) => {
            const s = d.params[p.key]
            const bad = paramError(p, s)
            const def = toShown(p, p.default)
            return (
              <label key={p.key} className="flex flex-col gap-1 text-[0.8125rem]">
                <span>{l(p.label)}</span>
                <span className="flex items-center gap-2">
                  <input
                    type="number"
                    inputMode="decimal"
                    step={p.kind === 'int' ? 1 : 'any'}
                    min={toShown(p, p.min)}
                    max={toShown(p, p.max)}
                    value={s}
                    disabled={readOnly || !on}
                    onChange={(e) => onParam(p.key, e.target.value)}
                    aria-invalid={bad}
                    className={cn(fieldCls, 'num h-9 w-28 text-right', bad && 'border-destructive')}
                  />
                  <span className="text-muted-foreground">{l(p.unit)}</span>
                  {num(s) !== def && (
                    <button type="button" disabled={readOnly} className="ml-auto text-primary underline disabled:no-underline" onClick={() => onParam(p.key, String(def))}>
                      {t('crit.default_val', { v: def })}
                    </button>
                  )}
                </span>
                {bad && (
                  <span className="text-destructive">
                    {t('crit.range', { min: toShown(p, p.min), max: toShown(p, p.max) })}
                    {p.kind === 'int' ? ` · ${t('crit.integer')}` : ''}
                  </span>
                )}
              </label>
            )
          })}
        </div>
      )}
    </li>
  )
}

/* ------------------------------------------------------------------ страница */

export default function CriteriaPage() {
  const { t } = useI18n()
  const q = useCriteria()
  const save = useSaveCriteria()
  const c = q.data
  const [draft, setDraft] = useState<Draft | null>(null)
  const [from, setFrom] = useState<Criteria | undefined>(undefined)

  // черновик заново из ответа сервера: первый вход и после сохранения / сброса
  if (c && c !== from) {
    setFrom(c)
    setDraft(draftOf(c))
  }

  const base = useMemo(() => (c ? draftOf(c) : null), [c])
  const readOnly = !c?.editable || save.isPending

  const state = useMemo(() => {
    if (!c || !draft || !base) return null
    const totals = Object.fromEntries(
      PHASES.map((ph) => [
        ph,
        c.checks
          .filter((x) => x.phase === ph && draft.checks[x.id].enabled)
          .reduce((s, x) => s + (Number.isFinite(num(draft.checks[x.id].points)) ? num(draft.checks[x.id].points) : 0), 0),
      ]),
    ) as Record<Phase, number>
    let invalid = 0
    for (const x of c.checks) {
      if (!draft.checks[x.id].enabled) continue
      if (pointsError(draft.checks[x.id].points, c.max_points)) invalid++
      for (const p of x.params) if (paramError(p, draft.params[p.key])) invalid++
    }
    const changed =
      c.checks.filter(
        (x) =>
          draft.checks[x.id].enabled !== base.checks[x.id].enabled ||
          num(draft.checks[x.id].points) !== num(base.checks[x.id].points) ||
          x.params.some((p) => num(draft.params[p.key]) !== num(base.params[p.key])),
      ).length
    const isDefault = c.checks.every(
      (x) =>
        draft.checks[x.id].enabled &&
        num(draft.checks[x.id].points) === x.default_points &&
        x.params.every((p) => num(draft.params[p.key]) === toShown(p, p.default)),
    )
    return { totals, invalid, changed, isDefault }
  }, [c, draft, base])

  const set = (fn: (d: Draft) => Draft) => setDraft((d) => (d ? fn(d) : d))

  const submit = () => {
    if (!c || !draft) return
    const input: CriteriaInput = { checks: {}, params: {} }
    for (const x of c.checks) {
      const row = draft.checks[x.id]
      input.checks[x.id] = { enabled: row.enabled, points: row.enabled ? num(row.points) : x.points }
      for (const p of x.params) {
        // у выключенной проверки пороги не меняются: берём сохранённые
        input.params[p.key] = row.enabled ? fromShown(p, num(draft.params[p.key])) : p.value
      }
    }
    save.mutate(input)
  }

  const resetDefaults = () => {
    if (!c) return
    set(() => ({
      checks: Object.fromEntries(c.checks.map((x) => [x.id, { enabled: true, points: String(x.default_points) }])),
      params: Object.fromEntries(c.checks.flatMap((x) => x.params.map((p) => [p.key, String(toShown(p, p.default))]))),
    }))
  }

  const done = save.data?.rescored
  return (
    <Page>
      <PageHeader
        icon={SlidersHorizontal}
        title={t('crit.title')}
        lead={t('crit.lead')}
        actions={
          c && (
            <Link to="/how#scale" className={btnSecondary}>
              {t('crit.to_how')}
            </Link>
          )
        }
      />
      {q.isPending && <Loading rows={12} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {c && draft && state && (
        <>
          {!c.editable && (
            <p className="mb-4 flex items-center gap-2 border-l-4 border-rule bg-subtle px-4 py-3 text-[0.9375rem]">
              <Lock className="size-4 shrink-0" aria-hidden />
              {c.readonly_reason ?? t('crit.readonly')}
            </p>
          )}

          {/* панель: суммы по стадиям, действия и итог сохранения — прилипает к верху при прокрутке */}
          <div className="sticky top-16 z-10 -mx-1 mb-6 rounded-xl border bg-paper/95 px-4 py-3 shadow-sm backdrop-blur">
            <div className="flex flex-col gap-3 @3xl:flex-row @3xl:items-center @3xl:justify-between">
              <div className="flex flex-wrap gap-x-6 gap-y-1 text-[0.9375rem]">
                {PHASES.map((ph) => {
                  const n = state.totals[ph]
                  const off = n !== c.target
                  return (
                    <span key={ph} className="num">
                      {t(`crit.phase.${ph}` as DictKey)}: <b className={cn(off && 'text-lvl-high')}>{fmtInt(n, t)}</b> / {c.target}
                      {off && <AlertTriangle className="ml-1 inline size-4 text-lvl-high" aria-label={t('crit.not_100')} />}
                    </span>
                  )
                })}
                <span className="text-muted-foreground">
                  {state.changed ? t('crit.unsaved', { n: state.changed }) : c.customized ? t('crit.customized') : t('crit.defaults')}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={btnSecondary} disabled={readOnly || !state.changed} onClick={() => setDraft(base)}>
                  <Undo2 className="size-4" aria-hidden />
                  {t('crit.undo')}
                </button>
                <button type="button" className={btnSecondary} disabled={readOnly || state.isDefault} onClick={resetDefaults}>
                  <RotateCcw className="size-4" aria-hidden />
                  {t('crit.reset')}
                </button>
                <button type="button" className={btnPrimary} disabled={readOnly || !state.changed || state.invalid > 0} onClick={submit}>
                  <Save className="size-4" aria-hidden />
                  {save.isPending ? t('crit.saving', { n: fmtInt(c.n_lots, t) }) : t('crit.save', { n: fmtInt(c.n_lots, t) })}
                </button>
              </div>
            </div>
            <div aria-live="polite" className="text-[0.9375rem] empty:hidden [&>p]:mt-2">
              {state.invalid > 0 && <p className="text-destructive">{t('crit.invalid', { n: state.invalid })}</p>}
              {save.isError && (
                <p className="text-destructive">
                  {t('crit.failed')}: {(save.error as Error).message}
                </p>
              )}
              {done && !save.isPending && !state.changed && (
                <p className="flex flex-wrap items-center gap-x-2">
                  <CheckCircle2 className="size-4 shrink-0 text-lvl-low" aria-hidden />
                  {t('crit.done', { n: fmtInt(done.n_lots, t), changed: fmtInt(done.changed, t), s: done.seconds })}
                  <Link to="/tenders" className="text-primary underline">{t('crit.open_queue')}</Link>
                </p>
              )}
            </div>
          </div>

          {PHASES.some((ph) => state.totals[ph] !== c.target) && (
            <p className="mb-4 border-l-4 border-lvl-high bg-subtle px-4 py-3 text-[0.9375rem]">{t('crit.sum_note', { target: c.target })}</p>
          )}

          <p className="mb-6 text-sm text-muted-foreground">
            {c.scored_at && t('crit.scored_at', { date: fmtDateTime(c.scored_at, t) })}
            {c.updated_at && ` ${t('crit.updated_at', { date: fmtDateTime(c.updated_at, t) })}`}
          </p>

          {PHASES.map((ph) => (
            <Section
              key={ph}
              id={`crit-${ph}`}
              title={`${t(`crit.phase.${ph}` as DictKey)} · ${t('crit.n_on', { on: c.checks.filter((x) => x.phase === ph && draft.checks[x.id].enabled).length, all: c.totals[ph].n_total })}`}
              className="mt-8"
            >
              <ul className="grid gap-3 @5xl:grid-cols-2">
                {c.checks
                  .filter((x) => x.phase === ph)
                  .map((x) => (
                    <CheckCard
                      key={x.id}
                      c={x}
                      d={draft}
                      maxPoints={c.max_points}
                      readOnly={readOnly}
                      onToggle={(v) => set((d) => ({ ...d, checks: { ...d.checks, [x.id]: { ...d.checks[x.id], enabled: v } } }))}
                      onPoints={(v) => set((d) => ({ ...d, checks: { ...d.checks, [x.id]: { ...d.checks[x.id], points: v } } }))}
                      onParam={(k, v) => set((d) => ({ ...d, params: { ...d.params, [k]: v } }))}
                    />
                  ))}
              </ul>
            </Section>
          ))}
          <p className="mt-8 text-sm text-muted-foreground">{t('crit.footer')}</p>
        </>
      )}
    </Page>
  )
}
