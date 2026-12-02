import { useMemo } from 'react'
import { Link, useParams } from 'react-router'
import { AlertCircle, ArrowLeft, ExternalLink, FileText } from 'lucide-react'
import { useAllTenders, useMetrics, useTender } from '@/api/hooks'
import type { Bid, GroupSummary, TenderDetail } from '@/api/types'
import { BigNumber } from '@/components/app/kpi'
import { ProtocolLink } from '@/components/app/links'
import { ArrowLink, Field, Page, PageHeader, Panel } from '@/components/app/page'
import { RiskBadge } from '@/components/app/risk'
import { ChartSkeleton, ErrorState } from '@/components/app/states'
import { ArcGauge, Legend, WeightBar } from '@/components/app/viz'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtNum, fmtPct, fmtUzs, fmtUzsFull, num, shortName } from '@/lib/format'
import { inQueue, SCORE_MAX } from '@/lib/risk'
import { cn } from '@/lib/utils'

/** Веса узбекского балла лота (metrics.uzbekistan.weights) — запасные, если метрики не пришли. */
export const LOT_WEIGHTS: Record<string, number> = {
  coalition_score: 0.44,
  cover_at_start: 0.18,
  group_repeat: 0.12,
  winner_rotation: 0.08,
  winner_customer_repeat: 0.08,
  rel_distance_vs_history: 0.07,
  outside_winner_share: 0.03,
}
/** Максимальные веса компонентов балла группы (bidrig/coalitions.py). */
export const GROUP_WEIGHTS: Record<string, number> = { directed_cover: 0.5, exact_buyer: 0.25, exact_winner: 0.1, ml: 0.15 }

function BackLink() {
  const { t } = useI18n()
  return (
    <Link to="/tenders" className="inline-flex w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft className="size-4" /> {t('tender.back')}
    </Link>
  )
}

