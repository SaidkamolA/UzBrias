import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useAllTenders } from '@/api/hooks'
import type { RiskLevel, TenderShort } from '@/api/types'
import { axisProps, categoryTick, gridProps, Legend, TipCard } from '@/components/app/chart'
import { DataTable } from '@/components/app/data-table'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { RiskGlyph } from '@/components/app/risk'
import { ChartSkeleton, ErrorState, TableSkeleton } from '@/components/app/states'
import { tenderColumns } from '@/components/app/tender-columns'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtMonth, fmtPct, fmtUzs, monthKey } from '@/lib/format'
import { useGroupIndex } from '@/lib/groups'
import { riskKey, riskVar, RISK_LEVELS, thresholdsFrom } from '@/lib/risk'
import { cn } from '@/lib/utils'

const BINS = 20

interface Breakdown {
  name: string
  total: number
  high: number
  share: number
}

function breakdown(items: TenderShort[], key: 'region' | 'category'): Breakdown[] {
  const m = new Map<string, Breakdown>()
  for (const x of items) {
    const name = x[key] ?? '—'
    const b = m.get(name) ?? { name, total: 0, high: 0, share: 0 }
    b.total++
    if (x.risk_level === 'high') b.high++
    m.set(name, b)
  }
  return [...m.values()]
    .map((b) => ({ ...b, share: b.total ? b.high / b.total : 0 }))
    .sort((a, b) => b.high - a.high || b.share - a.share)
}

function useOverview(items: TenderShort[] | undefined) {
  return useMemo(() => {
    if (!items) return null
    const n = items.length
    const counts: Record<RiskLevel, number> = { high: 0, medium: 0, low: 0 }
    let atRisk = 0
    let from = ''
    let to = ''
    const hist = Array.from({ length: BINS }, (_, i) => ({
      x0: i / BINS,
      x1: (i + 1) / BINS,
      high: 0,
      medium: 0,
      low: 0,
    }))
    const months = new Map<string, { month: string; high: number; medium: number }>()
    for (const x of items) {
      counts[x.risk_level] = (counts[x.risk_level] ?? 0) + 1
      if (x.risk_level === 'high') atRisk += x.estimated_price ?? x.winning_bid ?? 0
      hist[Math.min(BINS - 1, Math.floor(x.risk_score * BINS))][x.risk_level]++
      const d = x.announce_date ?? ''
      if (d && (!from || d < from)) from = d
      if (d && (!to || d > to)) to = d
      const mk = monthKey(d)
      if (mk) {
        const row = months.get(mk) ?? { month: mk, high: 0, medium: 0 }
        if (x.risk_level === 'high') row.high++
        if (x.risk_level === 'medium') row.medium++
        months.set(mk, row)
      }
    }
    return {
      n,
      thresholds: thresholdsFrom(items),
      counts,
      atRisk,
      from,
      to,
      hist,
      timeline: [...months.values()].sort((a, b) => a.month.localeCompare(b.month)),
      regions: breakdown(items, 'region'),
      categories: breakdown(items, 'category'),
      top: items.slice().sort((a, b) => b.risk_score - a.risk_score).slice(0, 10),
    }
  }, [items])
}

function Kpi({ label, value, sub, className }: { label: string; value: string; sub?: string; className?: string }) {
  return (
    <div className={cn('flex min-w-0 flex-col gap-1 px-5 py-4', className)}>
      <span className="text-[0.8125rem] text-muted-foreground">{label}</span>
      <span className="tabular truncate text-[1.75rem] leading-tight font-semibold tracking-[-0.015em]">{value}</span>
      {sub && <span className="text-xs text-muted-foreground">{sub}</span>}
    </div>
  )
}

/** Пропорция уровней риска — одна полоса на всю ширину под KPI. */
function LevelBar({ counts, n }: { counts: Record<RiskLevel, number>; n: number }) {
  const { t, locale } = useI18n()
  return (
    <div className="flex flex-col gap-2 border-t px-5 py-4">
      <div className="flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full" role="img" aria-label={t('risk.level')}>
        {RISK_LEVELS.map((l) =>
          counts[l] ? (
            <div key={l} style={{ width: `${(counts[l] / n) * 100}%`, background: riskVar[l] }} title={t(riskKey[l])} />
          ) : null,
        )}
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs">
        {RISK_LEVELS.map((l) => (
          <span key={l} className="inline-flex items-center gap-1.5" style={{ color: riskVar[l] }}>
            <RiskGlyph level={l} />
            <span className="text-foreground">{t(riskKey[l])}</span>
            <span className="tabular text-muted-foreground">
              {fmtInt(counts[l], locale)} ({fmtPct(counts[l] / n, 1, locale)})
            </span>
          </span>
        ))}
      </div>
    </div>
  )
}

