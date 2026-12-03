import { useMemo, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { ChevronDown, Download, FileText, SlidersHorizontal } from 'lucide-react'
import { apiDownload } from '@/api/client'
import { useFacets, useTenders } from '@/api/hooks'
import type { TenderQuery } from '@/api/types'
import { PlainNote } from '@/components/app/plain'
import { Empty, ErrorState, LevelBadge, Loading, Page, PageHeader } from '@/components/app/kit'
import { TenderTable, type SortKey } from '@/components/app/tender-table'
import { btnPrimary, btnSecondary, fieldCls } from '@/lib/ui'
import { useI18n } from '@/i18n'
import { fmtInt } from '@/lib/format'
import { LEVELS, levelSoftVar, levelVar } from '@/lib/risk'
import { cn } from '@/lib/utils'

const PAGE = 50
const FILTER_KEYS = ['q', 'level', 'region', 'category', 'customer', 'date_from', 'date_to', 'min_price', 'max_price'] as const

export default function Tenders() {
  const { t, dt } = useI18n()
  const [sp, setSp] = useSearchParams()
  const facets = useFacets()

  const get = (k: string) => sp.get(k) ?? ''
  const sort = (sp.get('sort') as SortKey) || 'score'
  const order = (sp.get('order') as 'asc' | 'desc') || 'desc'
  const page = Math.max(1, Number(sp.get('page')) || 1)
  const levels = get('level').split(',').filter(Boolean)

  const query: TenderQuery = useMemo(() => {
    const num = (k: string) => (sp.get(k) ? Number(sp.get(k)) : undefined)
    return {
      q: sp.get('q') || undefined,
      level: sp.get('level') || undefined,
      region: sp.get('region') || undefined,
      category: sp.get('category') || undefined,
      customer: sp.get('customer') || undefined,
      date_from: sp.get('date_from') || undefined,
      date_to: sp.get('date_to') || undefined,
      min_price: num('min_price'),
      max_price: num('max_price'),
      sort,
      order,
      limit: PAGE,
      offset: (page - 1) * PAGE,
    }
  }, [sp, sort, order, page])
  const list = useTenders(query)
  // счётчики плиток уровней — без фильтра по уровню, чтобы числа не пропадали при выборе
  const levelQuery = useMemo(() => ({ ...query, level: undefined, limit: 1, offset: 0 }), [query])
  const counts = useTenders(levelQuery).data?.levels ?? list.data?.levels

  const update = (patch: Record<string, string | null>, keepPage = false) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v)
      else next.delete(k)
    }
    if (!keepPage) next.delete('page')
    setSp(next, { replace: true })
  }

  // поля ввода текста применяются по кнопке «Найти» (и Enter), выпадающие списки — сразу
  const [draft, setDraft] = useState({ q: get('q'), customer: get('customer'), min_price: get('min_price'), max_price: get('max_price') })
  const spKey = sp.toString()
  const [prevKey, setPrevKey] = useState(spKey)
  if (prevKey !== spKey) {
    setPrevKey(spKey)
    setDraft({ q: get('q'), customer: get('customer'), min_price: get('min_price'), max_price: get('max_price') })
  }
  const applyDraft = (e: FormEvent) => {
    e.preventDefault()
    update(draft)
  }

  const toggleLevel = (l: string) => {
    const next = levels.includes(l) ? levels.filter((x) => x !== l) : [...levels, l]
    update({ level: next.join(',') || null })
  }
  const onSort = (k: SortKey) => update({ sort: k, order: sort === k && order === 'desc' ? 'asc' : 'desc' }, false)
  const hasFilters = FILTER_KEYS.some((k) => sp.get(k))
  const total = list.data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE))

  const [exporting, setExporting] = useState(false)
  const [moreFilters, setMoreFilters] = useState(false)
  const exportCsv = async () => {
    setExporting(true)
    try {
      const { limit: _l, offset: _o, ...rest } = query
      void _l
      void _o
      await apiDownload('/tenders/export.csv', { ...rest }, 'uzbrias-queue.csv')
    } finally {
      setExporting(false)
    }
  }

  return (
    <Page>
      <PageHeader
        icon={FileText}
        title={t('tenders.title')}
        lead={t('tenders.lead')}
        actions={
          <button type="button" className={btnSecondary} onClick={exportCsv} disabled={exporting || !total}>
            <Download className="size-4" aria-hidden />
            {exporting ? t('state.loading') : t('tenders.export')}
          </button>
        }
      />
      <PlainNote>{t('plain.queue')}</PlainNote>

      <fieldset className="mb-4 grid grid-cols-2 gap-3 @4xl:grid-cols-4">
        <legend className="mb-2 text-sm font-medium">{t('tenders.levels_label')}</legend>
        {LEVELS.map((l) => {
          const on = levels.includes(l)
          const n = counts?.[l]
          const sum = LEVELS.reduce((a, x) => a + (counts?.[x] ?? 0), 0)
          const share = n && sum ? Math.max(2, (n / sum) * 100) : 0
          return (
            <button
              key={l}
              type="button"
              aria-pressed={on}
              onClick={() => toggleLevel(l)}
              style={{ background: levelSoftVar[l], ['--tw-ring-color' as string]: levelVar[l] }}
              className={cn(
                'group relative flex flex-col gap-2 overflow-hidden rounded-xl border p-3 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow-md',
                on && 'ring-2 ring-offset-2',
                levels.length > 0 && !on && 'opacity-60',
              )}
            >
              <span className="flex items-center justify-between gap-2">
                <LevelBadge level={l} />
                <span aria-hidden className="flex size-5 items-center justify-center rounded-md border bg-paper text-xs font-bold" style={on ? { background: levelVar[l], borderColor: levelVar[l], color: '#fff' } : undefined}>
                  {on ? '✓' : ''}
                </span>
              </span>
              <span className="num text-2xl font-bold @4xl:text-3xl" style={{ color: levelVar[l] }}>{n !== undefined ? fmtInt(n, t) : '—'}</span>
              <span aria-hidden className="h-1.5 w-full overflow-hidden rounded-full bg-paper/70">
                <span className="block h-full rounded-full" style={{ width: `${share}%`, background: levelVar[l] }} />
              </span>
            </button>
          )
        })}
      </fieldset>

      <form
        onSubmit={applyDraft}
        data-collapsed={!moreFilters}
        className="sheet mb-5 grid gap-4 p-4 @2xl:grid-cols-2 @2xl:p-5 @5xl:grid-cols-4"
        aria-label={t('tenders.filters')}
      >
        <div className="@2xl:col-span-2">
          <label htmlFor="f-q" className="mb-1 block text-sm font-medium">{t('filter.search')}</label>
          <input id="f-q" className={fieldCls} value={draft.q} placeholder={t('filter.search_ph')} onChange={(e) => setDraft({ ...draft, q: e.target.value })} />
        </div>
        <button type="button" className={cn(btnSecondary, 'filter-toggle justify-between')} aria-expanded={moreFilters} onClick={() => setMoreFilters((v) => !v)}>
          <span className="inline-flex items-center gap-2">
            <SlidersHorizontal className="size-4" aria-hidden />
            {t('tenders.filters')}
          </span>
          <ChevronDown className={cn('size-4 transition-transform', moreFilters && 'rotate-180')} aria-hidden />
        </button>
        <div className="filter-opt">
          <label htmlFor="f-customer" className="mb-1 block text-sm font-medium">{t('filter.customer')}</label>
          <input id="f-customer" className={fieldCls} value={draft.customer} placeholder={t('filter.customer_ph')} onChange={(e) => setDraft({ ...draft, customer: e.target.value })} />
        </div>
        <div className="filter-opt">
          <label htmlFor="f-region" className="mb-1 block text-sm font-medium">{t('filter.region')}</label>
          <select id="f-region" className={fieldCls} value={get('region')} onChange={(e) => update({ region: e.target.value || null })}>
            <option value="">{t('filter.all')}</option>
            {facets.data?.regions.map((r) => <option key={r} value={r}>{dt(r)}</option>)}
          </select>
        </div>
        <div className="filter-opt">
          <label htmlFor="f-category" className="mb-1 block text-sm font-medium">{t('filter.category')}</label>
          <select id="f-category" className={fieldCls} value={get('category')} onChange={(e) => update({ category: e.target.value || null })}>
            <option value="">{t('filter.all')}</option>
            {facets.data?.categories.map((c) => <option key={c} value={c}>{dt(c)}</option>)}
          </select>
        </div>
        <fieldset className="filter-opt grid grid-cols-2 gap-2">
          <legend className="mb-1 text-sm font-medium">{t('filter.period')}</legend>
          <label className="sr-only" htmlFor="f-from">{t('filter.date_from')}</label>
          <input id="f-from" type="date" className={fieldCls} value={get('date_from')} min={facets.data?.date_range?.[0]} max={facets.data?.date_range?.[1]} onChange={(e) => update({ date_from: e.target.value || null })} />
          <label className="sr-only" htmlFor="f-to">{t('filter.date_to')}</label>
          <input id="f-to" type="date" className={fieldCls} value={get('date_to')} min={facets.data?.date_range?.[0]} max={facets.data?.date_range?.[1]} onChange={(e) => update({ date_to: e.target.value || null })} />
        </fieldset>
        <fieldset className="filter-opt grid grid-cols-2 gap-2">
          <legend className="mb-1 text-sm font-medium">{t('filter.price')}</legend>
          <label className="sr-only" htmlFor="f-pmin">{t('filter.price_from')}</label>
          <input id="f-pmin" inputMode="numeric" className={fieldCls} placeholder={t('filter.price_from')} value={draft.min_price} onChange={(e) => setDraft({ ...draft, min_price: e.target.value.replace(/\D/g, '') })} />
          <label className="sr-only" htmlFor="f-pmax">{t('filter.price_to')}</label>
          <input id="f-pmax" inputMode="numeric" className={fieldCls} placeholder={t('filter.price_to')} value={draft.max_price} onChange={(e) => setDraft({ ...draft, max_price: e.target.value.replace(/\D/g, '') })} />
        </fieldset>
        <div className="flex flex-wrap items-end gap-2">
          <button type="submit" className={btnPrimary}>{t('filter.apply')}</button>
          {hasFilters && (
            <button type="button" className={btnSecondary} onClick={() => setSp(new URLSearchParams(), { replace: true })}>
              {t('filter.reset')}
            </button>
          )}
        </div>
      </form>

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-sm" aria-live="polite">
        <p>
          {list.data ? t('tenders.found', { n: fmtInt(total, t) }) : ' '}
          {list.data?.hidden_insufficient ? (
            <span className="text-muted-foreground"> · {t('tenders.hidden_insufficient', { n: fmtInt(list.data.hidden_insufficient, t) })}</span>
          ) : null}
        </p>
        <div className="flex flex-wrap items-center gap-3 text-[0.8125rem] text-muted-foreground">
          {list.isFetching && !list.isPending && <span>{t('state.updating')}</span>}
          <span className="inline-flex items-center gap-1.5">
            <span className="num rounded-md bg-[#0a3fd0]/10 px-1.5 py-0.5 text-[11px] font-semibold text-[#0a3fd0]">A1</span>
            {t('tenders.legend_during')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="num rounded-md bg-[#14b8ff]/15 px-1.5 py-0.5 text-[11px] font-semibold text-[#075985]">B3</span>
            {t('tenders.legend_after')}
          </span>
        </div>
      </div>

      {list.isPending && <Loading rows={10} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => list.refetch()} />}
      {list.data && list.data.items.length === 0 && (
        <Empty
          title={t('tenders.empty_title')}
          hint={hasFilters ? t('tenders.empty_hint_filters') : t('tenders.empty_hint')}
          action={hasFilters ? <button type="button" className={btnSecondary} onClick={() => setSp(new URLSearchParams())}>{t('filter.reset')}</button> : undefined}
        />
      )}
      {list.data && list.data.items.length > 0 && (
        <>
          <TenderTable rows={list.data.items} rankOffset={(page - 1) * PAGE} sort={sort} order={order} onSort={onSort} caption={t('tenders.title')} />
          {pages > 1 && (
            <nav aria-label={t('pager.label')} className="mt-4 flex items-center justify-between gap-2 text-sm">
              <button type="button" className={btnSecondary} disabled={page <= 1} onClick={() => update({ page: String(page - 1) }, true)}>
                {t('pager.prev')}
              </button>
              <span className="num">{t('pager.page', { page, pages })}</span>
              <button type="button" className={btnSecondary} disabled={page >= pages} onClick={() => update({ page: String(page + 1) }, true)}>
                {t('pager.next')}
              </button>
            </nav>
          )}
        </>
      )}
    </Page>
  )
}
