import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router'
import { ArrowRight, Eye, FileSearch, ListChecks, Siren } from 'lucide-react'
import { useCoverage, useMetrics } from '@/api/hooks'
import { type UzScores, useUzScores } from '@/api/use-uzscore'
import { DataTable } from '@/components/app/data-table'
import { KpiCard } from '@/components/app/kpi'
import { CountUp, Ring } from '@/components/app/motion'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { ChartSkeleton, EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { tenderColumns } from '@/components/app/tender-columns'
import { checkKey, groupOf, groupVar, phaseKey, phaseVar } from '@/components/app/uzscore'
import { ColumnChart, HBarChart, Legend } from '@/components/app/viz'
import { Button } from '@/components/ui/button'
import type { DictKey } from '@/i18n'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtPct, shortRegion } from '@/lib/format'
import { CHECKS, type CheckId, type DataSource, hasSignals, type Phase, PHASES } from '@/lib/uzscore'

/** Шаг гистограммы баллов 0..100 */
const STEP = 5

type CheckStat = { computed: number; fired: number }

function useStats(d: UzScores | undefined, computed: Record<string, CheckStat> | undefined) {
  return useMemo(() => {
    if (!d) return null
    const all = [...d.scores.values()]
    const hits = new Map<CheckId, number>()
    const evaluated = new Map<CheckId, number>(CHECKS.map((c) => [c.id, computed?.[c.id]?.computed ?? 0]))
    const mk = () => Array.from({ length: 100 / STEP }, (_, i) => ({ i, n: 0 }))
    const bins: Record<Phase, { i: number; n: number }[]> = { during: mk(), after: mk() }
    const zero: Record<Phase, number> = { during: 0, after: 0 }
    const signals: Record<Phase, number> = { during: 0, after: 0 }
    const regions = new Map<string, { name: string; action: number; total: number }>()
    for (const s of all) {
      for (const c of s.checks) if (c.status === 'hit') hits.set(c.id, (hits.get(c.id) ?? 0) + 1)
      for (const p of ['during', 'after'] as Phase[]) {
        const v = p === 'during' ? s.during : s.after
        if (v === 0) zero[p]++
        else {
          signals[p]++
          bins[p][Math.min(bins[p].length - 1, Math.floor(v / STEP))].n++
        }
      }
      const name = d.byId.get(s.tender_id)?.region ?? '—'
      const r = regions.get(name) ?? { name, action: 0, total: 0 }
      r.total++
      if (hasSignals(s)) r.action++
      regions.set(name, r)
    }
    const queue = d.lots
      .filter((l) => hasSignals(d.scores.get(l.tender_id)))
      .sort((a, b) => d.scores.get(b.tender_id)!.total - d.scores.get(a.tender_id)!.total)
    const live = CHECKS.filter((c) => (evaluated.get(c.id) ?? 0) > 0)
    const missing = [...new Set(CHECKS.filter((c) => !evaluated.get(c.id)).map((c) => c.source))]
    return {
      n: all.length,
      signals,
      hits,
      evaluated,
      bins,
      zero,
      queue,
      live,
      missing,
      regions: [...regions.values()].filter((r) => r.action > 0).sort((a, b) => b.action - a.action || b.total - a.total),
    }
  }, [d, computed])
}

