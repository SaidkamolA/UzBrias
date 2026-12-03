import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { AlertTriangle, Building2, ChevronDown, Network, Search, Trophy, type LucideIcon } from 'lucide-react'
import type { CompanyShort, Level } from '@/api/types'
import { useCompanyList, useMethodology } from '@/api/hooks'
import { PlainNote } from '@/components/app/plain'
import { Empty, ErrorState, HelpTip, LevelBadge, Loading, Page, PageHeader } from '@/components/app/kit'
import { btnSecondary, fieldCls } from '@/lib/ui'
import { useI18n } from '@/i18n'
import { fmtInt, fmtPct, fmtScore, shortName } from '@/lib/format'
import { levelSoftVar, levelVar } from '@/lib/risk'
import { cn } from '@/lib/utils'

const PAGE = 24
/** Запасные пороги, пока не пришла методика; настоящие — в bidrig/rules.py (/methodology). */
const FALLBACK: [Level, number][] = [['urgent', 60], ['high', 40], ['medium', 20], ['low', 0]]

type Filter = 'all' | 'attention' | 'groups' | 'nowins'
type Sort = 'score' | 'wins' | 'bids' | 'name'

function initials(name: string) {
  const w = name.split(/\s+/).filter(Boolean)
  return ((w[0]?.[0] ?? '') + (w[1]?.[0] ?? '')).toUpperCase() || '?'
}

