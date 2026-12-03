import { Link } from 'react-router'
import { ArrowRight, ChevronRight, Eye, FileWarning, ListChecks, Siren, type LucideIcon } from 'lucide-react'
import { useMethodology, useOverview } from '@/api/hooks'
import type { HistogramBin, Level, Overview as OverviewData } from '@/api/types'
import { ErrorState, HelpTip, LevelBadge, Loading, Page, Section } from '@/components/app/kit'
import { TenderBasics } from '@/components/app/plain'
import { TenderTable } from '@/components/app/tender-table'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtPct } from '@/lib/format'
import { LEVELS, levelKey, levelVar } from '@/lib/risk'
import { cn } from '@/lib/utils'

/** Диапазоны баллов уровней из методики: «50–100». Пороги — только в bidrig/rules.py. */
function useLevelRanges(): Partial<Record<Level, string>> {
  const m = useMethodology()
  const lv = m.data?.scale.levels
  if (!lv?.length) return {}
  const mins = lv.map((x) => x.min).sort((a, b) => a - b)
  const out: Partial<Record<Level, string>> = {}
  for (const x of lv) {
    const next = mins.find((v) => v > x.min)
    out[x.id] = `${x.min}–${next === undefined ? 100 : next - 1}`
  }
  return out
}

/* ------------------------------------------------------------------ hero */

/** Яркие точки уровней для тёмного баннера (на тёмном фоне приглушённые цвета уровней не видны). */
const HERO_DOT: Record<Level, string> = { urgent: '#fb7185', high: '#fb923c', medium: '#facc15', low: '#4ade80' }

