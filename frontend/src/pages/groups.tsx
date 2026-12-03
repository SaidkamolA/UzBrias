import { lazy, Suspense, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ArrowLeftRight, ChevronDown, Crown, Network, Repeat, Search, Trophy, Users, type LucideIcon } from 'lucide-react'
import type { CartelGroup, RiskLevel } from '@/api/types'
import { useGroupGraph, useGroups } from '@/api/hooks'
import { PlainNote } from '@/components/app/plain'
import { Empty, ErrorState, HelpTip, LevelBadge, Loading, Page, PageHeader, Section } from '@/components/app/kit'
import { useI18n } from '@/i18n'
import { fmtInt, fmtScore, fmtUzs, shortName } from '@/lib/format'
import { btnSecondary, fieldCls } from '@/lib/ui'
import { asLevel, LEVELS } from '@/lib/risk'
import { cn } from '@/lib/utils'

const GroupGraphView = lazy(() => import('@/components/app/group-graph'))

/** Цвета участников группы — из логотипа: синий, голубой, тёмно-синий. Чужие победы — серые. */
const SIDE = ['#0a3fd0', '#14b8ff', '#0b1f4d']
const OTHER = '#cbd3df'
const PAGE = 12

type Pattern = 'rotation' | 'dominant'
type Member = { id: string; name: string; region?: string | null; wins: number; color: string }

interface View {
  g: CartelGroup
  members: Member[]
  n: number
  won: number
  others: number
  pattern: Pattern
  level: RiskLevel
}

function view(g: CartelGroup): View {
  const info = g.members_info ?? g.members.map((m, i) => ({ company_id: m, name: g.member_names?.[i] ?? m, region: null }))
  const lots = g.shared_tenders ?? []
  const members = info.map((m, i) => ({
    id: m.company_id,
    name: shortName(m.name),
    region: m.region,
    wins: lots.filter((s) => s.winner_id === m.company_id).length,
    color: SIDE[i % SIDE.length],
  }))
  const n = g.n_shared_tenders ?? lots.length
  const won = members.reduce((s, m) => s + m.wins, 0)
  const winners = members.filter((m) => m.wins > 0).length
  const levels = lots.map((s) => asLevel(s.risk_level))
  const level = LEVELS.find((l) => levels.includes(l)) ?? 'insufficient_data'
  return { g, members, n, won, others: Math.max(0, n - won), pattern: winners >= 2 ? 'rotation' : 'dominant', level }
}

function initials(name: string) {
  const w = name.split(/\s+/).filter(Boolean)
  return ((w[0]?.[0] ?? '') + (w[1]?.[0] ?? '')).toUpperCase() || '?'
}

