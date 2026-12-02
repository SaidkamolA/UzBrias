import { useMemo } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import type { ColumnDef } from '@tanstack/react-table'
import { ArrowLeft } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useCompanies, useCompany } from '@/api/hooks'
import { ApiError, type Company, type HistoryRow, type RiskLevel } from '@/api/types'
import { axisProps, gridProps, Legend, TipCard } from '@/components/app/chart'
import { DataTable } from '@/components/app/data-table'
import { Field, Page, PageHeader, Panel } from '@/components/app/page'
import { RiskGlyph, ScoreMeter } from '@/components/app/risk'
import { ChartSkeleton, EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useI18n, type DictKey } from '@/i18n'
import { coBidding } from '@/lib/cobid'
import { fmtDate, fmtInt, fmtMonth, fmtPct, fmtScore, fmtUzs, monthKey } from '@/lib/format'
import { groupColor, useGroupIndex } from '@/lib/groups'
import { normLevel, riskKey, riskVar, RISK_LEVELS } from '@/lib/risk'

const ATTRS: { key: 'director' | 'address' | 'phone'; label: DictKey }[] = [
  { key: 'director', label: 'field.director' },
  { key: 'address', label: 'field.address' },
  { key: 'phone', label: 'field.phone' },
]

interface LinkRow {
  id: string
  name: string
  shared: number
  attrs: string[]
  risk: number | null
}