export default function TenderPage() {
  const { id } = useParams()
  const { t, locale } = useI18n()
  const q = useTender(id)
  const all = useAllTenders()
  const metrics = useMetrics()
  const d = q.data
  const weights = metrics.data?.uzbekistan?.weights ?? LOT_WEIGHTS

  const rank = useMemo(() => {
    const queue = (all.data?.items ?? []).filter((x) => inQueue(x.risk_level))
    const i = queue.findIndex((x) => x.tender_id === id)
    return i >= 0 ? { rank: i + 1, n: queue.length } : null
  }, [all.data, id])

  if (q.isError) {
    return (
      <Page>
        <PageHeader back={<BackLink />} title={t('tender.title')} tail={id} />
        <Panel>
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        </Panel>
      </Page>
    )
  }

  const tr = d?.tender
  const start = d?.starting_price_uzs ?? num(tr?.starting_price_uzs) ?? num(tr?.estimated_price)
  const winBid = num(tr?.winning_price_uzs) ?? num(tr?.winning_bid)
  const insufficient = d?.insufficient_data || d?.risk_level === 'insufficient_data'

  return (
    <Page>
      <PageHeader
        back={<BackLink />}
        title={t('tender.title')}
        tail={id}
        description={d ? (d.title ?? tr?.title ?? null) : <span className="inline-block h-5 w-96 max-w-full animate-pulse rounded bg-card" />}
        actions={
          d && (
            <>
              {d.protocol_url && (
                <Button asChild className="h-11 px-5">
                  <a href={d.protocol_url} target="_blank" rel="noreferrer">
                    <FileText /> {t('common.protocol_pdf')}
                  </a>
                </Button>
              )}
              {d.source_url && (
                <Button asChild variant="secondary" className="h-11 bg-card px-5 hover:bg-tile">
                  <a href={d.source_url} target="_blank" rel="noreferrer">
                    <ExternalLink /> {t('common.portal_card')}
                  </a>
                </Button>
              )}
            </>
          )
        }
      />

      {!d ? (
        <div className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
          <ChartSkeleton height={300} />
          <div className="xl:col-span-2">
            <ChartSkeleton height={300} />
          </div>
        </div>
      ) : (
        <>
          <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
            {insufficient ? (
              <section className="flex flex-col gap-4 rounded-xl bg-card p-6">
                <span className="flex size-11 items-center justify-center rounded-full bg-risk-none-soft text-risk-none">
                  <AlertCircle className="size-5" />
                </span>
                <h2 className="text-[1.25rem] font-medium">{t('tender.insufficient')}</h2>
                <p className="text-[0.9375rem] leading-relaxed text-muted-foreground">{t('tender.insufficient_body')}</p>
                <RiskBadge level="insufficient_data" />
              </section>
            ) : (
              <Panel title={t('tender.score_card')} action={<RiskBadge level={d.risk_level} />}>
                <ArcGauge value={d.checks ? (d.risk_score ?? 0) / SCORE_MAX : d.risk_score ?? 0} label={t('tender.score_card')} className="mx-auto max-w-[320px]">
                  <BigNumber value={fmtNum(d.risk_score, d.checks ? 0 : 2, locale)} tail={d.checks ? '/100' : '/1'} className="text-[3rem]" />
                  {rank && <span className="mt-1.5 text-xs text-muted-foreground">{t('tender.score_of', { rank: rank.rank, n: rank.n })}</span>}
                </ArcGauge>
              </Panel>
            )}
            <Panel title={t('tender.facts')} className="xl:col-span-2">
              <dl className="grid grid-cols-1 gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
                <Field label={t('field.customer')} className="sm:col-span-2 lg:col-span-1">
                  {d.customer_name ?? '—'}
                </Field>
                <Field label={t('field.region')}>{tr?.region ?? '—'}</Field>
                <Field label={t('field.category')}>{tr?.category ?? '—'}</Field>
                <Field label={t('field.start_price')}>
                  <span className="tabular">{fmtUzsFull(start, t, locale)}</span>
                </Field>
                <Field label={t('field.winning_bid')}>
                  <span className="tabular">{fmtUzsFull(winBid, t, locale)}</span>
                </Field>
                <Field label={t('field.discount')}>
                  <span className="tabular">{start && winBid ? fmtPct(1 - winBid / start, 1, locale) : '—'}</span>
                </Field>
                <Field label={t('field.winner')}>
                  {tr?.winner_id ? (
                    <Link to={`/companies/${tr.winner_id}`} className="hover:text-primary hover:underline">
                      {d.winner_name ?? tr.winner_id}
                    </Link>
                  ) : (
                    '—'
                  )}
                </Field>
                <Field label={`${t('field.announce_date')} / ${t('field.award_date')}`}>
                  <span className="tabular">
                    {fmtDate(String(tr?.published_date ?? tr?.announce_date ?? ''), locale)} — {fmtDate(String(tr?.award_date ?? ''), locale)}
                  </span>
                </Field>
                <Field label={t('field.lot_number')}>
                  <span className="tabular">{String(tr?.lot_number ?? '—')}</span>
                </Field>
              </dl>
            </Panel>
          </section>

          <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
            <Panel
              title={t('tender.bids')}
              description={d.bids.length ? t('tender.bids_desc') : undefined}
              className={d.group ? 'xl:col-span-2' : 'xl:col-span-3'}
              action={
                d.bids.length > 0 && (
                  <span className="num-display text-[1.75rem] text-muted-foreground">{fmtInt(d.bids.length, locale)}</span>
                )
              }
            >
              {d.bids.length ? <BidRows bids={d.bids} start={start} /> : <p className="text-sm text-muted-foreground">{t('tender.no_bids')}</p>}
            </Panel>
            {d.group && <GroupCard group={d.group} />}
          </section>

          {!insufficient && (
            <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
              <Panel title={t('tender.why')} description={t('tender.why_desc')} className="xl:col-span-2">
                {d.checks ? <Scoreboard d={d} /> : <Formula d={d} weights={weights} />}
              </Panel>
              <Panel title={t('tender.reasons')}>
                <Reasons d={d} />
              </Panel>
            </section>
          )}
        </>
      )}
    </Page>
  )
}