export default function Companies() {
  const { t, dt } = useI18n()
  const list = useCompanyList()
  const meth = useMethodology()
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [sort, setSort] = useState<Sort>('score')
  const [limit, setLimit] = useState(PAGE)

  const thresholds = useMemo<[Level, number][]>(
    () => (meth.data?.scale.levels.length ? [...meth.data.scale.levels].sort((a, b) => b.min - a.min).map((l) => [l.id, l.min]) : FALLBACK),
    [meth.data],
  )
  const levelOf = (s: number | null | undefined): Level => thresholds.find(([, lo]) => (s ?? 0) >= lo)?.[0] ?? 'low'
  const attentionMin = thresholds.find(([id]) => id === 'medium')?.[1] ?? 20

  const all = useMemo(() => list.data?.items ?? [], [list.data])
  const kpi = useMemo(
    () => ({
      total: all.length,
      winners: all.filter((c) => (c.n_wins ?? 0) > 0).length,
      groups: all.filter((c) => (c.n_groups_positive ?? 0) > 0 || c.group_id).length,
      attention: all.filter((c) => (c.risk_score ?? 0) >= attentionMin).length,
    }),
    [all, attentionMin],
  )
  const rows = useMemo(() => {
    const s = q.trim().toLowerCase()
    const out = all.filter(
      (c) =>
        (!s || c.company_id.includes(s) || (c.name ?? '').toLowerCase().includes(s)) &&
        (filter === 'all' ||
          (filter === 'attention' && (c.risk_score ?? 0) >= attentionMin) ||
          (filter === 'groups' && ((c.n_groups_positive ?? 0) > 0 || !!c.group_id)) ||
          (filter === 'nowins' && (c.n_bids ?? 0) > 0 && !(c.n_wins ?? 0))),
    )
    const by: Record<Sort, (a: CompanyShort, b: CompanyShort) => number> = {
      score: (a, b) => (b.risk_score ?? -1) - (a.risk_score ?? -1),
      wins: (a, b) => (b.n_wins ?? 0) - (a.n_wins ?? 0) || (b.win_rate ?? 0) - (a.win_rate ?? 0),
      bids: (a, b) => (b.n_bids ?? 0) - (a.n_bids ?? 0),
      name: (a, b) => (a.name ?? a.company_id).localeCompare(b.name ?? b.company_id),
    }
    return [...out].sort(by[sort])
  }, [all, q, filter, sort, attentionMin])
  const view = rows.slice(0, limit)
  const reset = () => setLimit(PAGE)

  const filters: [Filter, string, number][] = [
    ['all', t('companies.filter_all'), kpi.total],
    ['attention', t('companies.filter_attention'), kpi.attention],
    ['groups', t('companies.filter_groups'), kpi.groups],
    ['nowins', t('companies.filter_nowins'), all.filter((c) => (c.n_bids ?? 0) > 0 && !(c.n_wins ?? 0)).length],
  ]

  return (
    <Page>
      <PageHeader icon={Building2} title={t('companies.title')} lead={t('companies.lead')} />
      <PlainNote>{t('plain.companies')}</PlainNote>

      {list.isPending && <Loading rows={10} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => list.refetch()} />}

      {list.data && (
        <>
          <ul className="grid grid-cols-2 gap-3 @4xl:grid-cols-4">
            <Kpi icon={Building2} label={t('companies.kpi_total')} value={fmtInt(kpi.total, t)} onClick={() => { setFilter('all'); reset() }} />
            <Kpi icon={Trophy} label={t('companies.kpi_winners')} value={fmtInt(kpi.winners, t)} onClick={() => { setFilter('all'); setSort('wins'); reset() }} />
            <Kpi icon={Network} label={t('companies.kpi_groups')} value={fmtInt(kpi.groups, t)} onClick={() => { setFilter('groups'); reset() }} />
            <Kpi icon={AlertTriangle} label={t('companies.kpi_attention')} value={fmtInt(kpi.attention, t)} accent onClick={() => { setFilter('attention'); setSort('score'); reset() }} />
          </ul>

          <div className="sheet mt-5 mb-4 flex flex-col gap-3 p-3 @3xl:flex-row @3xl:items-center">
            <label className="relative min-w-0 flex-1">
              <span className="sr-only">{t('companies.search')}</span>
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <input className={cn(fieldCls, 'pl-9')} value={q} placeholder={t('companies.search_ph')} onChange={(e) => { setQ(e.target.value); reset() }} />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <span className="text-muted-foreground">{t('companies.sort')}</span>
              <select className={cn(fieldCls, 'h-9 w-auto')} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                <option value="score">{t('companies.sort_score')}</option>
                <option value="wins">{t('companies.sort_wins')}</option>
                <option value="bids">{t('companies.sort_bids')}</option>
                <option value="name">{t('companies.sort_name')}</option>
              </select>
            </label>
          </div>
          <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label={t('companies.filter_label')}>
            {filters.map(([id, label, n]) => (
              <button
                key={id}
                type="button"
                aria-pressed={filter === id}
                onClick={() => { setFilter(id); reset() }}
                className={cn('inline-flex h-9 items-center gap-2 rounded-full border px-3.5 text-sm', filter === id ? 'border-primary bg-primary text-primary-foreground' : 'bg-paper hover:bg-subtle')}
              >
                {label}
                <span className={cn('num rounded-full px-1.5 text-xs', filter === id ? 'bg-white/20' : 'bg-subtle text-muted-foreground')}>{fmtInt(n, t)}</span>
              </button>
            ))}
            <span className="ml-auto inline-flex items-center gap-1 self-center text-sm text-muted-foreground" aria-live="polite">
              {t('companies.found', { n: fmtInt(rows.length, t) })}
              <HelpTip label={t('col.avg_score')} source={t('help.src_pipeline')}>{t('companies.avg_help')}</HelpTip>
            </span>
          </div>

          {rows.length === 0 && <Empty title={t('companies.empty')} hint={t('companies.empty_hint')} />}
          {view.length > 0 && (
            <ul className="grid gap-3 *:min-w-0 @2xl:grid-cols-2 @5xl:grid-cols-3">
              {view.map((c) => (
                <li key={c.company_id}>
                  <CompanyCard c={c} level={levelOf(c.risk_score)} region={dt(c.region) || t('common.no_data')} />
                </li>
              ))}
            </ul>
          )}
          {view.length < rows.length && (
            <div className="mt-4 text-center">
              <button type="button" onClick={() => setLimit((l) => l + PAGE)} className={btnSecondary}>
                <ChevronDown className="size-4" aria-hidden />
                {t('companies.show_more', { n: fmtInt(Math.min(PAGE, rows.length - view.length), t) })}
              </button>
            </div>
          )}
        </>
      )}
    </Page>
  )
}

