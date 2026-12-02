import { useEffect, useMemo, useRef, useState } from 'react'
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY } from 'd3-force'
import ForceGraph2D, { type ForceGraphMethods } from 'react-force-graph-2d'
import type { GroupGraph } from '@/api/types'
import { shortName } from '@/lib/format'
import { cssVar, useTheme } from '@/lib/theme'

interface Node {
  id: string
  name: string
  groups: string[]
  top: string
  size: number
  x?: number
  y?: number
}
interface Link {
  source: string | Node
  target: string | Node
  weight: number
  groups: string[]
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

function rgba(color: string, a: number) {
  const h = color.replace('#', '')
  if (h.length !== 6) return color
  const n = parseInt(h, 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`
}

/** Граф совместного участия: один акцент — выбранная группа синяя, остальное серое. */
export function GroupGraphView({
  graph,
  selected,
  onSelect,
  edgeTip,
  className,
}: {
  graph: GroupGraph
  selected: string | null
  onSelect: (groupId: string | null) => void
  edgeTip: (a: string, b: string, n: number) => string
  className?: string
}) {
  const { resolved } = useTheme()
  const [wrapRef, size] = useSize<HTMLDivElement>()
  const fgRef = useRef<ForceGraphMethods<Node, Link> | undefined>(undefined)
  const [hover, setHover] = useState<string | null>(null)

  const colors = useMemo(() => {
    void resolved // перечитываем переменные при смене темы
    return {
      primary: cssVar('--primary'),
      node: cssVar('--bar-strong'),
      faint: cssVar('--faint'),
      fg: cssVar('--foreground'),
      muted: cssVar('--muted-foreground'),
      card: cssVar('--card'),
    }
  }, [resolved])

  const data = useMemo(() => {
    const nodes: Node[] = graph.nodes.map((n, i) => {
      const a = (i / Math.max(1, graph.nodes.length)) * 2 * Math.PI
      return {
        id: n.id,
        name: n.name,
        groups: n.groups,
        top: n.top_group,
        size: Math.sqrt(Math.max(1, n.n_bids ?? 1)),
        x: Math.cos(a) * 120,
        y: Math.sin(a) * 120,
      }
    })
    const links: Link[] = graph.edges.map((e) => ({ ...e }))
    // Раскладка считается синхронно: детерминированно и без «дрожания» на демо.
    forceSimulation(nodes)
      .force('link', forceLink<Node, Link>(links.map((l) => ({ ...l })) as never).id((n) => n.id).distance(70).strength(0.5))
      .force('charge', forceManyBody().strength(-160).distanceMax(260))
      .force('x', forceX<Node>(0).strength(0.07))
      .force('y', forceY<Node>(0).strength(0.07))
      .force('collide', forceCollide<Node>((n) => n.size * 3 + 16))
      .stop()
      .tick(360)
    return { nodes, links }
  }, [graph])

  const maxW = Math.max(1, ...data.links.map((l) => l.weight))
  const byId = useMemo(() => new Map(data.nodes.map((n) => [n.id, n])), [data.nodes])
  const inSel = (n: Node) => !!selected && n.groups.includes(selected)
  const ends = (l: Link) => [typeof l.source === 'object' ? l.source.id : l.source, typeof l.target === 'object' ? l.target.id : l.target] as const

  const firstFit = useRef(true)
  useEffect(() => {
    if (!size.width) return
    const ms = firstFit.current ? 0 : 450
    const id = setTimeout(() => {
      firstFit.current = false
      const fg = fgRef.current
      if (!fg) return
      fg.zoomToFit(ms, 48)
    }, 60)
    return () => clearTimeout(id)
  }, [data, size.width, size.height])

  return (
    <div ref={wrapRef} className={className ?? 'relative h-[440px] w-full overflow-hidden rounded-lg bg-tile lg:h-[520px]'}>
      {size.width > 0 && (
        <ForceGraph2D<Node, Link>
          ref={fgRef}
          width={size.width}
          height={size.height}
          graphData={data}
          backgroundColor="rgba(0,0,0,0)"
          cooldownTicks={0}
          d3AlphaDecay={1}
          nodeRelSize={4}
          nodeLabel={(n) => `${n.name} (${n.id}) — ${n.groups.join(', ')}`}
          linkLabel={(l) => {
            const [a, b] = ends(l)
            return edgeTip(byId.get(a)?.name ?? a, byId.get(b)?.name ?? b, l.weight)
          }}
          linkWidth={(l) => 0.8 + (l.weight / maxW) * 6}
          linkColor={(l) => {
            const on = !!selected && l.groups.includes(selected)
            return on ? rgba(colors.primary, 0.75) : rgba(colors.muted, selected ? 0.22 : 0.38)
          }}
          onNodeHover={(n) => setHover(n?.id ?? null)}
          onNodeClick={(n) => onSelect(n.groups.includes(selected ?? '') ? selected : n.top)}
          onBackgroundClick={() => onSelect(null)}
          nodeCanvasObject={(n, ctx, scale) => {
            const r = n.size * 3 + 4
            const on = inSel(n)
            const isHover = n.id === hover
            ctx.beginPath()
            ctx.arc(n.x!, n.y!, r, 0, 2 * Math.PI)
            ctx.fillStyle = on ? colors.primary : colors.node
            ctx.fill()
            ctx.lineWidth = (isHover ? 3 : 2) / scale
            ctx.strokeStyle = isHover ? colors.fg : colors.card
            ctx.stroke()
            if (on || isHover || scale > 1.6) {
              const fs = Math.max(10, 11.5 / scale)
              const label = shortName(n.name)
              ctx.font = `${on || isHover ? 600 : 500} ${fs}px 'Onest Variable', system-ui, sans-serif`
              ctx.textAlign = 'center'
              ctx.textBaseline = 'top'
              ctx.lineWidth = 3.5 / scale
              ctx.strokeStyle = colors.card
              ctx.strokeText(label, n.x!, n.y! + r + 3 / scale)
              ctx.fillStyle = on || isHover ? colors.fg : colors.muted
              ctx.fillText(label, n.x!, n.y! + r + 3 / scale)
            }
          }}
          nodePointerAreaPaint={(n, color, ctx) => {
            ctx.fillStyle = color
            ctx.beginPath()
            ctx.arc(n.x!, n.y!, n.size * 3 + 8, 0, 2 * Math.PI)
            ctx.fill()
          }}
        />
      )}
    </div>
  )
}