/** Заявки: позиция ставки на шкале «предел скидки — стартовая цена». */
function BidRows({ bids, start }: { bids: Bid[]; start: number | null }) {
  const { t, locale } = useI18n()
  const sorted = [...bids].sort((a, b) => a.bid_amount - b.bid_amount)
  const floor = num(sorted[0]?.floor_price_uzs)
  const values = sorted.map((b) => b.bid_amount)
  if (start) values.push(start)
  if (floor) values.push(floor)
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  const pad = (hi - lo) * 0.08 || hi * 0.02
  const x = (v: number) => ((v - (lo - pad)) / (hi + pad - (lo - pad))) * 100

  return (
    <div className="flex flex-col gap-4">
      <ul className="flex flex-col divide-y">
        {sorted.map((b) => {
          const win = b.is_winner === 1
          const name = b.bidder_name ?? b.company_name ?? b.bidder_id
          return (
            <li key={`${b.bidder_id}-${b.bid_amount}`} className="grid grid-cols-1 gap-3 py-4 first:pt-0 last:pb-0 md:grid-cols-[minmax(0,15rem)_1fr_auto] md:items-center md:gap-5">
              <div className="flex min-w-0 flex-col gap-1.5">
                <Link to={`/companies/${b.bidder_id}`} className={cn('truncate text-[0.9375rem] hover:text-primary hover:underline', win && 'font-semibold')} title={name}>
                  {name}
                </Link>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="tabular text-xs text-muted-foreground">{b.bidder_id}</span>
                  {win && <Tag tone="primary">{t('tender.winner_tag')}</Tag>}
                  {b.is_reserve === 1 && <Tag>{t('field.reserve')}</Tag>}
                  {b.is_disqualified === 1 && <Tag tone="warn">{t('field.disqualified')}</Tag>}
                  {b.is_start_price && <Tag tone="warn">{t('field.at_start')}</Tag>}
                </div>
              </div>
              <div className="relative h-9" aria-hidden>
                <div className="absolute inset-x-0 top-1/2 h-2.5 -translate-y-1/2 rounded-full bg-tile" />
                <div
                  className={cn('absolute top-1/2 left-0 h-2.5 -translate-y-1/2 rounded-full', win ? 'bg-primary' : b.is_start_price ? 'bg-risk-medium/70' : 'bg-bar-strong')}
                  style={{ width: `${x(b.bid_amount)}%` }}
                />
                {start ? <div className="absolute inset-y-0 border-l-2 border-dashed border-foreground/35" style={{ left: `${x(start)}%` }} /> : null}
                {floor ? <div className="absolute inset-y-1 border-l border-dashed border-faint" style={{ left: `${x(floor)}%` }} /> : null}
              </div>
              <div className="flex items-baseline justify-between gap-3 md:flex-col md:items-end md:gap-0.5">
                <span className="tabular text-[0.9375rem] font-medium whitespace-nowrap">{fmtUzs(b.bid_amount, t, locale)}</span>
                <span className="tabular text-xs whitespace-nowrap text-muted-foreground">
                  {b.discount_from_start !== null && b.discount_from_start !== undefined
                    ? b.discount_from_start > 0.0001
                      ? t('tender.discount_tag', { pct: fmtPct(b.discount_from_start, 1, locale) })
                      : t('field.at_start')
                    : ''}
                </span>
              </div>
            </li>
          )
        })}
      </ul>
      <Legend
        items={[
          { label: t('tender.winner_tag'), color: 'var(--primary)' },
          { label: t('field.at_start'), color: 'color-mix(in oklab, var(--risk-medium) 70%, transparent)' },
          ...(start ? [{ label: t('field.start_price'), color: 'var(--muted-foreground)', shape: 'dash' as const }] : []),
          ...(floor ? [{ label: t('tender.floor'), color: 'var(--faint)', shape: 'dash' as const }] : []),
        ]}
      />
    </div>
  )
}

export function Tag({ children, tone = 'neutral' }: { children: React.ReactNode; tone?: 'neutral' | 'primary' | 'warn' }) {
  return (
    <span
      className={cn(
        'inline-flex h-5 items-center rounded-full px-2 text-[0.6875rem] font-medium whitespace-nowrap',
        tone === 'primary' ? 'bg-accent text-accent-foreground' : tone === 'warn' ? 'bg-risk-medium-soft text-risk-medium' : 'bg-tile text-muted-foreground',
      )}
    >
      {children}
    </span>
  )
}

/** Лимиты групп шкалы UzBrias v1.1 (bidrig/rules.py). */
const GROUP_CAPS: Record<string, number> = { A: 35, B: 25, C: 40, D: 25 }