function Ring({ share, n }: { share: number | null; n: number }) {
  const { t } = useI18n()
  const r = 52
  const c = 2 * Math.PI * r
  const v = Math.max(0, Math.min(1, share ?? 0))
  return (
    <div className="relative size-36 shrink-0" role="img" aria-label={`${t('kpi.coverage')}: ${fmtPct(share, t)}`}>
      <svg viewBox="0 0 128 128" className="size-full -rotate-90">
        <defs>
          <linearGradient id="ring-g" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#60a5fa" />
            <stop offset="100%" stopColor="#38bdf8" />
          </linearGradient>
        </defs>
        <circle cx="64" cy="64" r={r} fill="none" stroke="rgb(255 255 255 / 0.1)" strokeWidth="10" />
        <circle
          cx="64"
          cy="64"
          r={r}
          fill="none"
          stroke="url(#ring-g)"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${c * v} ${c}`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="num text-[1.875rem] leading-none font-bold">{fmtPct(share, t)}</span>
        <span className="mt-1 max-w-[6.5rem] text-[0.6875rem] leading-tight text-white/65">
          {t('overview.coverage_ring')} · {n}
        </span>
      </div>
    </div>
  )
}

function Hero({ o }: { o: OverviewData }) {
  const { t } = useI18n()
  return (
    <section
      className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#081a45] via-[#0b2a6b] to-[#0a3fd0] p-6 text-white shadow-xl shadow-blue-950/20 md:p-8"
      aria-labelledby="hero-h"
    >
      {/* тонкая сетка на фоне */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-[0.07]"
        style={{
          backgroundImage: 'linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px)',
          backgroundSize: '36px 36px',
          maskImage: 'linear-gradient(90deg, transparent 30%, #000 75%)',
        }}
      />
      <div className="relative grid items-center gap-8 @4xl:grid-cols-[minmax(0,1fr)_auto]">
        <div>
          <span className="inline-flex rounded-full border border-white/20 bg-white/5 px-3 py-1 text-[0.6875rem] font-semibold tracking-[0.08em] uppercase">
            {t('overview.hero_badge')}
          </span>
          <h1 id="hero-h" className="mt-4 text-[1.875rem] leading-[1.15] font-bold tracking-tight text-balance md:text-[2.25rem]">
            {t('overview.hero_a')}{' '}
            <span className="bg-gradient-to-r from-[#7dd3fc] via-[#93c5fd] to-[#38bdf8] bg-clip-text text-transparent">
              {t('overview.hero_b')}
            </span>
          </h1>
          <p className="num mt-2 text-white/70">
            {fmtDate(o.period?.[0], t)} — {fmtDate(o.period?.[1], t)}
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Link
              to="/tenders"
              className="inline-flex h-10 items-center gap-2 rounded-lg bg-white px-4 text-sm font-semibold text-[#081a45] hover:bg-white/90"
            >
              {t('overview.all_lots')}
              <ArrowRight className="size-4" aria-hidden />
            </Link>
            <Link to="/how" className="inline-flex h-10 items-center px-2 text-sm font-semibold text-white/90 hover:text-white">
              {t('nav.how')}
            </Link>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-8">
          <div>
            <p className="text-sm text-white/65">{t('kpi.scored')}</p>
            <p className="num mt-1 text-[3.25rem] leading-none font-bold tracking-tight">{fmtInt(o.n_scored, t)}</p>
            <ul className="mt-4 flex max-w-[17rem] flex-wrap gap-1.5">
              {LEVELS.map((l) => (
                <li key={l}>
                  <Link
                    to={`/tenders?level=${l}`}
                    className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-1 text-xs hover:bg-white/15"
                  >
                    <span className="size-2 rounded-full" style={{ background: HERO_DOT[l] }} aria-hidden />
                    {t(levelKey[l])}
                    <span className="num font-semibold">{fmtInt(o.levels[l], t)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
          <Ring share={o.checks_computed_share} n={o.n_checks} />
        </div>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ цветные карточки */

function KpiCard({
  to,
  icon: Icon,
  title,
  value,
  sub,
  gradient,
}: {
  to: string
  icon: LucideIcon
  title: string
  value: string
  sub: string
  gradient: string
}) {
  return (
    <Link
      to={to}
      className={cn(
        'group relative flex flex-col overflow-hidden rounded-2xl p-5 text-white shadow-lg transition-transform hover:-translate-y-0.5',
        gradient,
      )}
    >
      <span aria-hidden className="pointer-events-none absolute -top-10 -right-10 size-36 rounded-full bg-white/10 blur-2xl" />
      <div className="flex items-center gap-3">
        <span className="flex size-9 items-center justify-center rounded-lg bg-white/15">
          <Icon className="size-[1.1rem]" aria-hidden />
        </span>
        <span className="flex-1 text-sm font-semibold">{title}</span>
        <ChevronRight className="size-4 opacity-60 transition-transform group-hover:translate-x-0.5" aria-hidden />
      </div>
      <p className="num mt-4 text-[2.25rem] leading-none font-bold tracking-tight">{value}</p>
      <p className="mt-2 text-[0.8125rem] text-white/80">{sub}</p>
    </Link>
  )
}

/* ------------------------------------------------------------------ график и уровни */

function Histogram({ bins }: { bins: HistogramBin[] }) {
  const { t } = useI18n()
  const max = Math.max(1, ...bins.map((b) => b.count))
  const W = 640
  const H = 230
  const pad = { l: 8, r: 8, t: 24, b: 28 }
  const bw = (W - pad.l - pad.r) / bins.length
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - Math.sqrt(v / max))
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-labelledby="hist-cap">
        {[0.25, 0.5, 0.75].map((g) => (
          <line key={g} x1={pad.l} x2={W - pad.r} y1={pad.t + (H - pad.t - pad.b) * g} y2={pad.t + (H - pad.t - pad.b) * g} stroke="var(--rule)" />
        ))}
        {bins.map((b, i) => {
          const x = pad.l + i * bw
          const top = b.count ? y(b.count) : H - pad.b
          return (
            <g key={b.from}>
              <rect x={x + 5} y={top} width={bw - 10} height={Math.max(0, H - pad.b - top)} rx="5" fill={levelVar[b.level]} opacity="0.88" />
              <text x={x + bw / 2} y={top - 7} textAnchor="middle" className="num fill-foreground text-[12px] font-semibold">
                {fmtInt(b.count, t)}
              </text>
              <text x={x + bw / 2} y={H - 9} textAnchor="middle" className="num fill-muted-foreground text-[11px]">
                {b.from}–{b.to}
              </text>
            </g>
          )
        })}
        <line x1={pad.l} x2={W - pad.r} y1={H - pad.b} y2={H - pad.b} stroke="var(--border)" />
      </svg>
      <figcaption id="hist-cap" className="mt-2 text-[0.8125rem] text-muted-foreground">
        {t('overview.hist_caption')}
      </figcaption>
    </figure>
  )
}

function LevelsCard({ o, ranges }: { o: OverviewData; ranges: Partial<Record<Level, string>> }) {
  const { t } = useI18n()
  const total = Math.max(1, o.n_scored)
  return (
    <div className="sheet flex flex-col p-5">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-[1.0625rem] font-semibold before:h-4 before:w-1 before:rounded-full before:bg-primary">
          {t('overview.levels_title')}
        </h2>
        <Link to="/how#scale" className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline">
          {t('overview.levels_link')}
          <ArrowRight className="size-3.5" aria-hidden />
        </Link>
      </div>
      {/* доли уровней одной полосой */}
      <div className="flex h-3 overflow-hidden rounded-full bg-muted" aria-hidden>
        {LEVELS.map((l) => (
          <span key={l} style={{ width: `${(o.levels[l] / total) * 100}%`, background: levelVar[l] }} />
        ))}
      </div>
      <ul className="mt-4 flex flex-col divide-y divide-rule">
        {LEVELS.map((l) => (
          <li key={l}>
            <Link to={`/tenders?level=${l}`} className="flex items-center gap-3 py-3 hover:bg-subtle">
              <LevelBadge level={l} />
              <span className="flex-1 text-sm text-muted-foreground">{ranges[l] ? t('overview.lvl_range', { from: ranges[l].split('–')[0], to: ranges[l].split('–')[1] }) : ''}</span>
              <span className="text-right">
                <span className="num block font-bold">{fmtInt(o.levels[l], t)}</span>
                <span className="num block text-xs text-muted-foreground">{fmtPct(o.n_scored ? o.levels[l] / o.n_scored : null, t)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="mt-auto pt-3 text-[0.8125rem] text-muted-foreground">{t('overview.levels_note')}</p>
    </div>
  )
}

/* ------------------------------------------------------------------ страница */

export default function Overview() {
  const { t } = useI18n()
  const q = useOverview()
  const ranges = useLevelRanges()
  const o = q.data
  const range = (l: Level) => {
    const r = ranges[l]?.split('–')
    return r ? t('overview.lvl_range', { from: r[0], to: r[1] }) : ''
  }

  return (
    <Page>
      {q.isPending && <Loading rows={8} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {o && (
        <>
          <Hero o={o} />
          <TenderBasics />

          <div className="mt-5 grid gap-4 @lg:grid-cols-2 @5xl:grid-cols-4">
            <KpiCard
              to="/tenders?level=urgent"
              icon={Siren}
              title={t('kpi.urgent')}
              value={fmtInt(o.levels.urgent, t)}
              sub={t('kpi.urgent_sub')}
              gradient="bg-gradient-to-br from-[#4a0d1c] via-[#7a1630] to-[#b4233c] shadow-rose-950/20"
            />
            <KpiCard
              to="/tenders?level=high"
              icon={FileWarning}
              title={t('level.high')}
              value={fmtInt(o.levels.high, t)}
              sub={range('high')}
              gradient="bg-gradient-to-br from-[#c0263b] to-[#f2705f] shadow-red-900/20"
            />
            <KpiCard
              to="/tenders?level=medium"
              icon={Eye}
              title={t('level.medium')}
              value={fmtInt(o.levels.medium, t)}
              sub={range('medium')}
              gradient="bg-gradient-to-br from-[#d4670a] to-[#f4b73a] shadow-amber-900/20"
            />
            <KpiCard
              to="/tenders"
              icon={ListChecks}
              title={t('kpi.queue')}
              value={fmtInt(o.n_queue, t)}
              sub={t('kpi.queue_sub', { levels: o.queue_levels.map((l) => t(levelKey[l]).toLowerCase()).join(', ') })}
              gradient="bg-gradient-to-br from-[#0a3fd0] to-[#14b8ff] shadow-blue-900/20"
            />
          </div>

          <div className="mt-5 grid gap-5 @5xl:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]">
            <div className="sheet p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                <h2 className="flex items-center gap-2 text-[1.0625rem] font-semibold before:h-4 before:w-1 before:rounded-full before:bg-primary">
                  {t('overview.hist_title')}
                  <HelpTip label={t('overview.hist_title')} source={t('help.src_overview')}>
                    {t('overview.hist_help')}
                  </HelpTip>
                </h2>
                <ul className="flex flex-wrap gap-3 text-xs text-muted-foreground">
                  {[...LEVELS].reverse().map((l) => (
                    <li key={l} className="flex items-center gap-1.5">
                      <span className="size-2.5 rounded-sm" style={{ background: levelVar[l] }} aria-hidden />
                      {t(levelKey[l])}
                    </li>
                  ))}
                </ul>
              </div>
              <Histogram bins={o.histogram} />
            </div>
            <LevelsCard o={o} ranges={ranges} />
          </div>

          <Section
            title={t('overview.top_title')}
            className="mt-8"
            aside={
              <Link to="/tenders" className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline">
                {t('overview.open_queue')}
                <ArrowRight className="size-3.5" aria-hidden />
              </Link>
            }
          >
            <TenderTable rows={o.top} caption={t('overview.top_title')} />
          </Section>
        </>
      )}
    </Page>
  )
}
