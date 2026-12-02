import { useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import type { ColumnDef } from '@tanstack/react-table'
import { useCompanies, useGroup, useGroupGraph, useGroups } from '@/api/hooks'
import type { CartelGroup, CompanyDetail, SharedTender } from '@/api/types'
import { DataTable } from '@/components/app/data-table'
import { GroupGraphView } from '@/components/app/group-graph'
import { BigNumber } from '@/components/app/kpi'
import { ProtocolLink } from '@/components/app/links'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { ScoreMeter } from '@/components/app/risk'
import { Segmented } from '@/components/app/segmented'
import { ChartSkeleton, EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { ColumnChart, Legend, RadarChart } from '@/components/app/viz'
import { Switch } from '@/components/app/switch'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtNum, fmtUzs, num, shortName } from '@/lib/format'
import { cn } from '@/lib/utils'
import { GROUP_WEIGHTS, Tag } from './tender'

type TypeFilter = 'all' | 'pair' | 'triple'
type Role = 'win' | 'start' | 'reserve' | 'bid'

const RADAR_KEYS = ['directed_cover', 'exact_buyer', 'exact_winner', 'ml', 'rotation'] as const

/** Доли от максимального веса компонентов + ротация побед (разные победители среди участников). */
function profile(g: CartelGroup): number[] {
  const c = g.components ?? {}
  const winners = new Set((g.shared_tenders ?? []).map((s) => s.winner_id).filter((w) => w && g.members.includes(w)))
  return RADAR_KEYS.map((k) =>
    k === 'rotation' ? (g.members.length ? winners.size / g.members.length : 0) : Math.min(1, (num(c[k]) ?? 0) / GROUP_WEIGHTS[k]),
  )
}

/** Роль каждого участника группы в совместном лоте — по историям заявок участников. */
function rolesFor(details: CompanyDetail[], tenderId: string): { id: string; name: string; role: Role }[] {
  const out: { id: string; name: string; role: Role }[] = []
  for (const d of details) {
    const h = d.history.find((x) => x.tender_id === tenderId)
    if (!h) continue
    const start = num(h.starting_price_uzs) ?? num(h.estimated_price)
    const role: Role =
      h.is_winner === 1 ? 'win' : start !== null && Math.abs(h.bid_amount - start) <= 0.01 ? 'start' : h.is_reserve === 1 ? 'reserve' : 'bid'
    out.push({ id: d.company.company_id, name: d.company.name ?? d.company.company_id, role })
  }
  const order: Record<Role, number> = { win: 0, start: 1, reserve: 2, bid: 3 }
  return out.sort((a, b) => order[a.role] - order[b.role])
}

export default function Groups() {
  const { t, locale } = useI18n()
  const [params, setParams] = useSearchParams()
  const type = (['pair', 'triple'].includes(params.get('type') ?? '') ? params.get('type') : 'all') as TypeFilter
  const zero = params.get('zero') === '1'
  const filter = { include_zero: zero, type: type === 'all' ? undefined : type }
  const groups = useGroups(filter)
  const graph = useGroupGraph(filter)
  const list = groups.data ?? []
  const selectedId = params.get('g') ?? list[0]?.group_id ?? null
  const [shown, setShown] = useState(60)

  const set = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v)
      else next.delete(k)
    }
    setParams(next, { replace: true })
  }

  return (
    <Page>
      <PageHeader
        title={t('groups.title')}
        tail={t('groups.tail')}
        description={t('groups.subtitle')}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <Segmented<TypeFilter>
              label={t('groups.title')}
              className="bg-card"
              value={type}
              onChange={(v) => set({ type: v === 'all' ? null : v, g: null })}
              options={[
                { value: 'all', label: t('groups.filter_all') },
                { value: 'pair', label: t('groups.filter_pair') },
                { value: 'triple', label: t('groups.filter_triple') },
              ]}
            />
            <Switch checked={zero} onChange={(v) => set({ zero: v ? '1' : null, g: null })} label={t('groups.with_zero')} />
          </div>
        }
      />

      {groups.isError ? (
        <Panel>
          <ErrorState error={groups.error} onRetry={() => groups.refetch()} />
        </Panel>
      ) : groups.data && !list.length ? (
        <Panel>
          <EmptyState title={t('groups.empty')} hint={t('groups.empty_hint')} />
        </Panel>
      ) : (
        <>
          <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
            <Panel title={t('groups.graph')} description={t('groups.graph_desc')} className="xl:col-span-2">
              {graph.data ? (
                <>
                  <GroupGraphView
                    graph={graph.data}
                    selected={selectedId}
                    onSelect={(g) => g && set({ g })}
                    edgeTip={(a, b, n) => t('groups.edge_tip', { a, b, n })}
                  />
                  <p className="mt-3 text-xs text-muted-foreground">{t('groups.graph_hint')}</p>
                </>
              ) : graph.isError ? (
                <ErrorState error={graph.error} onRetry={() => graph.refetch()} />
              ) : (
                <ChartSkeleton height={480} />
              )}
            </Panel>
            <Panel
              title={t('groups.list')}
              action={<span className="num-display text-[1.5rem] text-muted-foreground">{fmtInt(list.length, locale)}</span>}
              contentClassName="min-h-0"
            >
              {!groups.data ? (
                <TableSkeleton rows={8} cols={2} />
              ) : (
                <ul className="-mx-2 flex max-h-[560px] flex-col gap-1 overflow-y-auto px-2">
                  {list.slice(0, shown).map((g) => {
                    const on = g.group_id === selectedId
                    return (
                      <li key={g.group_id}>
                        <button
                          type="button"
                          onClick={() => set({ g: g.group_id })}
                          aria-pressed={on}
                          className={cn(
                            'flex w-full flex-col gap-1.5 rounded-lg px-3.5 py-3 text-left transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
                            on ? 'bg-foreground text-background' : 'hover:bg-tile',
                          )}
                        >
                          <span className="flex items-center gap-2">
                            <span className="text-sm font-semibold">{g.group_id}</span>
                            <span className={cn('text-xs', on ? 'opacity-70' : 'text-muted-foreground')}>
                              {g.type === 'triple' ? t('groups.triple') : t('groups.pair')} · {fmtInt(g.n_shared_tenders, locale)} {t('unit.lots')}
                            </span>
                            <span className="tabular ml-auto text-sm font-medium">{fmtNum(g.score, 2, locale)}</span>
                          </span>
                          <span className={cn('line-clamp-1 text-[0.8125rem]', on ? 'opacity-80' : 'text-muted-foreground')}>
                            {(g.member_names ?? g.members).map(shortName).join(' · ')}
                          </span>
                        </button>
                      </li>
                    )
                  })}
                  {list.length > shown && (
                    <li>
                      <button type="button" onClick={() => setShown((n) => n + 200)} className="w-full rounded-lg py-2.5 text-sm font-medium text-primary hover:bg-tile">
                        {t('common.more', { n: fmtInt(Math.min(200, list.length - shown), locale) })}
                      </button>
                    </li>
                  )}
                </ul>
              )}
            </Panel>
          </section>

          {selectedId && <GroupDetail id={selectedId} fromList={list.find((g) => g.group_id === selectedId)} all={list} />}
        </>
      )}
    </Page>
  )
}