export default function CompanyPage() {
  const { id } = useParams()
  const { t, locale } = useI18n()
  const navigate = useNavigate()
  const q = useCompany(id, 5000)
  const gi = useGroupIndex()
  const d = q.data
  const c = d?.company
  const group = d?.group ?? null
  const peers = useCompanies(group?.members ?? [])

  const history = useMemo(() => d?.history ?? [], [d])

  const mix = useMemo(() => {
    const m: Record<RiskLevel, number> = { high: 0, medium: 0, low: 0 }
    for (const h of history) if (h.risk_level || h.risk_score != null) m[normLevel(h.risk_level, h.risk_score)]++
    return m
  }, [history])
  const mixTotal = mix.high + mix.medium + mix.low

  const activity = useMemo(() => {
    const m = new Map<string, { month: string; bids: number; wins: number }>()
    for (const h of history) {
      const k = monthKey(h.announce_date)
      if (!k) continue
      const r = m.get(k) ?? { month: k, bids: 0, wins: 0 }
      r.bids++
      if (h.is_winner === 1) r.wins++
      m.set(k, r)
    }
    return [...m.values()].sort((a, b) => a.month.localeCompare(b.month))
  }, [history])

  const links = useMemo<LinkRow[]>(() => {
    if (!c || !group || peers.isPending) return []
    const edges = coBidding(peers.data.length ? peers.data : [], 1)
    const others = peers.data.filter((p) => p.company.company_id !== c.company_id)
    return others.map((p) => {
      const o: Company = p.company
      const e = edges.find(
        (x) => (x.a === c.company_id && x.b === o.company_id) || (x.b === c.company_id && x.a === o.company_id),
      )
      return {
        id: o.company_id,
        name: o.name ?? o.company_id,
        shared: e?.n ?? 0,
        attrs: ATTRS.filter((a) => c[a.key] && o[a.key] && c[a.key] === o[a.key]).map((a) => t(a.label)),
        risk: o.risk_score ?? null,
      }
    })
  }, [c, group, peers.data, peers.isPending, t])

  const historyCols = useMemo<ColumnDef<HistoryRow>[]>(
    () => [
      {
        accessorKey: 'tender_id',
        header: t('field.tender_id'),
        cell: ({ row }) => (
          <Link to={`/tenders/${row.original.tender_id}`} className="font-medium text-primary underline-offset-2 hover:underline">
            {row.original.tender_id}
          </Link>
        ),
      },
      { accessorKey: 'announce_date', header: t('field.announce_date'), cell: ({ getValue }) => fmtDate(getValue<string>(), locale) },
      { accessorKey: 'procuring_entity', header: t('field.procuring_entity') },
      { accessorKey: 'category', header: t('field.category') },
      {
        accessorKey: 'bid_amount',
        header: t('field.bid'),
        meta: { align: 'right' },
        cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtUzs(getValue<number>(), t, locale)}</span>,
      },
      {
        accessorKey: 'is_winner',
        header: t('field.result'),
        cell: ({ getValue }) =>
          getValue<number>() === 1 ? (
            <span className="font-medium text-primary">{t('field.won')}</span>
          ) : (
            <span className="text-muted-foreground">{t('field.lost')}</span>
          ),
      },
      {
        accessorKey: 'risk_score',
        header: t('risk.score'),
        meta: { align: 'right' },
        cell: ({ row }) => <ScoreMeter score={row.original.risk_score} level={row.original.risk_level} className="justify-end" />,
      },
    ],
    [t, locale],
  )

  const linkCols = useMemo<ColumnDef<LinkRow>[]>(
    () => [
      {
        accessorKey: 'name',
        header: t('field.company'),
        cell: ({ row }) => (
          <Link to={`/companies/${row.original.id}`} className="flex flex-col underline-offset-2 hover:underline">
            <span className="font-medium text-primary">{row.original.name}</span>
            <span className="text-xs text-muted-foreground">{row.original.id}</span>
          </Link>
        ),
      },
      { accessorKey: 'shared', header: t('company.shared_with'), meta: { align: 'right' } },
      {
        id: 'attrs',
        header: t('company.shared_attr'),
        accessorFn: (r) => r.attrs.length,
        cell: ({ row }) =>
          row.original.attrs.length ? (
            <span className="font-medium text-risk-high">{row.original.attrs.join(', ')}</span>
          ) : (
            <span className="text-muted-foreground">—</span>
          ),
      },
      {
        accessorKey: 'risk',
        header: t('risk.score'),
        meta: { align: 'right' },
        cell: ({ getValue }) => <ScoreMeter score={getValue<number>()} neutral className="justify-end" />,
      },
    ],
    [t],
  )

  if (q.isError) {
    const notFound = q.error instanceof ApiError && q.error.status === 404
    return (
      <Page>
        <Button variant="ghost" size="sm" className="w-fit" onClick={() => navigate(-1)}>
          <ArrowLeft /> {t('common.back')}
        </Button>
        <Panel>
          {notFound ? (
            <EmptyState
              title={t('err.not_found')}
              hint={(q.error as Error).message}
              action={
                <Button asChild variant="outline" size="sm">
                  <Link to="/companies">{t('nav.companies')}</Link>
                </Button>
              }
            />
          ) : (
            <ErrorState error={q.error} onRetry={() => q.refetch()} />
          )}
        </Panel>
      </Page>
    )
  }

  const groupIdx = c ? gi.indexOf.get(c.company_id) : undefined

  return (
    <Page>
      <PageHeader
        title={c ? (c.name ?? c.company_id) : <Skeleton className="h-8 w-72" />}
        meta={
          c && (
            <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted-foreground">
              <span>{c.company_id}</span>
              {c.region && <span>{c.region}</span>}
              {group && (
                <Link
                  to={`/groups?g=${group.group_id}`}
                  className="inline-flex items-center gap-1.5 rounded-sm border bg-card px-2 py-0.5 font-medium text-foreground hover:border-foreground/30"
                >
                  <span className="size-2 rounded-full" style={{ background: groupColor(groupIdx) }} />
                  {t('company.group_member', { id: group.group_id })}
                </Link>
              )}
            </div>
          )
        }
        actions={
          c &&
          c.risk_score != null && (
            <div className="flex items-center gap-4 rounded-[calc(var(--radius)*1.4)] bg-card px-5 py-3 ring-1 ring-border">
              <div className="flex flex-col">
                <span className="text-xs text-muted-foreground">{t('company.risk_score')}</span>
                <span className="tabular text-[2rem] leading-none font-semibold">{fmtScore(c.risk_score)}</span>
              </div>
              <ScoreMeter score={c.risk_score} neutral showValue={false} />
            </div>
          )
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Panel title={t('company.profile')}>
          {c ? (
            <div className="flex flex-col gap-5">
              <dl className="grid grid-cols-3 gap-4">
                <Field label={t('field.n_bids')}>
                  <span className="tabular text-lg">{fmtInt(c.n_bids ?? history.length, locale)}</span>
                </Field>
                <Field label={t('field.n_wins')}>
                  <span className="tabular text-lg">{fmtInt(c.n_wins ?? history.filter((h) => h.is_winner === 1).length, locale)}</span>
                </Field>
                <Field label={t('field.win_rate')}>
                  <span className="tabular text-lg">{fmtPct(c.win_rate, 0, locale)}</span>
                </Field>
              </dl>
              {mixTotal > 0 && (
                <div className="flex flex-col gap-2">
                  <span className="text-xs text-muted-foreground">{t('company.risk_mix')}</span>
                  <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full">
                    {RISK_LEVELS.map((l) =>
                      mix[l] ? <div key={l} style={{ width: `${(mix[l] / mixTotal) * 100}%`, background: riskVar[l] }} /> : null,
                    )}
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
                    {RISK_LEVELS.map((l) => (
                      <span key={l} className="inline-flex items-center gap-1.5" style={{ color: riskVar[l] }}>
                        <RiskGlyph level={l} />
                        <span className="text-foreground">{t(riskKey[l])}</span>
                        <span className="tabular text-muted-foreground">{fmtInt(mix[l], locale)}</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <div className="border-t pt-4">
                <h3 className="mb-3 text-xs text-muted-foreground">{t('company.requisites')}</h3>
                <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Field label={t('field.director')}>{c.director ?? '—'}</Field>
                  <Field label={t('field.phone')}>{c.phone ?? '—'}</Field>
                  <Field label={t('field.address')} className="sm:col-span-2">
                    <span className="whitespace-normal">{c.address ?? '—'}</span>
                  </Field>
                  <Field label={t('field.registration_date')}>{fmtDate(c.registration_date, locale)}</Field>
                </dl>
              </div>
            </div>
          ) : (
            <ChartSkeleton height={260} />
          )}
        </Panel>

        <Panel title={t('company.activity')} description={t('company.activity_desc')}>
          {q.isPending ? (
            <ChartSkeleton height={260} />
          ) : activity.length ? (
            <>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={activity} margin={{ top: 8, right: 8, bottom: 0, left: -16 }} barGap={2}>
                    <CartesianGrid {...gridProps} />
                    <XAxis dataKey="month" {...axisProps} tickFormatter={(v: string) => fmtMonth(v, locale)} minTickGap={20} />
                    <YAxis {...axisProps} allowDecimals={false} width={44} />
                    <Tooltip
                      cursor={{ fill: 'var(--muted)', opacity: 0.6 }}
                      content={({ active, payload, label }) =>
                        active && payload?.length ? (
                          <TipCard
                            title={fmtMonth(String(label), locale)}
                            rows={[
                              { label: t('company.bids_series'), value: String(payload.find((p) => p.dataKey === 'bids')?.value ?? 0), color: 'var(--chart-other)', shape: 'square' },
                              { label: t('company.wins_series'), value: String(payload.find((p) => p.dataKey === 'wins')?.value ?? 0), color: 'var(--primary)', shape: 'square' },
                            ]}
                          />
                        ) : null
                      }
                    />
                    <Bar isAnimationActive={false} dataKey="bids" fill="var(--chart-other)" radius={[3, 3, 0, 0]} maxBarSize={14} />
                    <Bar isAnimationActive={false} dataKey="wins" fill="var(--primary)" radius={[3, 3, 0, 0]} maxBarSize={14} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <Legend
                items={[
                  { label: t('company.bids_series'), color: 'var(--chart-other)' },
                  { label: t('company.wins_series'), color: 'var(--primary)' },
                ]}
              />
            </>
          ) : (
            <EmptyState title={t('company.history_empty')} />
          )}
        </Panel>
      </div>

      <Panel title={t('company.links')} description={group ? t('company.links_desc') : undefined}>
        {!d ? (
          <TableSkeleton rows={4} cols={4} />
        ) : !group ? (
          <EmptyState title={t('company.no_group')} />
        ) : peers.isPending ? (
          <TableSkeleton rows={group.members.length - 1} cols={4} />
        ) : (
          <div className="flex flex-col gap-4">
            <DataTable data={links} columns={linkCols} pageSize={null} dense initialSorting={[{ id: 'shared', desc: true }]} />
            {group.evidence.length > 0 && (
              <ul className="flex flex-col gap-1.5 border-t pt-4 text-[0.8125rem] leading-snug">
                {group.evidence.map((e, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="mt-[0.45rem] size-1 shrink-0 rounded-full bg-foreground/50" />
                    <span>{e}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </Panel>

      <Panel title={t('company.history')}>
        {q.isPending ? (
          <TableSkeleton rows={10} cols={7} />
        ) : (
          <DataTable
            data={history}
            columns={historyCols}
            pageSize={15}
            dense
            initialSorting={[{ id: 'announce_date', desc: true }]}
            empty={<EmptyState title={t('company.history_empty')} />}
          />
        )}
      </Panel>
    </Page>
  )
}