/** Шкала v1.1: баллы по группам A–D (до лимита), сработавшие проверки со статьёй закона, покрытие из 21. */
function Scoreboard({ d }: { d: TenderDetail }) {
  const { t, tx, locale } = useI18n()
  const checks = d.checks!
  const fired = d.explanation.filter((e) => e.check)
  return (
    <div className="flex flex-col gap-5">
      <ul className="flex flex-col gap-3.5">
        {Object.entries(GROUP_CAPS).map(([g, cap]) => {
          const v = num(checks.groups[g]) ?? 0
          return (
            <li key={g} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 sm:grid-cols-[minmax(0,15rem)_1fr_auto]">
              <span className={cn('text-[0.875rem]', v > 0 ? 'font-medium' : 'text-muted-foreground')}>{tx(`scoreboard.group_${g}`, g)}</span>
              <WeightBar value={v} max={cap} scaleMax={40} className="col-span-2 row-start-2 sm:col-span-1 sm:row-start-1 sm:col-start-2" />
              <span className="tabular text-right text-[0.8125rem] whitespace-nowrap">
                <span className={v > 0 ? 'font-semibold' : 'text-faint'}>{v > 0 ? `+${fmtNum(v, 0, locale)}` : '0'}</span>
                <span className="text-faint"> / {cap}</span>
              </span>
            </li>
          )
        })}
      </ul>
      {fired.length > 0 && (
        <ul className="flex flex-col gap-2 text-[0.8125rem]">
          {fired.map((e) => (
            <li key={e.check} className="flex flex-wrap items-baseline gap-x-2">
              <span className={cn('tabular rounded px-1.5 font-semibold', e.critical ? 'bg-risk-urgent text-white' : 'bg-tile')}>{e.check}</span>
              <span className="font-medium">{locale.startsWith('uz') ? e.title_uz ?? e.title : e.title}</span>
              <span className="text-faint">+{e.contribution} · {e.law}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4 border-t pt-4">
        <span className="text-sm text-muted-foreground">
          {t('tender.formula_total')} · {t('scoreboard.computed', { n: checks.computed ?? 0, total: checks.total })}
        </span>
        <BigNumber value={fmtNum(d.risk_score ?? 0, 0, locale)} tail=" /100" className="text-[2rem]" />
      </div>
      <p className="rounded-lg bg-tile p-4 text-[0.8125rem] leading-relaxed text-muted-foreground">{t('scoreboard.disclaimer')}</p>
    </div>
  )
}

/** Прозрачная формула (демо-режим без API): вес сигнала (серый трек) и вклад этого лота (синяя заливка). */
function Formula({ d, weights }: { d: TenderDetail; weights: Record<string, number> }) {
  const { t, tx, locale } = useI18n()
  const tr = d.tender
  const entries = Object.entries(weights).sort((a, b) => b[1] - a[1])
  const scaleMax = Math.max(...entries.map(([, w]) => w))
  const rows = entries.map(([f, w]) => ({
    f,
    w,
    c: num(tr[`contribution_${f}`]) ?? d.explanation.find((e) => e.feature === f)?.contribution ?? 0,
    v: num(tr[f]),
  }))
  const total = rows.reduce((s, r) => s + r.c, 0)
  const ml = num(d.group?.components?.ml) ?? 0
  const mlInLot = ml * (weights.coalition_score ?? 0)
  return (
    <div className="flex flex-col gap-5">
      <ul className="flex flex-col gap-3.5">
        {rows.map((r) => (
          <li key={r.f} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 sm:grid-cols-[minmax(0,15rem)_1fr_auto]">
            <span className={cn('text-[0.875rem]', r.c > 0 ? 'font-medium' : 'text-muted-foreground')}>{tx(`feat.${r.f}`, r.f)}</span>
            <WeightBar value={r.c} max={r.w} scaleMax={scaleMax} className="col-span-2 row-start-2 sm:col-span-1 sm:row-start-1 sm:col-start-2" />
            <span className="tabular text-right text-[0.8125rem] whitespace-nowrap">
              <span className={r.c > 0 ? 'font-semibold' : 'text-faint'}>{r.c > 0 ? `+${fmtNum(r.c, 3, locale)}` : '0'}</span>
              <span className="text-faint"> / {fmtNum(r.w, 2, locale)}</span>
            </span>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-end justify-between gap-4 border-t pt-4">
        <span className="text-sm text-muted-foreground">{t('tender.formula_total')}</span>
        <BigNumber value={fmtNum(total, 3, locale)} tail=" /1" className="text-[2rem]" />
      </div>
      <div className="rounded-lg bg-tile p-4 text-[0.8125rem] leading-relaxed">
        <span className="font-semibold">{t('tender.ml_part')}: </span>
        <span className="text-muted-foreground">{t('tender.ml_part_desc', { value: fmtNum(mlInLot, 3, locale) })}</span>{' '}
        <Link to="/model" className="font-medium text-primary hover:underline">
          {t('nav.model')} ↗
        </Link>
      </div>
    </div>
  )
}

function Reasons({ d }: { d: TenderDetail }) {
  const { t } = useI18n()
  const items = d.reasons?.length ? d.reasons : d.top_reasons.map((text) => ({ text, url: d.protocol_url }))
  if (!items.length) return <p className="text-sm text-muted-foreground">{t('tender.no_reasons')}</p>
  return (
    <ol className="flex flex-col gap-4">
      {items.map((r, i) => (
        <li key={i} className="flex gap-3">
          <span
            className={cn(
              'tabular flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold',
              i === 0 ? 'bg-primary text-primary-foreground' : 'bg-tile text-muted-foreground',
            )}
          >
            {i + 1}
          </span>
          <div className="flex min-w-0 flex-col items-start gap-2">
            <p className="text-[0.875rem] leading-relaxed">{r.text}</p>
            <ProtocolLink url={r.url ?? d.protocol_url} label={t('common.protocol')} />
          </div>
        </li>
      ))}
    </ol>
  )
}

function GroupCard({ group }: { group: GroupSummary }) {
  const { t, tx, locale } = useI18n()
  return (
    <section className="flex flex-col gap-5 rounded-xl bg-card p-5 md:p-6">
      <div className="flex items-start gap-3">
        <div className="flex flex-1 flex-col gap-1">
          <h2 className="text-[1.0625rem] font-medium">{t('tender.group')}</h2>
          <p className="text-[0.8125rem] text-muted-foreground">{t('tender.group_desc')}</p>
        </div>
        <ArrowLink to={`/groups?g=${group.group_id}`} label={group.group_id} />
      </div>
      <div className="flex items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <span className="text-sm font-semibold">
            {group.group_id} <span className="font-normal text-muted-foreground">· {group.type === 'triple' ? t('groups.triple') : t('groups.pair')}</span>
          </span>
          <span className="text-xs text-muted-foreground">
            {t('groups.shared')}: {fmtInt(group.n_shared_tenders, locale)}
          </span>
        </div>
        <BigNumber value={fmtNum(group.score, 2, locale)} tail="/1" className="text-[2.25rem]" />
      </div>
      <ul className="flex flex-col gap-2">
        {group.members.map((m, i) => (
          <li key={m}>
            <Link to={`/companies/${m}`} className="flex items-center justify-between gap-3 rounded-lg bg-tile px-3.5 py-2.5 text-sm hover:bg-bar">
              <span className="truncate font-medium">{shortName(group.member_names?.[i] ?? m)}</span>
              <span className="tabular shrink-0 text-xs text-muted-foreground">{m}</span>
            </Link>
          </li>
        ))}
      </ul>
      {group.components && (
        <div className="flex flex-col gap-2.5">
          <span className="text-xs text-muted-foreground">{t('tender.group_components')}</span>
          {Object.entries(GROUP_WEIGHTS).map(([k, w]) => {
            const v = num(group.components?.[k]) ?? 0
            return (
              <div key={k} className="grid grid-cols-[minmax(0,1fr)_5rem_auto] items-center gap-3 text-[0.8125rem]">
                <span className={v > 0 ? '' : 'text-muted-foreground'}>{tx(`comp.${k}`, k)}</span>
                <WeightBar value={v} max={w} scaleMax={0.5} />
                <span className="tabular w-10 text-right">{fmtNum(v, 2, locale)}</span>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}
