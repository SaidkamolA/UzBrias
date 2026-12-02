import { useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import type { ColumnDef } from '@tanstack/react-table'
import { Network, X } from 'lucide-react'
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'
import { useCompanies } from '@/api/hooks'
import type { CartelGroup, Company } from '@/api/types'
import { CartelGraph, type GraphNode } from '@/components/app/cartel-graph'
import { axisProps, categoryTick, Legend, TipCard } from '@/components/app/chart'
import { DataTable } from '@/components/app/data-table'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { ScoreMeter } from '@/components/app/risk'
import { ChartSkeleton, EmptyState, ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { Skeleton } from '@/components/ui/skeleton'
import { useI18n } from '@/i18n'
import { coBidding, groupWins } from '@/lib/cobid'
import { fmtDate, fmtInt, fmtPct, fmtScore, fmtUzs } from '@/lib/format'
import { groupColor, useGroupIndex } from '@/lib/groups'
import { cn } from '@/lib/utils'

function GroupCard({
  g,
  index,
  active,
  onSelect,
}: {
  g: CartelGroup
  index: number
  active: boolean
  onSelect: () => void
}) {
  const { t, locale } = useI18n()
  const [open, setOpen] = useState(false)
  const evidence = open ? g.evidence : g.evidence.slice(0, 2)
  return (
    <li
      ref={(el) => {
        if (el && active) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
      }}
      className={cn(
        'relative flex flex-col gap-3 rounded-lg border bg-card p-4 transition-colors',
        active ? 'border-foreground/30 ring-1 ring-foreground/15' : 'hover:border-foreground/20',
      )}
    >
      <span className="absolute inset-y-3 left-0 w-1 rounded-r-full" style={{ background: groupColor(index) }} />
      <div className="flex items-start justify-between gap-3">
        <button type="button" onClick={onSelect} className="text-left outline-none after:absolute after:inset-0 focus-visible:underline">
          <span className="text-[0.9375rem] font-semibold">{g.group_id}</span>
          <span className="ml-2 text-sm text-muted-foreground">{t('groups.n_members', { n: g.members.length })}</span>
        </button>
        <div className="relative flex flex-col items-end gap-0.5">
          <span className="text-[0.6875rem] text-muted-foreground">{t('groups.score')}</span>
          <ScoreMeter score={g.score ?? 0} neutral />
        </div>
      </div>
      <dl className="relative flex gap-6 text-sm">
        <div>
          <dt className="text-xs text-muted-foreground">{t('groups.shared')}</dt>
          <dd className="tabular font-medium">{fmtInt(g.n_shared_tenders, locale)}</dd>
        </div>
      </dl>
      <div className="relative flex flex-wrap gap-1.5">
        {g.members.map((m, j) => (
          <Link
            key={m}
            to={`/companies/${m}`}
            className="rounded-sm border bg-background px-1.5 py-0.5 text-xs hover:border-foreground/30 hover:bg-muted"
            title={g.member_names?.[j] ?? m}
          >
            {m}
          </Link>
        ))}
      </div>
      {g.evidence.length > 0 && (
        <div className="relative">
          <h4 className="mb-1.5 text-xs text-muted-foreground">{t('groups.evidence')}</h4>
          <ul className="flex flex-col gap-1.5 text-[0.8125rem] leading-snug">
            {evidence.map((e, i) => (
              <li key={i} className="flex gap-2">
                <span className="mt-[0.45rem] size-1 shrink-0 rounded-full bg-foreground/50" />
                <span>{e}</span>
              </li>
            ))}
          </ul>
          {g.evidence.length > 2 && (
            <button type="button" onClick={() => setOpen((o) => !o)} className="mt-1.5 text-xs font-medium text-primary hover:underline">
              {open ? t('common.collapse') : t('common.more', { n: g.evidence.length - 2 })}
            </button>
          )}
        </div>
      )}
    </li>
  )
}

export default function Groups() {
  const { t, locale } = useI18n()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const gi = useGroupIndex()
  const allMembers = useMemo(() => gi.groups.flatMap((g) => g.members), [gi.groups])
  const profiles = useCompanies(allMembers)
  const [focused, setFocused] = useState<GraphNode | null>(null)

  const selected = params.get('g') ?? gi.groups[0]?.group_id ?? null
  const select = (id: string | null) => {
    const next = new URLSearchParams(params)
    if (id) next.set('g', id)
    else next.delete('g')
    setParams(next, { replace: true })
  }

  const companies = useMemo(() => new Map<string, Company>(profiles.data.map((d) => [d.company.company_id, d.company])), [profiles.data])
  const edges = useMemo(() => (profiles.isPending ? [] : coBidding(profiles.data, 2)), [profiles.data, profiles.isPending])
  const selGroup = gi.groups.find((g) => g.group_id === selected) ?? null
  const selIndex = selGroup ? gi.groups.indexOf(selGroup) : -1

  const wins = useMemo(
    () => (selGroup && !profiles.isPending ? groupWins(profiles.data, selGroup.members) : []),
    [selGroup, profiles.data, profiles.isPending],
  )
  const memberRows = useMemo(
    () =>
      (selGroup?.members ?? []).map((m) => {
        const c = companies.get(m)
        return {
          id: m,
          name: c?.name ?? m,
          n_bids: c?.n_bids ?? null,
          n_wins: c?.n_wins ?? null,
          win_rate: c?.win_rate ?? null,
          shared_wins: wins.filter((w) => w.bidder_id === m).length,
          risk: c?.risk_score ?? null,
        }
      }),
    [selGroup, companies, wins],
  )
  type MemberRow = (typeof memberRows)[number]
  const memberCols = useMemo<ColumnDef<MemberRow>[]>(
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
      { accessorKey: 'n_bids', header: t('field.n_bids'), meta: { align: 'right' } },
      { accessorKey: 'shared_wins', header: t('groups.shared_wins'), meta: { align: 'right' } },
      {
        accessorKey: 'win_rate',
        header: t('field.win_rate'),
        meta: { align: 'right' },
        cell: ({ getValue }) => fmtPct(getValue<number>(), 0, locale),
      },
    ],
    [t, locale],
  )

  const memberOrder = selGroup?.members.map((m) => companies.get(m)?.name ?? m) ?? []
  const scatter = wins.map((w) => ({
    x: Date.parse(String(w.announce_date)),
    y: memberOrder.indexOf(w.name),
    name: w.name,
    tender: w.tender_id,
    amount: w.bid_amount,
    date: w.announce_date,
  }))

  if (gi.error) {
    return (
      <Page>
        <PageHeader title={t('groups.title')} description={t('groups.subtitle')} />
        <Panel>
          <ErrorState error={gi.error} onRetry={gi.refetch} />
        </Panel>
      </Page>
    )
  }

  if (!gi.isPending && gi.groups.length === 0) {
    return (
      <Page>
        <PageHeader title={t('groups.title')} description={t('groups.subtitle')} />
        <Panel>
          <EmptyState icon={<Network className="size-6" strokeWidth={1.5} />} title={t('groups.empty')} hint={t('groups.empty_hint')} />
        </Panel>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader title={t('groups.title')} description={t('groups.subtitle')} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <Panel
          title={t('groups.graph')}
          description={t('groups.graph_desc')}
          action={
            selected && (
              <Button variant="ghost" size="sm" onClick={() => (select(null), setFocused(null))}>
                <X /> {t('common.reset')}
              </Button>
            )
          }
        >
          {gi.isPending || profiles.isPending ? (
            <div className="flex h-[460px] flex-col items-center justify-center gap-3 rounded-md bg-muted/40 lg:h-[560px]">
              <span className="text-sm text-muted-foreground">
                {t('groups.graph_loading', { n: profiles.loaded, total: profiles.total || '…' })}
              </span>
              <Progress value={profiles.total ? (profiles.loaded / profiles.total) * 100 : 5} className="w-56" />
            </div>
          ) : (
            <div className="relative">
              <CartelGraph
                groups={gi.groups}
                companies={companies}
                edges={edges}
                selected={selected}
                focused={focused?.id ?? null}
                onSelectNode={(n) => {
                  setFocused(n)
                  if (n) select(n.groupId)
                }}
                edgeTip={(a, b, n) => t('groups.edge_tip', { a, b, n })}
              />
              {focused && (
                <div className="absolute top-3 left-3 flex max-w-72 flex-col gap-1 rounded-md border bg-popover p-3 text-sm shadow-md">
                  <span className="font-semibold">{focused.name}</span>
                  <span className="text-xs text-muted-foreground">
                    {focused.id}, {t('field.group').toLowerCase()} {focused.groupId}
                  </span>
                  <span className="text-xs">
                    {t('risk.score')}: <span className="tabular font-medium">{fmtScore(focused.risk)}</span>
                  </span>
                  <Button asChild size="sm" variant="outline" className="mt-1.5 w-fit">
                    <Link to={`/companies/${focused.id}`}>{t('companies.go')}</Link>
                  </Button>
                </div>
              )}
            </div>
          )}
          <div className="flex flex-col gap-2">
            <Legend
              items={gi.groups.map((g, i) => ({
                label: g.group_id,
                color: groupColor(i),
                shape: 'dot' as const,
              }))}
            />
            <p className="text-xs text-muted-foreground">{t('groups.graph_hint')}</p>
          </div>
        </Panel>

        <section className="flex flex-col gap-3" aria-label={t('groups.list')}>
          <h2 className="text-[0.9375rem] font-semibold">{t('groups.list')}</h2>
          {gi.isPending ? (
            Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-44 w-full" />)
          ) : (
            <ul className="flex flex-col gap-3 xl:max-h-[640px] xl:overflow-y-auto xl:pr-1">
              {gi.groups.map((g, i) => (
                <GroupCard key={g.group_id} g={g} index={i} active={g.group_id === selected} onSelect={() => select(g.group_id)} />
              ))}
            </ul>
          )}
        </section>
      </div>

      {selGroup && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <Panel
            title={
              <span className="inline-flex items-center gap-2">
                <span className="size-2.5 rounded-full" style={{ background: groupColor(selIndex) }} />
                {t('groups.rotation')}: {selGroup.group_id}
              </span>
            }
            description={t('groups.rotation_desc')}
          >
            {profiles.isPending ? (
              <ChartSkeleton height={260} />
            ) : scatter.length ? (
              <div style={{ height: Math.max(200, memberOrder.length * 44 + 48) }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
                    <CartesianGrid stroke="var(--grid)" horizontal vertical={false} />
                    <XAxis
                      type="number"
                      dataKey="x"
                      domain={['dataMin', 'dataMax']}
                      {...axisProps}
                      tickFormatter={(v: number) => fmtDate(new Date(v).toISOString(), locale).slice(3)}
                      tickCount={8}
                    />
                    <YAxis
                      type="number"
                      dataKey="y"
                      domain={[-0.5, memberOrder.length - 0.5]}
                      ticks={memberOrder.map((_, i) => i)}
                      {...axisProps}
                      tick={categoryTick(24, (i) => memberOrder[Number(i)] ?? '')}
                      width={170}
                      reversed
                    />
                    <ZAxis range={[60, 60]} />
                    <Tooltip
                      cursor={{ stroke: 'var(--border)' }}
                      content={({ active, payload }) => {
                        if (!active || !payload?.length) return null
                        const p = payload[0].payload as (typeof scatter)[number]
                        return (
                          <TipCard
                            title={p.name}
                            rows={[
                              { label: t('field.tender_id'), value: p.tender },
                              { label: t('field.announce_date'), value: fmtDate(String(p.date), locale) },
                              { label: t('field.winning_bid'), value: fmtUzs(p.amount, t, locale) },
                            ]}
                          />
                        )
                      }}
                    />
                    <Scatter isAnimationActive={false}
                      data={scatter}
                      fill={groupColor(selIndex)}
                      stroke="var(--card)"
                      strokeWidth={1.5}
                      onClick={(p: { payload?: { tender?: string } }) => {
                        if (p?.payload?.tender) navigate(`/tenders/${p.payload.tender}`)
                      }}
                      className="cursor-pointer"
                    />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState title={t('groups.rotation_none')} />
            )}
          </Panel>

          <Panel title={t('groups.members')}>
            {profiles.isPending ? (
              <ChartSkeleton height={200} />
            ) : (
              <DataTable data={memberRows} columns={memberCols} pageSize={null} dense initialSorting={[{ id: 'shared_wins', desc: true }]} />
            )}
          </Panel>
        </div>
      )}
    </Page>
  )
}
