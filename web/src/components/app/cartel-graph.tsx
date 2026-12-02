import { useEffect, useMemo, useRef, useState } from 'react'
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY } from 'd3-force'
import ForceGraph2D, { type ForceGraphMethods } from 'react-force-graph-2d'
import type { CartelGroup, Company } from '@/api/types'
import type { CoEdge } from '@/lib/cobid'
import { cssVar, useTheme } from '@/lib/theme'

export interface GraphNode {
  id: string
  name: string
  group: number
  groupId: string
  risk: number
  x?: number
  y?: number
}
interface GraphLink {
  source: string | GraphNode
  target: string | GraphNode
  n: number
  same: boolean
}

function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [size, setSize] = useState({ width: 0, height: 0 })
  useEffect(() => {
    if (!ref.current) return
    const ro = new ResizeObserver(([e]) => setSize({ width: e.contentRect.width, height: e.contentRect.height }))
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [])
  return [ref, size] as const
}

function withAlpha(hex: string, a: number) {
  const h = hex.replace('#', '')
  if (h.length !== 6) return hex
  const n = parseInt(h, 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`
}

/** Граф совместного участия: цвет — группа, толщина ребра — число совместных тендеров. */
export function CartelGraph({
  groups,
  companies,
  edges,
  selected,
  focused,
  onSelectNode,
  edgeTip,
}: {
  groups: CartelGroup[]
  companies: Map<string, Company>
  edges: CoEdge[]
  selected: string | null
  focused: string | null
  onSelectNode: (node: GraphNode | null) => void
  edgeTip: (a: string, b: string, n: number) => string
}) {
  const { resolved } = useTheme()
  const [wrapRef, size] = useSize<HTMLDivElement>()
  const fgRef = useRef<ForceGraphMethods<GraphNode, GraphLink> | undefined>(undefined)
  const [hover, setHover] = useState<string | null>(null)

  const colors = useMemo(() => {
    void resolved // перечитываем переменные при смене темы
    return {
      series: Array.from({ length: 8 }, (_, i) => cssVar(`--chart-${i + 1}`)),
      other: cssVar('--chart-other'),
      fg: cssVar('--foreground'),
      muted: cssVar('--muted-foreground'),
      card: cssVar('--card'),
      border: cssVar('--border'),
    }
  }, [resolved])
  const colorOf = (i: number) => (i < 8 ? colors.series[i] : colors.other)

  const data = useMemo(() => {
    const nodes: GraphNode[] = []
    const groupIdx = new Map<string, number>()
    groups.forEach((g, gi) =>
      g.members.forEach((m, j) => {
        groupIdx.set(m, gi)
        const c = companies.get(m)
        nodes.push({
          id: m,
          name: c?.name ?? g.member_names?.[j] ?? m,
          group: gi,
          groupId: g.group_id,
          risk: c?.risk_score ?? g.score ?? 0.5,
        })
      }),
    )
    const ids = new Set(nodes.map((n) => n.id))
    const links: GraphLink[] = edges
      .filter((e) => ids.has(e.a) && ids.has(e.b))
      .map((e) => ({ source: e.a, target: e.b, n: e.n, same: groupIdx.get(e.a) === groupIdx.get(e.b) }))
    // Раскладка считается синхронно: детерминированно и без «дрожания» на демо.
    // Межгрупповые связи в физике не участвуют — иначе все узлы стягиваются в один ком.
    const inner = links.filter((l) => l.same).map((l) => ({ ...l }))
    const centers = groups.map((_, gi) => {
      const a = (gi / Math.max(1, groups.length)) * 2 * Math.PI
      const r = 50 + groups.length * 13
      return { x: Math.cos(a) * r, y: Math.sin(a) * r }
    })
    nodes.forEach((n, i) => {
      const c = centers[n.group]
      n.x = c.x + Math.cos(i) * 10
      n.y = c.y + Math.sin(i) * 10
    })
    forceSimulation(nodes)
      .force('link', forceLink<GraphNode, GraphLink & { source: string | GraphNode; target: string | GraphNode }>(inner as never).id((n) => n.id).distance(48).strength(0.7))
      .force('charge', forceManyBody().strength(-120).distanceMax(160))
      .force('x', forceX<GraphNode>((n) => centers[n.group].x).strength(0.12))
      .force('y', forceY<GraphNode>((n) => centers[n.group].y).strength(0.12))
      .force('collide', forceCollide<GraphNode>((n) => Math.sqrt(2 + n.risk * 6) * 4 + 14))
      .stop()
      .tick(320)
    return { nodes, links }
  }, [groups, companies, edges])

  const maxN = Math.max(1, ...data.links.map((l) => l.n))
  // Межгрупповые рёбра показываем, только если они сопоставимы с внутригрупповыми
  // (не слабее медианы внутригрупповых) — иначе граф превращается в «шар».
  const crossMin = useMemo(() => {
    const inner = data.links.filter((l) => l.same).map((l) => l.n).sort((a, b) => a - b)
    return inner.length ? inner[Math.floor(inner.length / 2)] : 1
  }, [data.links])


  const endpoints = (l: GraphLink) => [
    typeof l.source === 'object' ? l.source.id : l.source,
    typeof l.target === 'object' ? l.target.id : l.target,
  ]
  const nodeById = useMemo(() => new Map(data.nodes.map((n) => [n.id, n])), [data.nodes])
  const selectedGroupIdx = groups.findIndex((g) => g.group_id === selected)

  // Выбранная группа — приближаем к её кластеру; без выбора — показываем весь граф.
  const firstFit = useRef(true)
  useEffect(() => {
    if (!size.width) return
    const ms = firstFit.current ? 0 : 500
    const id = setTimeout(() => {
      firstFit.current = false
      const fg = fgRef.current
      if (!fg) return
      if (selectedGroupIdx >= 0) fg.zoomToFit(ms, 90, (n: GraphNode) => n.group === selectedGroupIdx)
      else fg.zoomToFit(ms, 36)
    }, 60)
    return () => clearTimeout(id)
  }, [data, size.width, size.height, selectedGroupIdx])

  return (
    <div ref={wrapRef} className="relative h-[460px] w-full overflow-hidden rounded-md bg-muted/40 lg:h-[560px]">
      {size.width > 0 && (
        <ForceGraph2D<GraphNode, GraphLink>
          ref={fgRef}
          width={size.width}
          height={size.height}
          graphData={data}
          backgroundColor="rgba(0,0,0,0)"
          cooldownTicks={0}
          d3AlphaDecay={1}
          nodeRelSize={4}
          nodeVal={(n) => 2 + n.risk * 6}
          nodeLabel={(n) => `${n.name} (${n.id}) — ${n.groupId}`}
          linkLabel={(l) => {
            const [a, b] = endpoints(l)
            return edgeTip(nodeById.get(a as string)?.name ?? String(a), nodeById.get(b as string)?.name ?? String(b), l.n)
          }}
          linkVisibility={(l) => l.same || l.n >= crossMin}
          linkWidth={(l) => 0.6 + (l.n / maxN) * 7}
          linkColor={(l) => {
            const [a] = endpoints(l)
            const src = nodeById.get(a as string)
            const dim = selectedGroupIdx >= 0 && (!l.same || src?.group !== selectedGroupIdx)
            if (!l.same) return withAlpha(colors.muted, dim ? 0.12 : 0.3)
            return withAlpha(colorOf(src?.group ?? 99), dim ? 0.15 : 0.55)
          }}
          onNodeHover={(n) => setHover(n?.id ?? null)}
          onNodeClick={(n) => onSelectNode(n)}
          onBackgroundClick={() => onSelectNode(null)}
          nodeCanvasObject={(n, ctx, scale) => {
            const r = Math.sqrt(2 + n.risk * 6) * 4
            const dim = selectedGroupIdx >= 0 && n.group !== selectedGroupIdx
            const isFocus = n.id === focused || n.id === hover
            ctx.beginPath()
            ctx.arc(n.x!, n.y!, r, 0, 2 * Math.PI)
            ctx.fillStyle = dim ? withAlpha(colorOf(n.group), 0.3) : colorOf(n.group)
            ctx.fill()
            ctx.lineWidth = (isFocus ? 3 : 1.5) / scale
            ctx.strokeStyle = isFocus ? colors.fg : colors.card
            ctx.stroke()
            if (!dim && (scale > 1.4 || isFocus || n.group === selectedGroupIdx)) {
              const fs = 11 / scale
              ctx.font = `${isFocus ? 600 : 500} ${fs}px 'Onest Variable', system-ui, sans-serif`
              ctx.textAlign = 'center'
              ctx.textBaseline = 'top'
              ctx.lineWidth = 3 / scale
              ctx.strokeStyle = colors.card
              ctx.strokeText(n.id, n.x!, n.y! + r + 2 / scale)
              ctx.fillStyle = colors.fg
              ctx.fillText(n.id, n.x!, n.y! + r + 2 / scale)
            }
          }}
          nodePointerAreaPaint={(n, color, ctx) => {
            const r = Math.sqrt(2 + n.risk * 6) * 4 + 3
            ctx.fillStyle = color
            ctx.beginPath()
            ctx.arc(n.x!, n.y!, r, 0, 2 * Math.PI)
            ctx.fill()
          }}
        />
      )}
    </div>
  )
}
