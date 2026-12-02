import { useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import type { ColumnDef } from '@tanstack/react-table'
import { Search } from 'lucide-react'
import { useAllTenders, useCompanies } from '@/api/hooks'
import { DataTable } from '@/components/app/data-table'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { ScoreMeter } from '@/components/app/risk'
import { ErrorState, TableSkeleton } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useI18n } from '@/i18n'
import { fmtInt, fmtPct, fmtUzs } from '@/lib/format'
import { groupColor, useGroupIndex } from '@/lib/groups'

interface MemberRow {
  id: string
  name: string
  group: string
  groupIndex: number
  risk: number | null
  n_bids: number | null
  win_rate: number | null
}
interface WinnerRow {
  id: string
  name: string
  wins: number
  sum: number
}

export default function Companies() {
  const { t, locale } = useI18n()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const gi = useGroupIndex()
  const members = useMemo(() => gi.groups.flatMap((g) => g.members), [gi.groups])
  const profiles = useCompanies(members)
  const tenders = useAllTenders()

  const profileMap = useMemo(() => new Map(profiles.data.map((d) => [d.company.company_id, d.company])), [profiles.data])

  const memberRows = useMemo<MemberRow[]>(
    () =>
      gi.groups.flatMap((g, i) =>
        g.members.map((m, j) => {
          const c = profileMap.get(m)
          return {
            id: m,
            name: c?.name ?? g.member_names?.[j] ?? m,
            group: g.group_id,
            groupIndex: i,
            risk: c?.risk_score ?? null,
            n_bids: c?.n_bids ?? null,
            win_rate: c?.win_rate ?? null,
          }
        }),
      ),
    [gi.groups, profileMap],
  )

  const winners = useMemo<WinnerRow[]>(() => {
    const m = new Map<string, WinnerRow>()
    for (const x of tenders.data?.items ?? []) {
      if (x.risk_level !== 'high' || !x.winner_id) continue
      const r = m.get(x.winner_id) ?? { id: x.winner_id, name: gi.names.get(x.winner_id) ?? x.winner_id, wins: 0, sum: 0 }
      r.wins++
      r.sum += x.winning_bid ?? x.estimated_price ?? 0
      m.set(x.winner_id, r)
    }
    return [...m.values()].sort((a, b) => b.wins - a.wins).slice(0, 15)
  }, [tenders.data, gi.names])

  const suggestions = useMemo(() => {
    const s = query.trim().toLowerCase()
    if (!s) return []
    const all = new Map<string, string>()
    memberRows.forEach((r) => all.set(r.id, r.name))
    winners.forEach((r) => all.has(r.id) || all.set(r.id, r.name))
    return [...all.entries()].filter(([id, n]) => id.toLowerCase().includes(s) || n.toLowerCase().includes(s)).slice(0, 6)
  }, [query, memberRows, winners])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const id = query.trim()
    if (!id) return
    navigate(`/companies/${encodeURIComponent(suggestions.length === 1 ? suggestions[0][0] : id.toUpperCase())}`)
  }

  const memberCols = useMemo<ColumnDef<MemberRow>[]>(
    () => [
      {
        accessorKey: 'name',
        header: t('field.company'),
        cell: ({ row }) => (
          <span className="flex flex-col">
            <span className="font-medium text-primary">{row.original.name}</span>
            <span className="text-xs text-muted-foreground">{row.original.id}</span>
          </span>
        ),
      },
      {
        accessorKey: 'group',
        header: t('field.group'),
        cell: ({ row }) => (
          <span className="inline-flex items-center gap-1.5">
            <span className="size-2 rounded-full" style={{ background: groupColor(row.original.groupIndex) }} />
            {row.original.group}
          </span>
        ),
      },
      { accessorKey: 'n_bids', header: t('field.n_bids'), meta: { align: 'right' }, cell: ({ getValue }) => fmtInt(getValue<number>(), locale) },
      { accessorKey: 'win_rate', header: t('field.win_rate'), meta: { align: 'right' }, cell: ({ getValue }) => fmtPct(getValue<number>(), 0, locale) },
      {
        accessorKey: 'risk',
        header: t('risk.score'),
        meta: { align: 'right' },
        cell: ({ getValue }) => <ScoreMeter score={getValue<number>()} neutral className="justify-end" />,
      },
    ],
    [t, locale],
  )

  const winnerCols = useMemo<ColumnDef<WinnerRow>[]>(
    () => [
      {
        accessorKey: 'name',
        header: t('field.company'),
        cell: ({ row }) => (
          <span className="flex flex-col">
            <span className="font-medium text-primary">{row.original.name}</span>
            {row.original.name !== row.original.id && <span className="text-xs text-muted-foreground">{row.original.id}</span>}
          </span>
        ),
      },
      { accessorKey: 'wins', header: t('companies.wins_high'), meta: { align: 'right' } },
      { accessorKey: 'sum', header: t('field.winning_bid'), meta: { align: 'right' }, cell: ({ getValue }) => fmtUzs(getValue<number>(), t, locale) },
    ],
    [t, locale],
  )

  return (
    <Page>
      <PageHeader title={t('companies.title')} description={t('companies.subtitle')} />

      <form onSubmit={submit} className="relative flex max-w-xl gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('companies.search')}
            className="pl-8"
            aria-label={t('companies.search')}
          />
          {suggestions.length > 0 && (
            <ul className="absolute top-full right-0 left-0 z-10 mt-1 overflow-hidden rounded-md border bg-popover py-1 shadow-md">
              {suggestions.map(([id, name]) => (
                <li key={id}>
                  <Link to={`/companies/${id}`} className="flex gap-2 px-3 py-1.5 text-sm hover:bg-muted">
                    <span className="font-medium">{id}</span>
                    {name !== id && <span className="truncate text-muted-foreground">{name}</span>}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
        <Button type="submit">{t('companies.go')}</Button>
      </form>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title={t('companies.in_groups')}>
          {gi.error ? (
            <ErrorState error={gi.error} onRetry={gi.refetch} />
          ) : gi.isPending ? (
            <TableSkeleton rows={8} cols={5} />
          ) : (
            <DataTable
              data={memberRows}
              columns={memberCols}
              pageSize={12}
              dense
              onRowClick={(r) => navigate(`/companies/${r.id}`)}
              initialSorting={[{ id: 'risk', desc: true }]}
            />
          )}
        </Panel>
        <Panel title={t('companies.top_winners')}>
          {tenders.error ? (
            <ErrorState error={tenders.error} onRetry={() => tenders.refetch()} />
          ) : tenders.isPending ? (
            <TableSkeleton rows={8} cols={3} />
          ) : (
            <DataTable data={winners} columns={winnerCols} pageSize={null} dense onRowClick={(r) => navigate(`/companies/${r.id}`)} />
          )}
        </Panel>
      </div>
    </Page>
  )
}
