import { useDeferredValue, useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { Download } from 'lucide-react'
import { useAllTenders, useTenders } from '@/api/hooks'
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
import { inQueue } from '@/lib/risk'

const ALL = '__all__'
type Scope = 'queue' | 'scored' | 'none'

export default function Tenders() {
  const i18n = useI18n()
  const { t, locale } = i18n
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const scope = (['queue', 'scored', 'none'].includes(params.get('scope') ?? '') ? params.get('scope') : 'queue') as Scope
  const search = params.get('q') ?? ''
  const region = params.get('region') ?? ''
  const deferred = useDeferredValue(search)

  const scored = useAllTenders()
  const none = useTenders(scope === 'none' ? { risk_level: 'insufficient_data', limit: 10_000 } : { limit: 1, risk_level: 'insufficient_data' })
  const q = scope === 'none' ? none : scored

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const items = q.data?.items
  const regions = useMemo(() => [...new Set((items ?? []).map((x) => x.region).filter(Boolean) as string[])].sort(), [items])
  const counts = useMemo(() => {
    const all = scored.data?.items ?? []
    return {
      queue: all.filter((x) => inQueue(x.risk_level)).length,
      scored: all.length,
      none: scored.data?.hidden_insufficient ?? none.data?.total,
    }
  }, [scored.data, none.data])

  const filtered = useMemo(() => {
    const s = deferred.trim().toLowerCase()
    return (items ?? []).filter(
      (x) =>
        (scope !== 'queue' || inQueue(x.risk_level)) &&
        (!region || x.region === region) &&
        (!s ||
          x.tender_id.toLowerCase().includes(s) ||
          (x.lot_number ?? '').includes(s) ||
          (x.title ?? '').toLowerCase().includes(s) ||
          (x.customer_name ?? x.procuring_entity ?? '').toLowerCase().includes(s) ||
          (x.winner_name ?? '').toLowerCase().includes(s)),
    )
  }, [items, scope, region, deferred])

  const columns = useMemo(() => tenderColumns(i18n), [i18n])

  return (
    <Page>
      <PageHeader title={t('tenders.title')} tail={t('tenders.tail')} description={t('tenders.subtitle')} />

      <Panel
        title={
          <span className="flex items-baseline gap-2">
            {t('nav.tenders')}
            <span className="num-display text-[1.5rem] text-muted-foreground">{fmtInt(filtered.length, locale)}</span>
          </span>
        }
        action={
          <Button
            variant="secondary"
            className="h-10 px-4"
            disabled={!filtered.length}
            onClick={() => downloadCsv(`uzbrias-lots-${scope}.csv`, filtered as unknown as Record<string, unknown>[])}
          >
            <Download /> {t('common.download_csv')}
          </Button>
        }
      >
        <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center">
          <Segmented<Scope>
            label={t('risk.level')}
            value={scope}
            onChange={(v) => set('scope', v === 'queue' ? '' : v)}
            options={[
              { value: 'queue', label: t('tenders.scope_queue'), count: fmtInt(counts.queue, locale) },
              { value: 'scored', label: t('tenders.scope_scored'), count: fmtInt(counts.scored, locale) },
              { value: 'none', label: t('tenders.scope_none'), count: counts.none !== undefined ? fmtInt(counts.none, locale) : undefined },
            ]}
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
                    {r}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
        {scope === 'none' && <p className="mb-4 rounded-lg bg-tile px-4 py-3 text-[0.8125rem] text-muted-foreground">{t('tenders.none_hint')}</p>}

        {q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : !q.data ? (
          <TableSkeleton rows={10} cols={8} />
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