function BreakdownChart({ data }: { data: Breakdown[] }) {
  const { t, locale } = useI18n()
  const height = Math.max(160, data.length * 34 + 8)
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 64, bottom: 0, left: 0 }} barCategoryGap={8}>
          <XAxis type="number" hide />
          <YAxis
            type="category"
            dataKey="name"
            {...axisProps}
            width={170}
            tick={categoryTick(24)}
          />
          <Tooltip
            cursor={{ fill: 'var(--muted)', opacity: 0.6 }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <TipCard
                  title={(payload[0].payload as Breakdown).name}
                  rows={[
                    { label: t('overview.high_count'), value: fmtInt((payload[0].payload as Breakdown).high, locale), color: 'var(--risk-high)', shape: 'square' },
                    { label: t('overview.count'), value: fmtInt((payload[0].payload as Breakdown).total, locale) },
                    { label: t('overview.share'), value: fmtPct((payload[0].payload as Breakdown).share, 1, locale) },
                  ]}
                />
              ) : null
            }
          />
          <Bar isAnimationActive={false}
            dataKey="high"
            fill="var(--risk-high)"
            radius={[0, 4, 4, 0]}
            label={(props: { x?: number | string; y?: number | string; width?: number | string; height?: number | string; index?: number }) => {
              const d = data[props.index ?? 0]
              const x = Number(props.x ?? 0) + Number(props.width ?? 0) + 6
              const y = Number(props.y ?? 0) + Number(props.height ?? 0) / 2
              return (
                <text x={x} y={y} dy="0.35em" fontSize={11} fill="var(--muted-foreground)" className="tabular">
                  <tspan fill="var(--foreground)" fontWeight={500}>{fmtInt(d?.high, locale)}</tspan>
                  <tspan dx={6}>{fmtPct(d?.share, 0, locale)}</tspan>
                </text>
              )
            }}
            maxBarSize={18}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export default function Overview() {
  const i18n = useI18n()
  const { t, locale } = i18n
  const navigate = useNavigate()
  const q = useAllTenders()
  const groups = useGroupIndex()
  const o = useOverview(q.data?.items)
  const columns = useMemo(() => tenderColumns(i18n, { compact: true }), [i18n])
  const nCompanies = groups.indexOf.size

  return (
    <Page>
      <PageHeader
        title={t('overview.title')}
        description={
          o && o.from
            ? t('overview.subtitle', { n: fmtInt(o.n, locale), from: fmtDate(o.from, locale), to: fmtDate(o.to, locale) })
            : t('app.title')
        }
        actions={
          <Button asChild variant="outline" size="sm">
            <Link to="/tenders">{t('overview.all_tenders')}</Link>
          </Button>
        }
      />

      {q.isError ? (
        <Panel>
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        </Panel>
      ) : (
        <>
          <section className="overflow-hidden rounded-[calc(var(--radius)*1.4)] bg-card ring-1 ring-border">
            <div className="grid grid-cols-1 divide-y sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4 lg:divide-x [&>*]:border-border sm:[&>*:nth-child(-n+2)]:border-b lg:[&>*:nth-child(-n+2)]:border-b-0">
              {o ? (
                <>
                  <Kpi label={t('overview.kpi_tenders')} value={fmtInt(o.n, locale)} sub={`${fmtDate(o.from, locale)} — ${fmtDate(o.to, locale)}`} />
                  <Kpi
                    label={t('overview.kpi_high')}
                    value={fmtPct(o.counts.high / Math.max(1, o.n), 1, locale)}
                    sub={t('overview.kpi_high_sub', { n: fmtInt(o.counts.high, locale) })}
                    className="sm:border-l lg:border-l-0"
                  />
                  <Kpi label={t('overview.kpi_sum')} value={fmtUzs(o.atRisk, t, locale)} sub={t('overview.kpi_sum_sub')} />
                  <Kpi
                    label={t('overview.kpi_groups')}
                    value={groups.isPending ? '…' : fmtInt(groups.groups.length, locale)}
                    sub={t('overview.kpi_groups_sub', { n: fmtInt(nCompanies, locale) })}
                    className="sm:border-l lg:border-l-0"
                  />
                </>
              ) : (
                Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="flex flex-col gap-2 px-5 py-4">
                    <Skeleton className="h-4 w-32" />
                    <Skeleton className="h-8 w-24" />
                    <Skeleton className="h-3 w-40" />
                  </div>
                ))
              )}
            </div>
            {o && <LevelBar counts={o.counts} n={o.n} />}
          </section>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
            <Panel
              className="xl:col-span-3"
              title={t('overview.dist_title')}
              description={t('overview.dist_desc', {
                medium: o ? o.thresholds.medium.toFixed(2) : '…',
                high: o ? o.thresholds.high.toFixed(2) : '…',
              })}
            >
              {o ? (
                <>
                  <div className="h-60">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={o.hist} margin={{ top: 8, right: 8, bottom: 0, left: -12 }} barCategoryGap={2}>
                        <CartesianGrid {...gridProps} />
                        <XAxis
                          dataKey="x0"
                          {...axisProps}
                          tickFormatter={(v: number) => v.toFixed(1)}
                          interval={1}
                        />
                        <YAxis {...axisProps} allowDecimals={false} width={48} />
                        <Tooltip
                          cursor={{ fill: 'var(--muted)', opacity: 0.6 }}
                          content={({ active, payload }) => {
                            if (!active || !payload?.length) return null
                            const d = payload[0].payload as (typeof o.hist)[number]
                            return (
                              <TipCard
                                title={`${t('risk.score')} ${d.x0.toFixed(2)}–${d.x1.toFixed(2)}`}
                                rows={RISK_LEVELS.filter((l) => d[l] > 0).map((l) => ({
                                  label: t(riskKey[l]),
                                  value: fmtInt(d[l], locale),
                                  color: riskVar[l],
                                  shape: 'square' as const,
                                }))}
                              />
                            )
                          }}
                        />
                        <Bar isAnimationActive={false} dataKey="low" stackId="r" fill="var(--risk-low)" />
                        <Bar isAnimationActive={false} dataKey="medium" stackId="r" fill="var(--risk-medium)" />
                        <Bar isAnimationActive={false} dataKey="high" stackId="r" fill="var(--risk-high)" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <Legend
                    items={RISK_LEVELS.slice()
                      .reverse()
                      .map((l) => ({ label: t(riskKey[l]), color: riskVar[l] }))}
                  />
                </>
              ) : (
                <ChartSkeleton height={260} />
              )}
            </Panel>

            <Panel className="xl:col-span-2" title={t('overview.timeline')} description={t('overview.timeline_desc')}>
              {o ? (
                <>
                  <div className="h-60">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={o.timeline} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
                        <CartesianGrid {...gridProps} />
                        <XAxis dataKey="month" {...axisProps} tickFormatter={(v: string) => fmtMonth(v, locale)} minTickGap={24} />
                        <YAxis {...axisProps} allowDecimals={false} width={48} />
                        <Tooltip
                          cursor={{ stroke: 'var(--border)' }}
                          content={({ active, payload, label }) =>
                            active && payload?.length ? (
                              <TipCard
                                title={fmtMonth(String(label), locale)}
                                rows={[
                                  { label: t('risk.high'), value: fmtInt(Number(payload.find((p) => p.dataKey === 'high')?.value), locale), color: 'var(--risk-high)', shape: 'line' },
                                  { label: t('risk.medium'), value: fmtInt(Number(payload.find((p) => p.dataKey === 'medium')?.value), locale), color: 'var(--risk-medium)', shape: 'line' },
                                ]}
                              />
                            ) : null
                          }
                        />
                        <Line isAnimationActive={false} type="monotone" dataKey="medium" stroke="var(--risk-medium)" strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--card)' }} />
                        <Line isAnimationActive={false} type="monotone" dataKey="high" stroke="var(--risk-high)" strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--card)' }} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <Legend
                    items={[
                      { label: t('risk.high'), color: 'var(--risk-high)', shape: 'line' },
                      { label: t('risk.medium'), color: 'var(--risk-medium)', shape: 'line' },
                    ]}
                  />
                </>
              ) : (
                <ChartSkeleton height={260} />
              )}
            </Panel>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Panel title={t('overview.by_region')} description={t('overview.breakdown_desc')}>
              {o ? <BreakdownChart data={o.regions} /> : <ChartSkeleton height={200} />}
            </Panel>
            <Panel title={t('overview.by_category')} description={t('overview.breakdown_desc')}>
              {o ? <BreakdownChart data={o.categories} /> : <ChartSkeleton height={200} />}
            </Panel>
          </div>

          <Panel title={t('overview.top10')} description={t('overview.top10_desc')}>
            {o ? (
              <DataTable
                data={o.top}
                columns={columns}
                pageSize={null}
                onRowClick={(r) => navigate(`/tenders/${r.tender_id}`)}
              />
            ) : (
              <TableSkeleton rows={10} cols={7} />
            )}
          </Panel>
        </>
      )}
    </Page>
  )
}
