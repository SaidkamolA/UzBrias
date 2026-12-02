import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ChevronDown, ClipboardList, Database, FileStack, Network, Scale } from 'lucide-react'
import { useAllTenders, useCoverage, useGroups, useMetrics } from '@/api/hooks'
import type { TenderShort } from '@/api/types'
import { DataTable } from '@/components/app/data-table'
import { BigNumber, KpiCard } from '@/components/app/kpi'
import { Page, PageHeader, Panel, Tile } from '@/components/app/page'
import { RiskGlyph } from '@/components/app/risk'
import { ChartSkeleton, ErrorState, TableSkeleton } from '@/components/app/states'
import { tenderColumns } from '@/components/app/tender-columns'
import { ArcGauge, ColumnChart, Legend, SegmentGauge } from '@/components/app/viz'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtNum, fmtPct, shortRegion } from '@/lib/format'
import { DEFAULT_THRESHOLDS, inQueue, SCORE_MAX } from '@/lib/risk'
import { cn } from '@/lib/utils'

const BINS = 10

function useStats(items: TenderShort[] | undefined) {
  return useMemo(() => {
    if (!items) return null
    const scored = items.filter((x) => x.risk_score !== null && x.risk_level !== 'insufficient_data')
    const hist = Array.from({ length: BINS }, (_, i) => ({ i, n: 0, high: 0, medium: 0 }))
    const regions = new Map<string, { name: string; queue: number; total: number }>()
    for (const x of scored) {
      const b = hist[Math.min(BINS - 1, Math.floor(((x.risk_score ?? 0) / SCORE_MAX) * BINS))]
      b.n++
      if (x.risk_level === 'high' || x.risk_level === 'urgent') b.high++
      if (x.risk_level === 'medium') b.medium++
      const r = regions.get(x.region ?? '—') ?? { name: x.region ?? '—', queue: 0, total: 0 }
      r.total++
      if (inQueue(x.risk_level)) r.queue++
      regions.set(r.name, r)
    }
    const queue = scored.filter((x) => inQueue(x.risk_level))
    return {
      scored,
      queue,
      high: queue.filter((x) => x.risk_level === 'high' || x.risk_level === 'urgent').length,
      medium: queue.filter((x) => x.risk_level === 'medium').length,
      hist,
      regions: [...regions.values()].sort((a, b) => b.queue - a.queue || b.total - a.total),
    }
  }, [items])
}

