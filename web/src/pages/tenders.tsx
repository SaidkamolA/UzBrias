import { useDeferredValue, useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { Download } from 'lucide-react'
import { useUzScores } from '@/api/use-uzscore'
import { DataTable } from '@/components/app/data-table'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { SearchPill, Segmented } from '@/components/app/segmented'
import { EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { tenderColumns } from '@/components/app/tender-columns'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useI18n } from '@/i18n'
import { downloadCsv } from '@/lib/download'
import { fmtInt } from '@/lib/format'

const ALL = '__all__'
/** Уровней нет: «с сигналами» в балле во время тендера, после тендера, или весь каталог. Порядок — по баллу. */
type Scope = 'during' | 'after' | 'all'
const SCOPES: Scope[] = ['during', 'after', 'all']

export default function Tenders() {
  const i18n = useI18n()
  const { t, locale, dt } = i18n
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const search = params.get('q') ?? ''
  const region = params.get('region') ?? ''
  const deferred = useDeferredValue(search)

  const q = useUzScores()
  const scores = q.data?.scores
  const asked = SCOPES.includes(params.get('scope') as Scope) ? (params.get('scope') as Scope) : null

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const items = q.data?.lots
  const regions = useMemo(() => [...new Set((items ?? []).map((x) => x.region).filter(Boolean) as string[])].sort((a, b) => dt(a).localeCompare(dt(b))), [items, dt])
  const counts = useMemo(() => {
    const c: Record<Scope, number> = { during: 0, after: 0, all: 0 }
    for (const x of scores?.values() ?? []) {
      c.all++
      if (x.during > 0) c.during++
      if (x.after > 0) c.after++
    }
    return c
  }, [scores])
  // нечего проверять — по умолчанию показываем весь каталог, а не пустую таблицу
  const scope: Scope = asked ?? (scores && counts.during === 0 ? 'all' : 'during')

  const filtered = useMemo(() => {
    const s = deferred.trim().toLowerCase()
    const inScope = (id: string) => {
      const x = scores?.get(id)
      if (scope === 'all') return true
      return !!x && (scope === 'during' ? x.during > 0 : x.after > 0)
    }
    const rank = (id: string) => {
      const x = scores?.get(id)
      if (!x) return -1
      return scope === 'after' ? x.after + x.during / 1000 : x.total
    }
    return (items ?? []).filter(
      (x) =>
        inScope(x.tender_id) &&
        (!region || x.region === region) &&
        (!s ||
          x.tender_id.toLowerCase().includes(s) ||
          (x.lot_number ?? '').includes(s) ||
          (x.title ?? '').toLowerCase().includes(s) ||
          (x.customer_name ?? x.procuring_entity ?? '').toLowerCase().includes(s) ||
          (x.winner_name ?? '').toLowerCase().includes(s)),
    ).sort((a, b) => rank(b.tender_id) - rank(a.tender_id))
  }, [items, scores, scope, region, deferred])

  const columns = useMemo(() => tenderColumns(i18n, { scores }), [i18n, scores])

  return (
    <Page>
      <PageHeader title={t('tenders.title')} tail={t('tenders.tail')} />

      <Panel
        title={
          <span className="flex items-baseline gap-2">
            {t('nav.tenders')}
            <span className="tabular rounded border bg-tile px-2 py-0.5 text-xs font-medium text-muted-foreground">{fmtInt(filtered.length, locale)}</span>
          </span>
        }
        action={
          <Button
            variant="secondary"
            className="h-10 px-4"
            disabled={!filtered.length}
            onClick={() =>
              downloadCsv(
                `uzbrias-lots-${scope}.csv`,
                filtered.map(({ bids: _b, ...x }) => {
                  const u = scores?.get(x.tender_id)
                  return { ...x, score_during: u?.during, score_after: u?.after, uzbrias_checks: u?.hits.join(' ') }
                }) as unknown as Record<string, unknown>[],
              )
            }
          >
            <Download /> {t('common.download_csv')}
          </Button>
        }
      >
        <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center">
          <Segmented<Scope>
            label={t('uz.ball')}
            value={scope}
            onChange={(v) => set('scope', v)}
            options={SCOPES.map((v) => ({
              value: v,
              label: v === 'all' ? t('tenders.scope_all') : t(v === 'during' ? 'tenders.scope_during' : 'tenders.scope_after'),
              count: scores ? fmtInt(counts[v], locale) : undefined,
            }))}
          />
          <div className="flex flex-1 flex-col gap-3 sm:flex-row lg:justify-end">
            <SearchPill value={search} onChange={(v) => set('q', v)} placeholder={t('tenders.search')} className="sm:w-80" />
            <Select value={region || ALL} onValueChange={(v) => set('region', v === ALL ? '' : v)}>
              <SelectTrigger className="h-10! w-full border-0 bg-tile sm:w-56" aria-label={t('field.region')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>{t('tenders.all_regions')}</SelectItem>
                {regions.map((r) => (
                  <SelectItem key={r} value={r}>
                    {dt(r)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        {q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : !q.data ? (
          <div className="flex flex-col gap-3">
            <span className="text-xs text-muted-foreground">{t('uz.loading', { pct: fmtInt(Math.round(q.progress * 100), locale) + ' %' })}</span>
            <TableSkeleton rows={10} cols={8} />
          </div>
        ) : (
          <DataTable
            data={filtered}
            columns={columns}
            pageSize={25}
            onRowClick={(r) => navigate(`/tenders/${r.tender_id}`)}
            empty={
              <EmptyState
                title={t('tenders.empty')}
                hint={t('tenders.empty_hint')}
                action={
                  <Button variant="secondary" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
                    {t('common.reset')}
                  </Button>
                }
              />
            }
          />
        )}
      </Panel>
    </Page>
  )
}