function GroupDetail({ id, fromList, all }: { id: string; fromList?: CartelGroup; all: CartelGroup[] }) {
  const { t, tx, locale } = useI18n()
  const navigate = useNavigate()
  const one = useGroup(fromList ? undefined : id)
  const g = fromList ?? one.data
  const members = useCompanies(g?.members ?? [])
  const [flagged, setFlagged] = useState(false)

  const avg = useMemo(() => {
    const pos = all.filter((x) => (x.score ?? 0) > 0)
    if (!pos.length) return null
    const ps = pos.map(profile)
    return RADAR_KEYS.map((_, i) => ps.reduce((s, p) => s + p[i], 0) / ps.length)
  }, [all])

  const lots = useMemo(() => {
    const items = g?.shared_tenders ?? []
    return items
      .map((s) => ({ ...s, roles: rolesFor(members.data, s.tender_id) }))
      .filter((s) => !flagged || s.directed_cover || s.exact_field)
  }, [g, members.data, flagged])

  const wins = useMemo(() => {
    if (!g) return []
    const counts = new Map<string, number>(g.members.map((m) => [m, 0]))
    let outside = 0
    for (const s of g.shared_tenders ?? []) {
      if (s.winner_id && counts.has(s.winner_id)) counts.set(s.winner_id, (counts.get(s.winner_id) ?? 0) + 1)
      else if (s.winner_id) outside++
    }
    const names = new Map(g.members.map((m, i) => [m, g.member_names?.[i] ?? m]))
    const rows = [...counts.entries()].map(([m, n]) => ({ key: m, label: shortName(names.get(m)).slice(0, 14), title: names.get(m), value: n }))
    if (outside) rows.push({ key: '_outside', label: t('groups.others'), title: t('groups.outside_win'), value: outside })
    return rows
  }, [g, t])

  const columns = useMemo<ColumnDef<SharedTender & { roles: ReturnType<typeof rolesFor> }>[]>(
    () => [
      {
        accessorKey: 'tender_id',
        header: t('field.tender_id'),
        meta: { className: 'min-w-[15rem] max-w-[22rem]' },
        cell: ({ row }) => (
          <div className="flex min-w-0 flex-col gap-0.5">
            <Link to={`/tenders/${row.original.tender_id}`} onClick={(e) => e.stopPropagation()} className="w-fit font-medium hover:text-primary hover:underline">
              {row.original.tender_id}
            </Link>
            <span className="line-clamp-1 text-[0.8125rem] whitespace-normal text-muted-foreground">{row.original.title ?? '—'}</span>
          </div>
        ),
      },
      {
        id: 'date',
        accessorFn: (r) => r.announce_date ?? '',
        header: t('field.date'),
        cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtDate(getValue<string>(), locale)}</span>,
      },
      {
        id: 'start',
        accessorFn: (r) => r.starting_price_uzs ?? r.estimated_price ?? null,
        header: t('field.start_price'),
        meta: { align: 'right' },
        cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtUzs(getValue<number>(), t, locale)}</span>,
      },
      {
        id: 'roles',
        header: t('groups.roles'),
        enableSorting: false,
        meta: { className: 'min-w-[14rem]' },
        cell: ({ row }) => {
          const r = row.original.roles
          if (!r.length)
            return members.isPending ? (
              <span className="inline-block h-4 w-32 animate-pulse rounded bg-tile" />
            ) : (
              <span className="text-[0.8125rem] text-muted-foreground">{shortName(row.original.winner_name)}</span>
            )
          return (
            <div className="flex flex-col gap-1">
              {r.map((x) => (
                <span key={x.id} className="flex items-center gap-2 text-[0.8125rem]">
                  <RoleDot role={x.role} />
                  <span className="truncate">{shortName(x.name)}</span>
                  <span className="text-xs text-muted-foreground">{tx(`groups.role_${x.role}`)}</span>
                </span>
              ))}
              {row.original.winner_id && !r.some((x) => x.role === 'win') && (
                <span className="flex items-center gap-2 text-[0.8125rem] text-muted-foreground">
                  <span className="size-2 shrink-0 rounded-full border border-faint" />
                  <span className="truncate">{shortName(row.original.winner_name)}</span>
                  <span className="text-xs">{t('groups.role_win')}</span>
                </span>
              )}
            </div>
          )
        },
      },
      {
        id: 'flags',
        header: '',
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex flex-col items-start gap-1">
            {row.original.directed_cover && <Tag tone="primary">{t('groups.flag_cover')}</Tag>}
            {row.original.exact_field && <Tag>{t('groups.flag_exact')}</Tag>}
          </div>
        ),
      },
      {
        accessorKey: 'risk_score',
        header: t('risk.score'),
        meta: { align: 'right' },
        sortingFn: (a, b) => (a.original.risk_score ?? -1) - (b.original.risk_score ?? -1),
        cell: ({ row }) => <ScoreMeter score={row.original.risk_score} level={row.original.risk_level} className="justify-end" />,
      },
      {
        id: 'protocol',
        header: t('common.protocol'),
        enableSorting: false,
        cell: ({ row }) => <ProtocolLink url={row.original.protocol_url} />,
      },
    ],
    [t, locale, members.isPending],
  )

  if (!g) {
    return one.isError ? (
      <Panel>
        <ErrorState error={one.error} onRetry={() => one.refetch()} />
      </Panel>
    ) : (
      <ChartSkeleton height={320} />
    )
  }

  const values = profile(g)
  return (
    <>
      <section className="grid grid-cols-1 gap-4 md:gap-5 lg:grid-cols-2 xl:grid-cols-3">
        <Panel
          title={
            <span className="flex items-center gap-2">
              {g.group_id}
              <span className="rounded-full bg-tile px-2.5 py-0.5 text-xs font-medium text-muted-foreground">
                {g.type === 'triple' ? t('groups.triple') : t('groups.pair')}
                {g.rank ? ` · ${t('groups.rank', { n: g.rank })}` : ''}
              </span>
            </span>
          }
        >
          <div className="flex flex-col gap-5">
            <div className="flex items-end justify-between gap-4">
              <div className="flex flex-col gap-1">
                <span className="text-xs text-muted-foreground">{t('groups.score')}</span>
                <BigNumber value={fmtNum(g.score, 2, locale)} tail="/1" className="text-[3rem]" />
              </div>
              <div className="flex flex-col items-end gap-1">
                <span className="text-xs text-muted-foreground">{t('groups.shared')}</span>
                <span className="num-display text-[2rem]">{fmtInt(g.n_shared_tenders, locale)}</span>
              </div>
            </div>
            <ul className="flex flex-col gap-2">
              {(g.members_info ?? g.members.map((m, i) => ({ company_id: m, name: g.member_names?.[i] ?? m, region: null }))).map((m) => (
                <li key={m.company_id}>
                  <Link to={`/companies/${m.company_id}`} className="flex items-center justify-between gap-3 rounded-lg bg-tile px-3.5 py-2.5 text-sm hover:bg-bar">
                    <span className="truncate font-medium">{m.name}</span>
                    <span className="tabular shrink-0 text-xs text-muted-foreground">{m.company_id}</span>
                  </Link>
                </li>
              ))}
            </ul>
            <div className="flex flex-col gap-2.5">
              <span className="text-xs text-muted-foreground">{t('groups.evidence')}</span>
              <ul className="flex flex-col gap-2.5">
                {(g.evidence_plain ?? g.evidence).map((e, i) => (
                  <li key={i} className="flex gap-2.5 text-[0.875rem] leading-relaxed">
                    <span className="mt-2 size-1.5 shrink-0 rounded-full bg-primary" />
                    {e}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </Panel>

        <Panel title={t('groups.profile')} description={t('groups.profile_desc')}>
          <RadarChart
            label={t('groups.profile')}
            axes={RADAR_KEYS.map((k) => ({ key: k, label: tx(`comp.${k}`, k) }))}
            series={[
              ...(avg ? [{ name: t('groups.avg'), values: avg, tone: 'muted' as const }] : []),
              { name: g.group_id, values, tone: 'primary' as const },
            ]}
            format={(v) => fmtNum(v, 2, locale)}
            className="mx-auto max-w-[460px]"
          />
          <Legend
            className="mt-2 justify-center"
            items={[
              { label: g.group_id, color: 'var(--primary)' },
              ...(avg ? [{ label: t('groups.avg'), color: 'var(--faint)', shape: 'dash' as const }] : []),
            ]}
          />
        </Panel>

        <Panel title={t('groups.rotation')} description={t('groups.rotation_desc')} className="lg:col-span-2 xl:col-span-1">
          <ColumnChart ariaLabel={t('groups.rotation')} height={320} hatch data={wins} format={(v) => fmtInt(v, locale)} />
        </Panel>
      </section>

      <Panel
        title={t('groups.lots')}
        description={t('groups.lots_desc')}
        action={<Switch checked={flagged} onChange={setFlagged} label={t('groups.only_flagged')} className="bg-tile" />}
      >
        <DataTable data={lots} columns={columns} pageSize={20} onRowClick={(r) => navigate(`/tenders/${r.tender_id}`)} />
        <Legend
          className="mt-4"
          items={[
            { label: t('groups.role_win'), color: 'var(--primary)' },
            { label: t('groups.role_start'), color: 'var(--risk-medium)' },
            { label: t('groups.role_reserve'), color: 'var(--bar-strong)' },
          ]}
        />
      </Panel>
    </>
  )
}

function RoleDot({ role }: { role: Role }) {
  const color = role === 'win' ? 'bg-primary' : role === 'start' ? 'bg-risk-medium' : role === 'reserve' ? 'bg-bar-strong' : 'bg-bar'
  return <span className={cn('size-2 shrink-0 rounded-full', color)} />
}