export default function Overview() {
  const i18n = useI18n()
  const { t, locale, dt } = i18n
  const navigate = useNavigate()
  const q = useUzScores()
  const cov = useCoverage()
  const m = useMetrics()
  const computed = (m.data as { uzbekistan?: { checks?: Record<string, CheckStat> } } | undefined)?.uzbekistan?.checks
  const s = useStats(q.data, computed)
  const c = cov.data
  const columns = useMemo(() => tenderColumns(i18n, { compact: true, scores: q.data?.scores }), [i18n, q.data])
  const range = c?.published_range_catalog
  const n = (v: number) => fmtInt(v, locale)

  if (q.isError) {
    return (
      <Page>
        <PageHeader title={t('overview.title')} tail={t('overview.tail')} />
        <Panel>
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        </Panel>
      </Page>
    )
  }

  const dist = (phase: Phase) =>
    s ? (
      <div className="flex flex-col gap-3">
        <ColumnChart
          ariaLabel={t(phaseKey(phase))}
          height={220}
          touching
          labelEvery={2}
          format={n}
          data={s.bins[phase].map((b) => {
            const from = b.i * STEP
            return {
              key: String(b.i),
              label: String(from),
              value: b.n,
              color: phaseVar[phase],
              title: t('ov.dist_bin', { from, to: from + STEP - 1 }),
              rows: [{ label: t('overview.lots'), value: n(b.n) }],
            }
          })}
        />
        <p className="text-xs text-muted-foreground">
          {t('ov.dist_zero', { n: n(s.zero[phase]) })} · {t('ov.share_of', { pct: fmtPct(s.zero[phase] / Math.max(1, s.n), 0, locale) })}
        </p>
      </div>
    ) : (
      <Loading />
    )

  return (
    <Page>
      <Hero lots={s?.n} live={s?.live.length} signals={s?.signals} period={range ? `${fmtDate(range[0], locale)} — ${fmtDate(range[1], locale)}` : undefined} />

      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:gap-4 xl:grid-cols-4">
        <KpiCard
          icon={ListChecks}
          tone="brand"
          label={t('ov.kpi_lots')}
          value={s ? <CountUp value={s.n} format={n} /> : '—'}
          foot={range && `${fmtDate(range[0], locale)} — ${fmtDate(range[1], locale)}`}
          to="/tenders?scope=all"
          loading={!s}
        />
        <KpiCard
          icon={FileSearch}
          tone="high"
          label={t('ov.kpi_during')}
          value={s ? <CountUp value={s.signals.during} format={n} /> : '—'}
          foot={t('ov.kpi_during_foot')}
          to="/tenders"
          loading={!s}
        />
        <KpiCard
          icon={Eye}
          tone="medium"
          label={t('ov.kpi_after')}
          value={s ? <CountUp value={s.signals.after} format={n} /> : '—'}
          foot={t('ov.kpi_after_foot')}
          to="/tenders"
          loading={!s}
        />
        <KpiCard
          icon={Siren}
          tone="urgent"
          label={t('ov.kpi_top')}
          value={s && s.queue[0] ? <CountUp value={q.data!.scores.get(s.queue[0].tender_id)!.during} format={n} /> : '—'}
          foot={s?.queue[0]?.tender_id ?? t('ov.queue_empty')}
          to={s?.queue[0] ? `/tenders/${s.queue[0].tender_id}` : '/tenders'}
          loading={!s}
        />
      </section>

      <section className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Panel tint="var(--group-a)" title={t('uz.phase.during')} description={t('uz.phase_hint.during')}>
          {dist('during')}
        </Panel>
        <Panel tint="var(--group-c)" title={t('uz.phase.after')} description={t('uz.phase_hint.after')}>
          {dist('after')}
        </Panel>
      </section>

      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel tint="var(--group-c)" title={t('ov.top_checks')}>
          {s ? (
            <HBarChart
              ariaLabel={t('ov.top_checks')}
              labelWidth="16rem"
              format={n}
              data={CHECKS.filter((c) => s.hits.get(c.id))
                .sort((a, b) => (s.hits.get(b.id) ?? 0) - (s.hits.get(a.id) ?? 0))
                .map((c) => ({
                  key: c.id,
                  label: `${c.id} · ${t(checkKey(c.id))}`,
                  title: t(checkKey(c.id)),
                  value: s.hits.get(c.id) ?? 0,
                  total: s.evaluated.get(c.id) || s.n,
                  color: groupVar[groupOf(c.id)],
                  valueLabel: (
                    <>
                      {n(s.hits.get(c.id) ?? 0)}
                      <span className="font-normal text-muted-foreground"> / {n(s.evaluated.get(c.id) || s.n)}</span>
                    </>
                  ),
                }))}
            />
          ) : (
            <ChartSkeleton height={300} />
          )}
        </Panel>

        <Panel tint="var(--group-b)" title={t('ov.coverage')} to="/methodology" toLabel={t('nav.methodology')}>
          {s ? (
            <div className="flex flex-col gap-5">
              <div className="flex items-baseline gap-2">
                <span className="num-display text-[2.25rem]">
                  <CountUp value={s.live.length} />
                </span>
                <span className="text-sm text-muted-foreground">/ {CHECKS.length}</span>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {PHASES.map((p) => {
                  const all = CHECKS.filter((c) => c.phase === p.id)
                  const live = all.filter((c) => s.evaluated.get(c.id))
                  return (
                    <div
                      key={p.id}
                      className="relative flex flex-col gap-2 overflow-hidden rounded-md border bg-tile p-3"
                      style={{ background: `linear-gradient(160deg, color-mix(in oklab, ${phaseVar[p.id]} 10%, var(--tile)), var(--tile) 70%)` }}
                    >
                      <span className="text-xs text-muted-foreground">{t(phaseKey(p.id))}</span>
                      <span className="flex gap-1" aria-label={`${live.length} / ${all.length}`}>
                        {all.map((c) => (
                          <span
                            key={c.id}
                            title={`${c.id} · ${t(checkKey(c.id))}`}
                            className="h-1.5 flex-1 rounded-full bg-bar"
                            style={s.evaluated.get(c.id) ? { background: phaseVar[p.id] } : undefined}
                          />
                        ))}
                      </span>
                      <span className="tabular text-sm font-semibold">
                        {live.length}
                        <span className="font-normal text-muted-foreground"> / {all.length}</span>
                      </span>
                    </div>
                  )
                })}
              </div>
              {s.missing.length > 0 && (
                <div className="flex flex-col gap-2">
                  <span className="text-xs font-medium text-muted-foreground">{t('ov.needs')}</span>
                  <ul className="flex flex-wrap gap-1.5">
                    {s.missing.map((src: DataSource) => (
                      <li key={src} className="rounded border bg-card px-2 py-1 text-xs">
                        {t(`src.${src}` as DictKey)}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : (
            <ChartSkeleton height={300} />
          )}
        </Panel>
      </section>

      {s && s.regions.length > 0 && (
        <Panel tint="var(--group-d)" title={t('ov.regions')}>
          <div className="flex flex-col gap-4">
            <Legend
              items={[
                { label: t('ov.with_signals'), color: 'var(--risk-medium)' },
                { label: t('overview.lots'), color: 'var(--bar)' },
              ]}
            />
            <HBarChart
              ariaLabel={t('ov.regions')}
              labelWidth="8.5rem"
              data={s.regions.map((r) => ({
                key: r.name,
                label: shortRegion(dt(r.name)),
                title: dt(r.name),
                color: 'var(--risk-medium)',
                value: r.action,
                total: r.total,
                valueLabel: (
                  <>
                    {n(r.action)}
                    <span className="font-normal text-muted-foreground"> / {n(r.total)}</span>
                  </>
                ),
              }))}
            />
          </div>
        </Panel>
      )}

      <Panel title={t('ov.queue')} to="/tenders" toLabel={t('overview.all_tenders')}>
        {s ? (
          <DataTable
            data={s.queue}
            columns={columns}
            pageSize={15}
            onRowClick={(r) => navigate(`/tenders/${r.tender_id}`)}
            empty={<EmptyState title={t('ov.queue_empty')} hint={t('ov.queue_empty_hint')} />}
          />
        ) : (
          <TableSkeleton rows={8} cols={7} />
        )}
      </Panel>
    </Page>
  )
}

function Loading() {
  return <ChartSkeleton height={240} />
}

/** Тёмная шапка обзора: период, сколько лотов, у скольких есть сигналы в каждом из двух баллов. */
function Hero({ lots, live, signals, period }: { lots?: number; live?: number; signals?: Record<Phase, number>; period?: string }) {
  const { t, locale } = useI18n()
  const n = (v: number) => fmtInt(v, locale)
  return (
    <section className="hero rounded-xl px-5 py-6 md:px-8 md:py-8">
      <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex min-w-0 flex-col gap-3">
          <span className="w-fit rounded-full border border-white/15 bg-white/10 px-2.5 py-1 text-[0.6875rem] font-semibold tracking-wide text-white/85 uppercase backdrop-blur">
            UzBrias · 2 × 0–100
          </span>
          <h1 className="text-[1.75rem] leading-tight font-semibold tracking-[-0.02em] text-balance md:text-[2.25rem]">
            {t('overview.title')} <span className="text-gradient">{t('overview.tail')}</span>
          </h1>
          {period && <p className="tabular text-sm text-white/65">{period}</p>}
          <div className="mt-1 flex flex-wrap gap-2">
            <Button asChild className="bg-white text-[#0b1430] hover:bg-white/90">
              <Link to="/tenders">
                {t('overview.all_tenders')}
                <ArrowRight />
              </Link>
            </Button>
            <Button asChild variant="ghost" className="text-white hover:bg-white/10 hover:text-white">
              <Link to="/methodology">{t('nav.methodology')}</Link>
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-6 md:gap-8">
          <div className="flex flex-col gap-2.5">
            <span className="text-xs text-white/65">{t('ov.kpi_lots')}</span>
            <span className="num-display text-[2.5rem] md:text-[3rem]">{lots === undefined ? '—' : <CountUp value={lots} format={n} />}</span>
            {signals && (
              <ul className="flex flex-wrap gap-1.5">
                {(['during', 'after'] as Phase[]).map((p) => (
                  <li key={p} className="inline-flex h-6 items-center gap-1.5 rounded-full bg-white/10 px-2.5 text-xs text-white/90">
                    <span className="size-2 rounded-full" style={{ background: phaseVar[p] }} />
                    {t(phaseKey(p))}
                    <span className="tabular font-semibold text-white">{n(signals[p])}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <Ring
            value={live ?? 0}
            max={CHECKS.length}
            size={128}
            stroke={10}
            color="url(#uz-hero-ring)"
            track="rgb(255 255 255 / 0.12)"
            label={`${t('ov.coverage')}: ${live ?? 0} / ${CHECKS.length}`}
          >
            <svg width="0" height="0" className="absolute" aria-hidden>
              <defs>
                <linearGradient id="uz-hero-ring" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0" stopColor="#7fd6ff" />
                  <stop offset="1" stopColor="#a68af5" />
                </linearGradient>
              </defs>
            </svg>
            <span className="num-display text-[2rem]">{live === undefined ? '—' : <CountUp value={live} />}</span>
            <span className="mt-1 text-[0.6875rem] text-white/65">/ {CHECKS.length}</span>
            <span className="mt-1 max-w-[6.5rem] text-[0.625rem] leading-tight text-white/65">{t('ov.coverage')}</span>
          </Ring>
        </div>
      </div>
    </section>
  )
}