export default function Overview() {
  const i18n = useI18n()
  const { t, locale } = i18n
  const navigate = useNavigate()
  const tenders = useAllTenders()
  const cov = useCoverage()
  const groups = useGroups()
  const metrics = useMetrics()
  const s = useStats(tenders.data?.items)
  const c = cov.data
  const th = metrics.data?.uzbekistan?.thresholds ?? DEFAULT_THRESHOLDS
  const columns = useMemo(() => tenderColumns(i18n, { compact: true }), [i18n])
  const [showTable, setShowTable] = useState(false)

  const range = c?.published_range_catalog
  const rangeComplete = c?.published_range_complete
  const nScored = c?.n_scored ?? s?.scored.length ?? 0
  const topBin = s ? [...s.hist].reverse().find((b) => b.n > 0) : undefined

  if (tenders.isError && cov.isError) {
    return (
      <Page>
        <PageHeader title={t('overview.title')} tail={t('overview.tail')} />
        <Panel>
          <ErrorState error={tenders.error} onRetry={() => tenders.refetch()} />
        </Panel>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader
        title={t('overview.title')}
        tail={t('overview.tail')}
        description={t('overview.subtitle', {
          from: fmtDate(rangeComplete?.[0], locale),
          to: fmtDate(rangeComplete?.[1], locale),
        })}
        actions={
          <Button asChild variant="secondary" className="h-10 bg-card px-4">
            <Link to="/tenders">{t('overview.all_tenders')}</Link>
          </Button>
        }
      />

      <section className="grid grid-cols-2 gap-3 md:gap-5 xl:grid-cols-4">
        <KpiCard
          accent
          icon={ClipboardList}
          label={t('overview.kpi_queue')}
          value={s ? fmtInt(s.queue.length, locale) : '—'}
          badge={s && t('overview.kpi_queue_badge', { high: s.high, medium: s.medium })}
          foot={t('overview.kpi_queue_foot', { n: fmtInt(nScored, locale) })}
          to="/tenders"
          loading={!s}
        />
        <KpiCard
          icon={Database}
          label={t('overview.kpi_catalog')}
          value={c ? fmtInt(c.n_catalog, locale) : '—'}
          foot={range && t('overview.kpi_catalog_foot', { from: fmtDate(range[0], locale), to: fmtDate(range[1], locale) })}
          loading={!c}
        />
        <KpiCard
          icon={FileStack}
          label={t('overview.kpi_complete')}
          value={c ? fmtInt(c.n_complete_bids, locale) : '—'}
          tail={c && `/${fmtInt(c.n_catalog, locale)}`}
          badge={c && fmtPct(c.complete_share, 1, locale)}
          foot={c && t('overview.kpi_complete_foot', { n: fmtInt(c.n_bids_complete_2026 ?? c.n_bids, locale) })}
          loading={!c}
        />
        <KpiCard
          icon={Network}
          label={t('overview.kpi_groups')}
          value={groups.data ? fmtInt(groups.data.length, locale) : c?.n_groups_positive ?? '—'}
          tail={c?.n_groups ? `/${fmtInt(c.n_groups, locale)}` : undefined}
          foot={c?.n_groups ? t('overview.kpi_groups_foot', { n: fmtInt(c.n_groups, locale) }) : undefined}
          to="/groups"
          loading={groups.isPending && !c}
        />
      </section>

      <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title={t('overview.dist_title')}
          description={t('overview.dist_desc', { medium: fmtNum(th.medium, 2, locale), high: fmtNum(th.high, 2, locale) })}
          to="/tenders"
          toLabel={t('overview.all_tenders')}
        >
          {s ? (
            <>
              <div className="mb-4 flex flex-wrap items-end gap-x-6 gap-y-2">
                <BigNumber value={fmtInt(s.scored.length, locale)} tail={` ${t('unit.lots')}`} className="text-[2.25rem]" />
                <Legend
                  className="mb-1"
                  items={[
                    { label: t('overview.lots'), color: 'var(--bar-strong)' },
                    { label: `${t('risk.high')} / ${t('risk.medium')}`, color: 'var(--primary)' },
                  ]}
                />
              </div>
              <ColumnChart
                ariaLabel={t('overview.dist_title')}
                height={270}
                highlight={topBin ? String(topBin.i) : undefined}
                format={(v) => fmtInt(v, locale)}
                data={s.hist.map((b) => ({
                  key: String(b.i),
                  label: fmtNum((b.i * SCORE_MAX) / BINS, 0, locale),
                  value: b.n,
                  title: t('overview.dist_bin', { from: fmtNum((b.i * SCORE_MAX) / BINS, 0, locale), to: fmtNum(((b.i + 1) * SCORE_MAX) / BINS, 0, locale) }),
                  rows: [
                    { label: t('overview.lots'), value: fmtInt(b.n, locale) },
                    ...(b.high ? [{ label: t('risk.high'), value: fmtInt(b.high, locale), color: 'var(--risk-high)' }] : []),
                    ...(b.medium ? [{ label: t('risk.medium'), value: fmtInt(b.medium, locale), color: 'var(--risk-medium)' }] : []),
                  ],
                }))}
              />
            </>
          ) : (
            <ChartSkeleton height={330} />
          )}
        </Panel>

        <Panel title={t('overview.queue_gauge')} description={t('overview.queue_gauge_desc')} to="/tenders" toLabel={t('overview.queue_table')}>
          {s ? (
            <div className="flex flex-1 flex-col justify-between gap-5">
              <SegmentGauge value={s.queue.length / Math.max(1, s.scored.length)} label={t('overview.queue_gauge')} className="mx-auto max-w-[340px]">
                <BigNumber value={fmtNum((s.queue.length / Math.max(1, s.scored.length)) * 100, 1, locale)} tail="%" className="text-[2.5rem]" />
                <span className="mt-1 text-xs text-muted-foreground">
                  {fmtInt(s.queue.length, locale)} {t('overview.queue_of', { n: fmtInt(s.scored.length, locale) })}
                </span>
              </SegmentGauge>
              <div className="grid grid-cols-2 gap-3">
                <Tile label={<span className="inline-flex items-center gap-1.5 text-risk-high"><RiskGlyph level="high" /><span className="text-muted-foreground">{t('risk.high')}</span></span>}>
                  <span className="num-display text-[1.75rem]">{fmtInt(s.high, locale)}</span>
                </Tile>
                <Tile label={<span className="inline-flex items-center gap-1.5 text-risk-medium"><RiskGlyph level="medium" /><span className="text-muted-foreground">{t('risk.medium')}</span></span>}>
                  <span className="num-display text-[1.75rem]">{fmtInt(s.medium, locale)}</span>
                </Tile>
              </div>
            </div>
          ) : (
            <ChartSkeleton height={300} />
          )}
        </Panel>
      </section>

      <section className="grid grid-cols-1 gap-4 md:gap-5 lg:grid-cols-2 xl:grid-cols-3">
        <Panel title={t('overview.coverage')} description={c?.note ?? t('overview.coverage_desc')}>
          {c ? (
            <div className="flex flex-col gap-5">
              <ArcGauge value={c.complete_share} label={t('overview.coverage')} className="mx-auto max-w-[320px]">
                <BigNumber value={fmtNum(c.complete_share * 100, 1, locale)} tail="%" className="text-[2.5rem]" />
                <span className="mt-1 text-xs text-muted-foreground">
                  {t('overview.coverage_gauge', { n: fmtInt(c.n_complete_bids, locale), total: fmtInt(c.n_catalog, locale) })}
                </span>
              </ArcGauge>
              <div className="grid grid-cols-3 gap-2.5">
                <Tile label={t('overview.coverage_no_result')} className="p-3">
                  <span className="num-display text-[1.375rem]">{fmtInt(c.n_no_result_snapshot ?? c.n_insufficient_data, locale)}</span>
                </Tile>
                <Tile label={t('overview.coverage_bids')} className="p-3">
                  <span className="num-display text-[1.375rem]">{fmtInt(c.n_bids, locale)}</span>
                </Tile>
                <Tile label={t('overview.coverage_companies')} className="p-3">
                  <span className="num-display text-[1.375rem]">{fmtInt(c.n_companies, locale)}</span>
                </Tile>
              </div>
              {c.n_companies_registry_verified === 0 && (
                <p className="text-xs text-muted-foreground">
                  {fmtInt(c.n_companies, locale)} — {t('overview.coverage_registry')}
                </p>
              )}
              {c.coverage_table && c.coverage_table.length > 0 && (
                <div>
                  <button
                    type="button"
                    onClick={() => setShowTable((v) => !v)}
                    aria-expanded={showTable}
                    className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
                  >
                    {t('overview.coverage_more')}
                    <ChevronDown className={cn('size-4 transition-transform', showTable && 'rotate-180')} />
                  </button>
                  {showTable && (
                    <dl className="mt-3 flex flex-col divide-y text-[0.8125rem]">
                      {c.coverage_table.map((r) => (
                        <div key={r.metric} className="flex items-baseline justify-between gap-4 py-2">
                          <dt className="text-muted-foreground">{r.metric}</dt>
                          <dd className="tabular shrink-0 text-right font-medium">{r.value}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                </div>
              )}
            </div>
          ) : cov.isError ? (
            <ErrorState error={cov.error} onRetry={() => cov.refetch()} />
          ) : (
            <ChartSkeleton height={300} />
          )}
        </Panel>

        <Panel
          title={t('overview.legal')}
          action={
            <span className="flex size-10 items-center justify-center rounded-full bg-tile" aria-hidden>
              <Scale className="size-4.5" strokeWidth={1.75} />
            </span>
          }
        >
          {c ? (
            <div className="flex flex-col gap-5">
              <div className="flex flex-col gap-2">
                <BigNumber
                  value={fmtInt(c.discount_5pct, locale)}
                  tail={`/${fmtInt(c.discount_lots ?? c.n_complete_bids, locale)}`}
                  className="text-[3.25rem]"
                />
                <span className="text-sm text-muted-foreground">{t('overview.legal_value')}</span>
              </div>
              <LimitStrip at={c.discount_at_legal_limit ?? 0} total={c.discount_lots ?? c.n_complete_bids} />
              <p className="text-xs text-muted-foreground">
                {t('overview.legal_at_limit', {
                  n: fmtInt(c.discount_at_legal_limit, locale),
                  total: fmtInt(c.discount_lots ?? c.n_complete_bids, locale),
                })}
              </p>
              <p className="text-[0.875rem] leading-relaxed">{t('overview.legal_body')}</p>
              <div className="rounded-lg bg-accent p-4 text-[0.8125rem] leading-relaxed text-accent-foreground">
                <span className="font-semibold">{t('overview.signals')}. </span>
                {t('overview.signals_body')}
              </div>
              {c.legal_discount_url && (
                <a href={c.legal_discount_url} target="_blank" rel="noreferrer" className="text-sm font-medium text-primary hover:underline">
                  {t('overview.legal_link')} ↗
                </a>
              )}
            </div>
          ) : (
            <ChartSkeleton height={300} />
          )}
        </Panel>

        <Panel title={t('overview.regions')} description={t('overview.regions_desc')} className="lg:col-span-2 xl:col-span-1">
          {s ? (
            <ColumnChart
              ariaLabel={t('overview.regions')}
              height={300}
              hatch
              format={(v) => fmtInt(v, locale)}
              data={s.regions.map((r) => ({
                key: r.name,
                label: shortRegion(r.name),
                value: r.queue,
                title: r.name,
                rows: [
                  { label: t('overview.in_queue'), value: fmtInt(r.queue, locale), color: 'var(--primary)' },
                  { label: t('overview.lots'), value: fmtInt(r.total, locale) },
                ],
              }))}
            />
          ) : (
            <ChartSkeleton height={300} />
          )}
        </Panel>
      </section>

      <Panel title={t('overview.queue_table')} description={t('overview.queue_table_desc')} to="/tenders" toLabel={t('overview.all_tenders')}>
        {s ? (
          <DataTable data={s.queue} columns={columns} pageSize={null} onRowClick={(r) => navigate(`/tenders/${r.tender_id}`)} />
        ) : tenders.isError ? (
          <ErrorState error={tenders.error} onRetry={() => tenders.refetch()} />
        ) : (
          <TableSkeleton rows={8} cols={7} />
        )}
      </Panel>
    </Page>
  )
}

/** Полоса из N клеток: синие — цена победителя на законном пределе скидки. */
function LimitStrip({ at, total }: { at: number; total: number }) {
  const cells = Math.min(total, 120)
  const on = Math.round((at / Math.max(1, total)) * cells)
  return (
    <div className="grid grid-cols-[repeat(30,minmax(0,1fr))] gap-[3px]" aria-hidden>
      {Array.from({ length: cells }, (_, i) => (
        <span key={i} className={cn('h-2.5 rounded-[3px]', i < on ? 'bg-primary/80' : 'bg-bar')} />
      ))}
    </div>
  )
}