export default function Groups() {
  const { t, dt } = useI18n()
  const [sp, setSp] = useSearchParams()
  const groups = useGroups()
  const graph = useGroupGraph()
  const selectedId = sp.get('g')
  const select = (id: string | null) => {
    const next = new URLSearchParams(sp)
    if (id) next.set('g', id)
    else next.delete('g')
    setSp(next, { replace: true })
  }

  const [q, setQ] = useState('')
  const [pattern, setPattern] = useState<'all' | Pattern>('all')
  const [sort, setSort] = useState<'strength' | 'lots'>('strength')
  const [limit, setLimit] = useState(PAGE)

  const all = useMemo(() => (groups.data ?? []).map(view), [groups.data])
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const out = all.filter(
      (v) =>
        (pattern === 'all' || v.pattern === pattern) &&
        (!needle || v.members.some((m) => m.id.includes(needle) || m.name.toLowerCase().includes(needle))),
    )
    if (sort === 'lots') out.sort((a, b) => b.n - a.n || (b.g.score ?? 0) - (a.g.score ?? 0))
    return out
  }, [all, q, pattern, sort])
  // выбранная группа всегда видна, даже если она дальше первой страницы
  const selIndex = shown.findIndex((v) => v.g.group_id === selectedId)
  const visible = shown.slice(0, Math.max(limit, selIndex + 1))

  const kpi = useMemo(() => {
    const firms = new Set(all.flatMap((v) => v.members.map((m) => m.id)))
    const lots = new Set(all.flatMap((v) => (v.g.shared_tenders ?? []).map((s) => s.tender_id)))
    return { groups: all.length, firms: firms.size, lots: lots.size, rotation: all.filter((v) => v.pattern === 'rotation').length }
  }, [all])

  return (
    <Page>
      <PageHeader icon={Network} title={t('groups.title')} lead={t('groups.lead')} />
      <PlainNote>{t('plain.groups')}</PlainNote>

      {groups.isPending && <Loading rows={10} />}
      {groups.isError && <ErrorState error={groups.error} onRetry={() => groups.refetch()} />}
      {groups.data && groups.data.length === 0 && <Empty title={t('groups.empty_title')} hint={t('groups.empty_hint')} />}

      {groups.data && groups.data.length > 0 && (
        <>
          <HowToRead />

          <ul className="mt-5 grid grid-cols-2 gap-3 @4xl:grid-cols-4">
            <Kpi icon={Users} label={t('groups.kpi_groups')} value={fmtInt(kpi.groups, t)} />
            <Kpi icon={Network} label={t('groups.kpi_firms')} value={fmtInt(kpi.firms, t)} />
            <Kpi icon={ArrowLeftRight} label={t('groups.kpi_lots')} value={fmtInt(kpi.lots, t)} />
            <Kpi icon={Repeat} label={t('groups.kpi_rotation')} value={fmtInt(kpi.rotation, t)} accent />
          </ul>

          <Section
            className="mt-8"
            title={t('groups.list_title', { n: fmtInt(shown.length, t) })}
            help={<HelpTip label={t('groups.strength')} source={t('help.src_groups')}>{t('groups.strength_help')}</HelpTip>}
          >
            <div className="sheet mb-4 flex flex-wrap items-center gap-3 p-3">
              <label className="relative min-w-[12rem] flex-1">
                <span className="sr-only">{t('groups.search_ph')}</span>
                <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
                <input className={cn(fieldCls, 'pl-9')} value={q} placeholder={t('groups.search_ph')} onChange={(e) => { setQ(e.target.value); setLimit(PAGE) }} />
              </label>
              <div className="flex overflow-hidden rounded-lg border" role="group" aria-label={t('groups.filter_label')}>
                {(['all', 'rotation', 'dominant'] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    aria-pressed={pattern === p}
                    onClick={() => { setPattern(p); setLimit(PAGE) }}
                    className={cn('h-9 px-3 text-sm whitespace-nowrap', pattern === p ? 'bg-primary text-primary-foreground' : 'bg-paper hover:bg-subtle')}
                  >
                    {t(p === 'all' ? 'groups.filter_all' : p === 'rotation' ? 'groups.filter_rotation' : 'groups.filter_dominant')}
                  </button>
                ))}
              </div>
              <label className="flex items-center gap-2 text-sm">
                <span className="text-muted-foreground">{t('groups.sort')}</span>
                <select className={cn(fieldCls, 'h-9 w-auto')} value={sort} onChange={(e) => setSort(e.target.value as 'strength' | 'lots')}>
                  <option value="strength">{t('groups.sort_strength')}</option>
                  <option value="lots">{t('groups.sort_lots')}</option>
                </select>
              </label>
            </div>

            {shown.length === 0 ? (
              <p className="sheet p-6 text-center text-muted-foreground">{t('groups.nothing')}</p>
            ) : (
              <div className="grid grid-flow-row-dense gap-4 *:min-w-0 @2xl:grid-cols-2 @6xl:grid-cols-3">
                {visible.map((v) => (
                  <GroupCard key={v.g.group_id} v={v} open={v.g.group_id === selectedId} onToggle={() => select(v.g.group_id === selectedId ? null : v.g.group_id)} dt={dt} />
                ))}
              </div>
            )}
            {visible.length < shown.length && (
              <div className="mt-4 text-center">
                <button type="button" onClick={() => setLimit((l) => l + PAGE)} className={btnSecondary}>
                  <ChevronDown className="size-4" aria-hidden />
                  {t('groups.show_more', { n: fmtInt(Math.min(PAGE, shown.length - visible.length), t) })}
                </button>
              </div>
            )}
          </Section>

          <Section className="mt-10" card title={t('groups.graph_title')} help={<HelpTip label={t('groups.graph_title')} source={t('help.src_groups')}>{t('groups.graph_help')}</HelpTip>}>
            {graph.isPending && <Loading rows={6} />}
            {graph.isError && <ErrorState error={graph.error} onRetry={() => graph.refetch()} />}
            {graph.data && (
              <Suspense fallback={<Loading rows={6} label={t('groups.graph_loading')} />}>
                <GroupGraphView
                  graph={graph.data}
                  selected={selectedId}
                  onSelect={select}
                  edgeTip={(a, b, n) => t('groups.edge_tip', { a, b, n })}
                  ariaLabel={t('groups.graph_aria', { nodes: graph.data.nodes.length, edges: graph.data.edges.length })}
                  className="w-full"
                />
              </Suspense>
            )}
            <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[0.8125rem] text-muted-foreground" aria-label={t('groups.legend')}>
              <li className="flex items-center gap-1.5"><span className="size-3 rounded-full border-2 border-[#0a3fd0] bg-white" aria-hidden />{t('groups.legend_other')}</li>
              <li className="flex items-center gap-1.5"><span className="flex size-4 items-center justify-center rounded-full bg-[#0b1f4d] text-[9px] font-bold text-white" aria-hidden>2</span>{t('groups.legend_hub')}</li>
              <li className="flex items-center gap-1.5"><span className="h-1 w-5 rounded-full bg-[#14b8ff]" aria-hidden /><span className="num flex size-4 items-center justify-center rounded-full border border-[#14b8ff] bg-white text-[9px] font-bold text-[#075985]" aria-hidden>4</span>{t('groups.legend_edge')}</li>
              <li className="flex items-center gap-1.5"><span className="size-3 rounded-full bg-[#0a3fd0]" aria-hidden />{t('groups.legend_selected')}</li>
            </ul>
          </Section>
        </>
      )}
    </Page>
  )
}

