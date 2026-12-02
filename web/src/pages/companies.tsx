import { useDeferredValue, useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import type { ColumnDef } from '@tanstack/react-table'
import { useCompanyList } from '@/api/hooks'
import type { CompanyShort } from '@/api/types'
import { DataTable } from '@/components/app/data-table'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { companyRollup, useUzScores } from '@/api/use-uzscore'
import { UzPair } from '@/components/app/uzscore'
import { SearchPill, Segmented } from '@/components/app/segmented'
import { EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { useI18n } from '@/i18n'
import { fmtInt, fmtPct } from '@/lib/format'

type Scope = 'groups' | 'all'

export default function Companies() {
  const { t, locale, dt } = useI18n()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const q = useCompanyList()
  const search = params.get('q') ?? ''
  const scope = (params.get('scope') === 'groups' ? 'groups' : 'all') as Scope
  const deferred = useDeferredValue(search)

  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v)
    else next.delete(k)
    setParams(next, { replace: true })
  }

  const items = q.data?.items
  const nInGroups = useMemo(() => (items ?? []).filter((c) => (c.n_groups_positive ?? 0) > 0).length, [items])
  const filtered = useMemo(() => {
    const s = deferred.trim().toLowerCase()
    return (items ?? []).filter(
      (c) =>
        (scope === 'all' || (c.n_groups_positive ?? 0) > 0) &&
        (!s || c.company_id.includes(s) || (c.name ?? '').toLowerCase().includes(s)),
    )
  }, [items, scope, deferred])

  const uz = useUzScores()
  const roll = useMemo(() => companyRollup(uz.data), [uz.data])
  const columns = useMemo<ColumnDef<CompanyShort>[]>(
    () => [
      {
        id: 'name',
        accessorFn: (c) => c.name ?? c.company_id,
        header: t('field.company'),
        meta: { className: 'min-w-[16rem]' },
        cell: ({ row }) => (
          <div className="flex min-w-0 flex-col gap-0.5">
            <Link to={`/companies/${row.original.company_id}`} onClick={(e) => e.stopPropagation()} className="w-fit font-medium hover:text-primary hover:underline">
              {row.original.name ?? row.original.company_id}
            </Link>
            <span className="tabular text-xs text-muted-foreground">
              {t('field.stir')} {row.original.company_id}
            </span>
          </div>
        ),
      },
      { accessorKey: 'region', header: t('field.region'), cell: ({ getValue }) => <span className="whitespace-nowrap">{dt(getValue<string>()) ?? '—'}</span> },
      { accessorKey: 'n_bids', header: t('field.n_bids'), meta: { align: 'right' } },
      { accessorKey: 'n_wins', header: t('field.n_wins'), meta: { align: 'right' } },
      {
        accessorKey: 'win_rate',
        header: t('field.win_rate'),
        meta: { align: 'right' },
        cell: ({ getValue }) => fmtPct(getValue<number>(), 0, locale),
      },
      {
        accessorKey: 'n_groups_positive',
        header: t('field.groups_positive'),
        meta: { align: 'right' },
        cell: ({ getValue }) => {
          const n = getValue<number>() ?? 0
          return n > 0 ? (
            <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-accent px-2 text-xs font-semibold text-accent-foreground">{n}</span>
          ) : (
            <span className="text-faint">0</span>
          )
        },
      },
      {
        id: 'uz_action',
        accessorFn: (r) => roll.get(r.company_id)?.action ?? 0,
        header: t('tenders.scope_action'),
        meta: { align: 'right' },
        cell: ({ getValue }) => {
          const n = getValue<number>()
          return n > 0 ? <span className="tabular font-semibold">{fmtInt(n, locale)}</span> : <span className="text-faint">0</span>
        },
      },
      {
        id: 'uz_top',
        accessorFn: (r) => roll.get(r.company_id)?.top?.total ?? -1,
        header: t('uz.top_lot'),
        cell: ({ row }) => <UzPair score={roll.get(row.original.company_id)?.top} />,
      },
    ],
    [t, locale, dt, roll],
  )

  return (
    <Page>
      <PageHeader title={t('companies.title')} tail={t('companies.tail')} />
      <Panel
        title={
          <span className="flex items-baseline gap-2">
            {t('nav.companies')}
            <span className="tabular rounded border bg-tile px-2 py-0.5 text-xs font-medium text-muted-foreground">{fmtInt(filtered.length, locale)}</span>
          </span>
        }
      >
        <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <Segmented<Scope>
            label={t('nav.companies')}
            value={scope}
            onChange={(v) => set('scope', v === 'all' ? '' : v)}
            options={[
              { value: 'all', label: t('companies.all'), count: items ? fmtInt(items.length, locale) : undefined },
              { value: 'groups', label: t('companies.in_groups'), count: items ? fmtInt(nInGroups, locale) : undefined },
            ]}
          />
          <SearchPill value={search} onChange={(v) => set('q', v)} placeholder={t('companies.search')} className="sm:w-80" />
        </div>
        {q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : !q.data ? (
          <TableSkeleton rows={10} cols={6} />
        ) : (
          <DataTable
            data={filtered}
            columns={columns}
            pageSize={25}
            onRowClick={(c) => navigate(`/companies/${c.company_id}`)}
            empty={<EmptyState title={t('search.empty')} />}
          />
        )}
      </Panel>
    </Page>
  )
}
