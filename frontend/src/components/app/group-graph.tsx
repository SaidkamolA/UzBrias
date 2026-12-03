import { useEffect, useMemo, useRef, useState } from 'react'
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY } from 'd3-force'
import type { GroupGraph } from '@/api/types'
import { shortName } from '@/lib/format'
import { btnSecondary } from '@/lib/ui'
import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n'

/**
 * Карта групп: рисуем только связи групп (без фона совместных заявок, который превращался в «клубок»).
 * Связанные группами фирмы образуют кластеры; каждый кластер — своя карточка, раскладка детерминированная.
 */

interface N {
  id: string
  name: string
  bids: number
  nGroups: number
  x: number
  y: number
}
interface E {
  a: string
  b: string
  weight: number
  group: string
}
interface Cluster {
  nodes: N[]
  edges: E[]
  w: number
  h: number
  x: number
  y: number
}

const BLUE = '#0a3fd0'
const SKY = '#14b8ff'
const NAVY = '#0b1f4d'
const GAP = 14
const HEAD = 26

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [w, setW] = useState(0)
  useEffect(() => {
    if (!ref.current) return
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e.contentRect.width)))
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [])
  return [ref, w] as const
}

const radius = (n: N) => 9 + Math.min(9, Math.sqrt(n.bids) * 1.2)

function buildClusters(graph: GroupGraph): Omit<Cluster, 'x' | 'y'>[] {
  const info = new Map(graph.nodes.map((n) => [n.id, n]))
  const edges: E[] = graph.edges.filter((e) => e.groups.length).map((e) => ({ a: e.source, b: e.target, weight: e.weight, group: e.groups[0] }))
  // добавляем группы, у которых ребро не пришло (на всякий случай)
  const seen = new Set(edges.map((e) => e.group))
  for (const g of graph.groups) {
    if (seen.has(g.group_id) || g.members.length < 2) continue
    for (let i = 1; i < g.members.length; i++) edges.push({ a: g.members[0], b: g.members[i], weight: g.n_shared_tenders ?? 1, group: g.group_id })
  }
  // компоненты связности
  const parent = new Map<string, string>()
  const find = (x: string): string => {
    const p = parent.get(x) ?? x
    if (p === x) return x
    const r = find(p)
    parent.set(x, r)
    return r
  }
  for (const e of edges) parent.set(find(e.a), find(e.b))
  const comps = new Map<string, { ids: Set<string>; edges: E[] }>()
  for (const e of edges) {
    const r = find(e.a)
    if (!comps.has(r)) comps.set(r, { ids: new Set(), edges: [] })
    const c = comps.get(r)!
    c.ids.add(e.a)
    c.ids.add(e.b)
    c.edges.push(e)
  }
  const out = [...comps.values()].map(({ ids, edges }) => {
    const list = [...ids].sort()
    const nodes: N[] = list.map((id, i) => {
      const n = info.get(id)
      const a = (i / list.length) * 2 * Math.PI
      return { id, name: n?.name ?? id, bids: n?.n_bids ?? 1, nGroups: n?.groups.length ?? 1, x: Math.cos(a) * 40, y: Math.sin(a) * 40 }
    })
    if (nodes.length === 2) {
      nodes[0].x = -82
      nodes[0].y = 0
      nodes[1].x = 82
      nodes[1].y = 0
    } else {
      forceSimulation(nodes)
        .force('link', forceLink<N, { source: string; target: string }>(edges.map((e) => ({ source: e.a, target: e.b }))).id((n) => n.id).distance(105).strength(0.9))
        .force('charge', forceManyBody().strength(-500))
        .force('x', forceX(0).strength(0.08))
        .force('y', forceY(0).strength(0.12))
        .force('collide', forceCollide<N>(56))
        .stop()
        .tick(300)
    }
    const xs = nodes.map((n) => n.x)
    const ys = nodes.map((n) => n.y)
    const minX = Math.min(...xs) - 74
    const minY = Math.min(...ys) - 24 - HEAD
    for (const n of nodes) {
      n.x -= minX
      n.y -= minY
    }
    return { nodes, edges, w: Math.max(...xs) + 74 - minX, h: Math.max(...ys) + 38 - minY }
  })
  // крупные кластеры первыми, затем по силе связей
  return out.sort((p, q) => q.nodes.length - p.nodes.length || q.edges.reduce((s, e) => s + e.weight, 0) - p.edges.reduce((s, e) => s + e.weight, 0))
}

/** Полочная укладка карточек кластеров в ширину контейнера. */
function pack(clusters: Omit<Cluster, 'x' | 'y'>[], width: number) {
  let x = 0
  let y = 0
  let row = 0
  const placed: Cluster[] = []
  for (const c of clusters) {
    const s = Math.min(1, (width - 2) / c.w)
    const w = c.w * s
    const h = c.h * s
    if (x > 0 && x + w > width) {
      x = 0
      y += row + GAP
      row = 0
    }
    placed.push({ ...c, w, h, x, y, nodes: c.nodes.map((n) => ({ ...n, x: n.x * s, y: (n.y - HEAD) * s + HEAD })) })
    x += w + GAP
    row = Math.max(row, h)
  }
  return { placed, height: y + row }
}