/* ------------------------------------------------------------------ как читать */

function HowToRead() {
  const { t } = useI18n()
  const steps: [LucideIcon, string, string][] = [
    [Users, t('groups.how_1_t'), t('groups.how_1')],
    [Trophy, t('groups.how_2_t'), t('groups.how_2')],
    [Repeat, t('groups.how_3_t'), t('groups.how_3')],
  ]
  return (
    <section aria-label={t('groups.how_title')} className="sheet overflow-hidden">
      <h2 className="border-b bg-subtle px-5 py-2.5 text-sm font-semibold">{t('groups.how_title')}</h2>
      <ol className="grid @3xl:grid-cols-3">
        {steps.map(([Icon, title, text], i) => (
          <li key={title} className="relative flex gap-3 border-b p-4 last:border-b-0 @3xl:border-r @3xl:border-b-0 @3xl:last:border-r-0">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl text-white shadow-sm" style={{ background: `linear-gradient(135deg, ${SIDE[0]}, ${SIDE[1]})` }}>
              <Icon className="size-5" aria-hidden />
            </span>
            <div>
              <p className="font-semibold"><span className="num mr-1 text-muted-foreground">{i + 1}.</span>{title}</p>
              <p className="mt-0.5 text-[0.8125rem] text-muted-foreground">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <PairDiagram />
    </section>
  )
}

/** Маленькая схема-пример: две фирмы, линия «общие лоты», полоса побед по очереди. */
function PairDiagram() {
  const { t } = useI18n()
  const seq = [0, 1, 0, 1, 1, 0, 1]
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-3 border-t bg-gradient-to-r from-[#0a3fd0]/5 to-[#14b8ff]/5 px-5 py-4" aria-hidden>
      <div className="flex items-center gap-2">
        <Avatar label="A" color={SIDE[0]} />
        <span className="h-0.5 w-10 rounded bg-gradient-to-r from-[#0a3fd0] to-[#14b8ff]" />
        <Avatar label="B" color={SIDE[1]} />
      </div>
      <div className="flex items-center gap-1">
        {seq.map((s, i) => (
          <span key={i} className="flex size-6 items-center justify-center rounded-md text-[10px] font-bold text-white" style={{ background: SIDE[s] }}>
            {s ? 'B' : 'A'}
          </span>
        ))}
      </div>
      <span className="text-[0.8125rem] text-muted-foreground">{t('groups.diagram')}</span>
    </div>
  )
}

function Avatar({ label, color, size = 'md' }: { label: string; color: string; size?: 'md' | 'lg' }) {
  return (
    <span
      className={cn('flex shrink-0 items-center justify-center rounded-full font-bold text-white ring-2 ring-white', size === 'lg' ? 'size-9 text-xs @sm:size-11 @sm:text-sm' : 'size-8 text-xs')}
      style={{ background: color }}
    >
      {label}
    </span>
  )
}

function Kpi({ icon: Icon, label, value, accent }: { icon: LucideIcon; label: string; value: string; accent?: boolean }) {
  return (
    <li className={cn('flex items-center gap-3 rounded-2xl p-4 shadow-sm', accent ? 'text-white' : 'sheet')} style={accent ? { background: `linear-gradient(135deg, ${SIDE[2]}, ${SIDE[0]})` } : undefined}>
      <span className={cn('flex size-10 items-center justify-center rounded-xl', accent ? 'bg-white/15' : 'bg-accent text-primary')}>
        <Icon className="size-5" aria-hidden />
      </span>
      <div className="min-w-0">
        <p className="num text-2xl leading-none font-bold">{value}</p>
        <p className={cn('mt-1 text-[0.8125rem]', accent ? 'text-white/80' : 'text-muted-foreground')}>{label}</p>
      </div>
    </li>
  )
}

/* ------------------------------------------------------------------ карточка группы */

function strengthKey(score: number | null) {
  const s = score ?? 0
  return s >= 0.9 ? 'groups.strength_very_strong' : s >= 0.75 ? 'groups.strength_strong' : 'groups.strength_notable'
}

function GroupCard({ v, open, onToggle, dt }: { v: View; open: boolean; onToggle: () => void; dt: (s: string) => string }) {
  const { t } = useI18n()
  const { g, members, n, won, others } = v
  const pct = Math.round((g.score ?? 0) * 100)
  return (
    <article
      id={`group-${g.group_id}`}
      className={cn('sheet @container flex flex-col overflow-hidden transition-shadow', open ? '@2xl:col-span-2 @6xl:col-span-3 ring-2 ring-primary/40' : 'hover:shadow-md')}
    >
      <button type="button" onClick={onToggle} aria-expanded={open} className="flex flex-1 flex-col gap-4 p-4 text-left">
        {/* шапка: тип связи и уровень */}
        <div className="flex flex-wrap items-center gap-2">
          <span className={cn('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold', v.pattern === 'rotation' ? 'bg-[#14b8ff]/15 text-[#075985]' : 'bg-[#0a3fd0]/10 text-[#0a3fd0]')}>
            {v.pattern === 'rotation' ? <Repeat className="size-3.5" aria-hidden /> : <Crown className="size-3.5" aria-hidden />}
            {t(v.pattern === 'rotation' ? 'groups.pattern_rotation' : 'groups.pattern_dominant')}
          </span>
          <span className="num ml-auto text-xs text-muted-foreground">{g.group_id}</span>
        </div>

        {/* две фирмы и связь между ними */}
        <div className="flex flex-col gap-2 @sm:flex-row @sm:items-center">
          <FirmChip m={members[0]} />
          <div className="flex items-center gap-2 pl-11 @sm:min-w-[4.5rem] @sm:flex-1 @sm:flex-col @sm:gap-0 @sm:px-1 @sm:pl-0">
            <span className="num text-lg leading-none font-bold">{fmtInt(n, t)}</span>
            <span className="h-1 w-6 rounded-full @sm:my-1 @sm:w-full" style={{ background: `linear-gradient(90deg, ${members[0]?.color}, ${members[1]?.color ?? members[0]?.color})` }} aria-hidden />
            <span className="text-[11px] leading-tight text-muted-foreground @sm:text-center">{t('groups.shared_short')}</span>
          </div>
          <FirmChip m={members[1]} right />
        </div>
        {members[2] && <FirmChip m={members[2]} />}

        {/* счёт побед */}
        <div>
          <p className="mb-1.5 flex items-baseline justify-between gap-2 text-[0.8125rem]">
            <span className="font-medium">{t('groups.score_title')}</span>
            <span className="num text-muted-foreground">{t('groups.won_by_pair', { won: fmtInt(won, t), n: fmtInt(n, t) })}</span>
          </p>
          <div className="flex h-3 overflow-hidden rounded-full bg-subtle" role="img" aria-label={members.map((m) => `${m.name}: ${m.wins}`).join(', ') + `, ${t('groups.others')}: ${others}`}>
            {members.map((m) => m.wins > 0 && <span key={m.id} style={{ width: `${(m.wins / Math.max(1, n)) * 100}%`, background: m.color }} />)}
            {others > 0 && <span style={{ width: `${(others / Math.max(1, n)) * 100}%`, background: OTHER }} />}
          </div>
          <ul className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
            {members.map((m) => (
              <li key={m.id} className="flex items-center gap-1">
                <span className="size-2 rounded-full" style={{ background: m.color }} aria-hidden />
                <span className="max-w-[9rem] truncate">{m.name}</span>
                <span className="num font-semibold text-foreground">{m.wins}</span>
              </li>
            ))}
            {others > 0 && (
              <li className="flex items-center gap-1">
                <span className="size-2 rounded-full" style={{ background: OTHER }} aria-hidden />
                {t('groups.others')} <span className="num font-semibold text-foreground">{others}</span>
              </li>
            )}
          </ul>
        </div>

        {/* сила связи и уровень */}
        <div className="mt-auto flex flex-wrap items-center gap-3 border-t pt-3">
          <Meter pct={pct} />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold">{t(strengthKey(g.score))}</p>
            <p className="text-xs text-muted-foreground">{t('groups.strength')}: <span className="num">{pct}%</span></p>
          </div>
          <div className="text-right">
            <LevelBadge level={v.level} />
            <p className="mt-0.5 text-[11px] text-muted-foreground">{t('groups.max_level')}</p>
          </div>
          <ChevronDown className={cn('size-4 text-muted-foreground transition-transform', open && 'rotate-180')} aria-hidden />
        </div>
      </button>
      {open && <GroupDetail v={v} dt={dt} />}
    </article>
  )
}

function FirmChip({ m, right }: { m?: Member; right?: boolean }) {
  const { t } = useI18n()
  if (!m) return null
  return (
    <div className={cn('flex min-w-0 flex-1 items-center gap-2', right && '@sm:flex-row-reverse @sm:text-right')}>
      <Avatar label={initials(m.name)} color={m.color} size="lg" />
      <div className="min-w-0">
        <p className="line-clamp-2 text-[0.8125rem] leading-tight font-semibold">{m.name}</p>
        <p className="num mt-0.5 text-[11px] whitespace-nowrap text-muted-foreground">{t('groups.wins_n', { n: m.wins })}</p>
      </div>
    </div>
  )
}

/** Кольцо 0–100 %: доля общих лотов, выигранных группой. */
function Meter({ pct }: { pct: number }) {
  const r = 18
  const c = 2 * Math.PI * r
  return (
    <svg viewBox="0 0 44 44" className="size-11 shrink-0 -rotate-90" aria-hidden>
      <circle cx="22" cy="22" r={r} fill="none" stroke="var(--rule)" strokeWidth="5" />
      <circle cx="22" cy="22" r={r} fill="none" stroke="url(#grp-meter)" strokeWidth="5" strokeLinecap="round" strokeDasharray={`${(pct / 100) * c} ${c}`} />
      <defs>
        <linearGradient id="grp-meter" x1="0" x2="1">
          <stop offset="0" stopColor={SIDE[0]} />
          <stop offset="1" stopColor={SIDE[1]} />
        </linearGradient>
      </defs>
      <text x="22" y="22" transform="rotate(90 22 22)" textAnchor="middle" dominantBaseline="central" className="num fill-foreground text-[10px] font-bold" letterSpacing="-0.04em">
        {pct}
      </text>
    </svg>
  )
}

/* ------------------------------------------------------------------ раскрытая группа */

function GroupDetail({ v, dt }: { v: View; dt: (s: string) => string }) {
  const { t } = useI18n()
  const color = new Map(v.members.map((m) => [m.id, m.color]))
  const lots = [...(v.g.shared_tenders ?? [])].sort((a, b) => a.tender_id.localeCompare(b.tender_id))
  const label = (id?: string | null) => v.members.find((m) => m.id === id)?.name
  return (
    <div className="border-t bg-subtle/60 p-4 @2xl:p-5">
      <div className="grid gap-6 @4xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div>
          <h3 className="mb-2 text-sm font-semibold">{t('groups.timeline')}</h3>
          <ol className="flex flex-wrap gap-1.5">
            {lots.map((s, i) => (
              <li key={s.tender_id}>
                <Link
                  to={`/tenders/${s.tender_id}`}
                  title={`${s.tender_id}: ${label(s.winner_id) ?? s.winner_name ?? t('groups.others')}`}
                  className="flex size-9 items-center justify-center rounded-lg text-[11px] font-bold text-white shadow-sm transition-transform hover:-translate-y-0.5"
                  style={{ background: color.get(s.winner_id ?? '') ?? OTHER, color: color.has(s.winner_id ?? '') ? '#fff' : 'var(--foreground)' }}
                >
                  {i + 1}
                </Link>
              </li>
            ))}
          </ol>
          <p className="mt-2 text-xs text-muted-foreground">{t('groups.timeline_hint')}</p>

          <h3 className="mt-5 mb-2 text-sm font-semibold">{t('col.members')}</h3>
          <ul className="flex flex-col gap-2">
            {v.members.map((m) => (
              <li key={m.id} className="flex items-center gap-2.5 rounded-lg border bg-paper p-2.5">
                <Avatar label={initials(m.name)} color={m.color} />
                <div className="min-w-0 flex-1">
                  <Link to={`/companies/${m.id}`} className="font-medium text-primary underline-offset-2 hover:underline">{m.name}</Link>
                  <p className="text-xs text-muted-foreground">
                    <span className="num">{t('common.inn')} {m.id}</span>
                    {m.region && <> · {dt(m.region)}</>}
                  </p>
                </div>
                <span className="num text-sm font-semibold">{t('groups.wins_n', { n: m.wins })}</span>
              </li>
            ))}
          </ul>

          <h3 className="mt-5 mb-2 text-sm font-semibold">{t('groups.evidence')}</h3>
          <ul className="list-disc pl-5 text-sm">
            <li>{t('groups.why_met', { n: fmtInt(v.n, t), won: fmtInt(v.won, t) })}</li>
            <li>{t(v.pattern === 'rotation' ? 'groups.why_rotation' : 'groups.why_dominant')}</li>
          </ul>
        </div>

        <div className="overflow-hidden rounded-xl border bg-paper">
          <table className="data-table">
            <caption className="px-3 py-2 text-left text-sm font-semibold">{t('groups.shared_lots', { n: lots.length })}</caption>
            <thead>
              <tr>
                <th>{t('col.lot')}</th>
                <th>{t('col.winner')}</th>
                <th className="r">{t('col.start_price')}</th>
                <th>{t('col.score')}</th>
              </tr>
            </thead>
            <tbody>
              {lots.map((s) => (
                <tr key={s.tender_id}>
                  <td className="max-w-[240px]">
                    <Link to={`/tenders/${s.tender_id}`} className="text-primary underline-offset-2 hover:underline">{s.tender_id}</Link>
                    <div className="line-clamp-1 text-[0.8125rem] text-muted-foreground">{dt(s.title ?? '')}</div>
                  </td>
                  <td className="text-[0.8125rem]">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="size-2 shrink-0 rounded-full" style={{ background: color.get(s.winner_id ?? '') ?? OTHER }} aria-hidden />
                      {label(s.winner_id) ?? (s.winner_name ? shortName(s.winner_name) : t('common.no_data'))}
                    </span>
                  </td>
                  <td className="r num whitespace-nowrap">{fmtUzs(s.starting_price_uzs, t)}</td>
                  <td className="whitespace-nowrap">
                    <span className="num mr-2 font-semibold">{fmtScore(s.risk_score, t)}</span>
                    <LevelBadge level={asLevel(s.risk_level)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
