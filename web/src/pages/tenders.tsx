import { useDeferredValue, useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { Search, X } from 'lucide-react'
import { useAllTenders } from '@/api/hooks'
import type { RiskLevel } from '@/api/types'
import { DataTable } from '@/components/app/data-table'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { RiskGlyph } from '@/components/app/risk'
import { EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { tenderColumns } from '@/components/app/tender-columns'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { useI18n } from '@/i18n'
import { downloadCsv } from '@/lib/download'
import { fmtInt } from '@/lib/format'
import { riskKey, RISK_LEVELS } from '@/lib/risk'

const ALL = '__all__'

export default function Tenders() {
  const i18n = useI18n()
  const { t, locale } = i18n
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const q = useAllTenders()

  const search = params.get('q') ?? ''
  const level = (params.get('level') ?? '') as RiskLevel | ''
  const region = params.get('region') ?? ''
  const category = params.get('category') ?? ''
  const deferredSearch = useDeferredValue(search)

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const items = q.data?.items
  const { regions, categories } = useMemo(() => {
    const r = new Set<string>()
    const c = new Set<string>()
    for (const x of items ?? []) {
      if (x.region) r.add(x.region)
      if (x.category) c.add(x.category)
    }
    return { regions: [...r].sort(), categories: [...c].sort() }
  }, [items])

  const filtered = useMemo(() => {
    const s = deferredSearch.trim().toLowerCase()
    return (items ?? []).filter(
      (x) =>
        (!level || x.risk_level === level) &&
        (!region || x.region === region) &&
        (!category || x.category === category) &&
        (!s ||
          x.tender_id.toLowerCase().includes(s) ||
          (x.procuring_entity ?? '').toLowerCase().includes(s) ||
          (x.winner_id ?? '').toLowerCase().includes(s)),
    )
  }, [items, deferredSearch, level, region, category])

  const columns = useMemo(() => tenderColumns(i18n), [i18n])
  const hasFilters = !!(search || level || region || category)

  return (
    <Page>
      <PageHeader
        title={t('tenders.title')}
        description={t('tenders.subtitle')}
        actions={
          <Button
            variant="outline"
            size="sm"
            disabled={!filtered.length}
            onClick={() => downloadCsv('uzbrias_tenders.csv', filtered as unknown as Record<string, unknown>[])}
          >
            {t('common.download_csv')}
          </Button>
        }
      />

      <Panel contentClassName="gap-4">
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-3">
          <div className="relative w-full max-w-md">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={search}
              onChange={(e) => set('q', e.target.value)}
              placeholder={t('tenders.search')}
              className="pl-8"
              aria-label={t('tenders.search')}
            />
          </div>
          <span className="tabular ml-auto shrink-0 text-sm text-muted-foreground">
            {q.data ? t('tenders.found', { n: fmtInt(filtered.length, locale) }) : ''}
          </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
          <ToggleGroup
            type="single"
            variant="outline"
            size="sm"
            value={level || ALL}
            onValueChange={(v) => set('level', v === ALL ? '' : v)}
            aria-label={t('risk.level')}
          >
            <ToggleGroupItem value={ALL}>{t('common.all')}</ToggleGroupItem>
            {RISK_LEVELS.map((l) => (
              <ToggleGroupItem key={l} value={l} className="gap-1.5">
                <span style={{ color: `var(--risk-${l})` }} className="inline-flex">
                  <RiskGlyph level={l} />
                </span>
                {t(riskKey[l])}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
            <Select value={region || ALL} onValueChange={(v) => set('region', v === ALL ? '' : v)}>
              <SelectTrigger size="sm" className="w-52" aria-label={t('field.region')}>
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
            <Select value={category || ALL} onValueChange={(v) => set('category', v === ALL ? '' : v)}>
              <SelectTrigger size="sm" className="w-48" aria-label={t('field.category')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>{t('tenders.all_categories')}</SelectItem>
                {categories.map((c) => (
                  <SelectItem key={c} value={c}>
                    {c}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
                <X /> {t('common.reset')}
              </Button>
            )}
          </div>
        </div>

        {q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : q.isPending ? (
          <TableSkeleton rows={12} cols={9} />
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
                  hasFilters && (
                    <Button variant="outline" size="sm" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
                      {t('common.reset')}
                    </Button>
                  )
                }
              />
            }
          />
        )}
      </Panel>
    </Page>
  )
}