function Kpi({ icon: Icon, label, value, accent, onClick }: { icon: LucideIcon; label: string; value: string; accent?: boolean; onClick: () => void }) {
  return (
    <li>
      <button
        type="button"
        onClick={onClick}
        className={cn('flex w-full items-center gap-3 rounded-2xl p-4 text-left shadow-sm transition-transform hover:-translate-y-0.5', accent ? 'text-white' : 'sheet')}
        style={accent ? { background: 'linear-gradient(135deg, #0b1f4d, #0a3fd0)' } : undefined}
      >
        <span className={cn('flex size-10 shrink-0 items-center justify-center rounded-xl', accent ? 'bg-white/15' : 'bg-accent text-primary')}>
          <Icon className="size-5" aria-hidden />
        </span>
        <span className="min-w-0">
          <span className="num block text-2xl leading-none font-bold">{value}</span>
          <span className={cn('mt-1 block text-[0.8125rem]', accent ? 'text-white/80' : 'text-muted-foreground')}>{label}</span>
        </span>
      </button>
    </li>
  )
}

function CompanyCard({ c, level, region }: { c: CompanyShort; level: Level; region: string }) {
  const { t } = useI18n()
  const name = shortName(c.name || c.company_id)
  const score = c.risk_score
  const inGroup = (c.n_groups_positive ?? 0) > 0 || !!c.group_id
  return (
    <Link
      to={`/companies/${c.company_id}`}
      className="sheet group flex h-full flex-col gap-3 p-4 transition-shadow hover:shadow-md focus-visible:shadow-md"
      style={{ borderTop: `3px solid ${levelVar[level]}` }}
    >
      <div className="flex items-start gap-3">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-xl text-sm font-bold" style={{ background: levelSoftVar[level], color: levelVar[level] }} aria-hidden>
          {initials(name)}
        </span>
        <div className="min-w-0 flex-1">
          <p className="line-clamp-2 leading-tight font-semibold text-foreground group-hover:text-primary">{name}</p>
          <p className="mt-0.5 truncate text-xs text-muted-foreground">
            <span className="num">{t('common.inn')} {c.company_id}</span> · {region}
          </p>
        </div>
        <LevelBadge level={level} className="shrink-0" />
      </div>

      <dl className="grid grid-cols-3 gap-2 rounded-lg bg-subtle px-3 py-2 text-center">
        <div>
          <dt className="text-[11px] text-muted-foreground">{t('col.bids')}</dt>
          <dd className="num font-semibold">{fmtInt(c.n_bids, t)}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-muted-foreground">{t('col.wins')}</dt>
          <dd className="num font-semibold">{fmtInt(c.n_wins, t)}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-muted-foreground">{t('col.win_rate')}</dt>
          <dd className="num font-semibold">{fmtPct(c.win_rate, t)}</dd>
        </div>
      </dl>

      <div>
        <div className="mb-1 flex items-baseline justify-between text-xs">
          <span className="text-muted-foreground">{t('col.avg_score')}</span>
          <span className="num text-sm font-bold" style={{ color: levelVar[level] }}>{fmtScore(score, t)}</span>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-subtle" aria-hidden>
          <div className="h-full rounded-full" style={{ width: `${Math.min(100, Math.max(2, score ?? 0))}%`, background: levelVar[level] }} />
        </div>
      </div>

      {inGroup && (
        <p className="mt-auto inline-flex items-center gap-1.5 self-start rounded-full bg-[#14b8ff]/15 px-2.5 py-1 text-xs font-semibold text-[#075985]">
          <Network className="size-3.5" aria-hidden />
          {c.group_id ? t('companies.in_group', { id: c.group_id }) : t('companies.in_groups')}
        </p>
      )}
    </Link>
  )
}