export default function GroupGraphView({
  graph,
  selected,
  onSelect,
  edgeTip,
  ariaLabel,
  className,
}: {
  graph: GroupGraph
  selected: string | null
  onSelect: (groupId: string | null) => void
  edgeTip: (a: string, b: string, n: number) => string
  ariaLabel: string
  className?: string
}) {
  const { t } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<string | null>(null)
  const clusters = useMemo(() => buildClusters(graph), [graph])
  const [all, setAll] = useState(false)
  const narrow = width > 0 && width < 640
  const shown = narrow && !all ? clusters.slice(0, 6) : clusters
  const { placed, height } = useMemo(() => pack(shown, Math.max(240, width)), [shown, width])
  const maxW = Math.max(1, ...clusters.flatMap((c) => c.edges.map((e) => e.weight)))
  const active = hover ?? selected
  const topGroup = useMemo(() => new Map(graph.nodes.map((n) => [n.id, n.top_group])), [graph])

  return (
    <div ref={ref} className={className ?? 'w-full'}>
      {width > 0 && (
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel} className="block select-none" onClick={() => onSelect(null)}>
          {placed.map((c, ci) => {
            const on = !!active && c.edges.some((e) => e.group === active)
            const byId = new Map(c.nodes.map((n) => [n.id, n]))
            const lots = c.edges.reduce((s, e) => s + e.weight, 0)
            return (
              <g key={ci} transform={`translate(${c.x} ${c.y})`}>
                <rect width={c.w} height={c.h} rx={14} fill={on ? '#eef3ff' : '#f7f9fc'} stroke={on ? BLUE : '#e2e8f0'} strokeWidth={on ? 1.5 : 1} />
                <text x={12} y={18} className="fill-muted-foreground text-[11px] font-medium">
                  {t('groups.cluster', { n: c.nodes.length, m: c.edges.length, lots })}
                </text>
                {c.edges.map((e) => {
                  const a = byId.get(e.a)!
                  const b = byId.get(e.b)!
                  const hi = active === e.group
                  const dim = !!active && !hi
                  const mx = (a.x + b.x) / 2
                  const my = (a.y + b.y) / 2
                  return (
                    <g
                      key={e.group + e.a + e.b}
                      className="cursor-pointer"
                      opacity={dim ? 0.35 : 1}
                      onMouseEnter={() => setHover(e.group)}
                      onMouseLeave={() => setHover(null)}
                      onClick={(ev) => {
                        ev.stopPropagation()
                        onSelect(selected === e.group ? null : e.group)
                      }}
                    >
                      <title>{`${e.group} — ${edgeTip(a.name, b.name, e.weight)}`}</title>
                      <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="transparent" strokeWidth={16} />
                      <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={hi ? BLUE : SKY} strokeOpacity={hi ? 1 : 0.7} strokeWidth={2 + (e.weight / maxW) * 6} strokeLinecap="round" />
                      <circle cx={mx} cy={my} r={10} fill="#fff" stroke={hi ? BLUE : SKY} strokeWidth={1.5} />
                      <text x={mx} y={my} textAnchor="middle" dominantBaseline="central" className="num text-[10px] font-bold" fill={hi ? BLUE : '#075985'}>
                        {e.weight}
                      </text>
                    </g>
                  )
                })}
                {c.nodes.map((n) => {
                  const r = radius(n)
                  const hub = n.nGroups > 1
                  const inActive = !!active && c.edges.some((e) => e.group === active && (e.a === n.id || e.b === n.id))
                  const dim = !!active && !inActive
                  const label = shortName(n.name)
                  return (
                    <g
                      key={n.id}
                      className="cursor-pointer"
                      opacity={dim ? 0.45 : 1}
                      onClick={(ev) => {
                        ev.stopPropagation()
                        const own = c.edges.filter((e) => e.a === n.id || e.b === n.id).map((e) => e.group)
                        onSelect(selected && own.includes(selected) ? null : own.includes(topGroup.get(n.id) ?? '') ? topGroup.get(n.id)! : own[0])
                      }}
                    >
                      <title>{`${n.name} (${n.id})`}</title>
                      <circle cx={n.x} cy={n.y} r={r} fill={inActive ? BLUE : hub ? NAVY : '#fff'} stroke={inActive || hub ? '#fff' : BLUE} strokeWidth={2} />
                      {hub && (
                        <text x={n.x} y={n.y} textAnchor="middle" dominantBaseline="central" className="num text-[10px] font-bold" fill="#fff">
                          {n.nGroups}
                        </text>
                      )}
                      <text x={n.x} y={n.y + r + 12} textAnchor="middle" className="text-[11px] font-semibold" fill={inActive ? BLUE : '#1e293b'} stroke="#f7f9fc" strokeWidth={3} paintOrder="stroke">
                        {label.length > 19 ? `${label.slice(0, 18)}…` : label}
                      </text>
                    </g>
                  )
                })}
              </g>
            )
          })}
        </svg>
      )}
      {shown.length < clusters.length && (
        <button type="button" onClick={() => setAll(true)} className={cn(btnSecondary, 'mt-3 w-full')}>
          {t('groups.map_all', { n: clusters.length })}
        </button>
      )}
    </div>
  )
}
