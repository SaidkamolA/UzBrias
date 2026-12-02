import { useId, useMemo, useState, type CSSProperties, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

/* ------------------------------------------------------------------------------------------
 * Столбчатый график в стиле референсов: светло-серые столбцы со скруглёнными верхушками,
 * один выделенный (синий или синяя штриховка), над ним — плавающая карточка с подписью.
 * Наведение/фокус переносит выделение на другой столбец.
 * ---------------------------------------------------------------------------------------- */

export interface ColumnDatum {
  key: string
  label: ReactNode
  value: number
  /** Подпись в карточке-подсказке (по умолчанию — label) */
  title?: ReactNode
  rows?: { label: ReactNode; value: ReactNode; color?: string }[]
}

function niceMax(v: number) {
  if (v <= 0) return 1
  const mag = 10 ** Math.floor(Math.log10(v))
  const n = v / mag
  const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10
  return step * mag
}

export function ColumnChart({
  data,
  highlight,
  height = 260,
  format = (v) => String(v),
  hatch = false,
  ariaLabel,
  labelEvery = 1,
  className,
}: {
  data: ColumnDatum[]
  /** Ключ столбца, выделенного по умолчанию (иначе — максимальный) */
  highlight?: string
  height?: number
  format?: (v: number) => string
  hatch?: boolean
  ariaLabel: string
  /** Показывать подпись каждого n-го столбца */
  labelEvery?: number
  className?: string
}) {
  const max = niceMax(Math.max(0, ...data.map((d) => d.value)))
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max)
  const defaultKey = highlight ?? data.reduce((a, b) => (b.value > a.value ? b : a), data[0] ?? { key: '', value: 0 }).key
  const [active, setActive] = useState<string | null>(null)
  const current = active ?? defaultKey
  const idx = data.findIndex((d) => d.key === current)
  const cur = data[idx]
  const plotH = height - 28

  return (
    <div className={cn('relative flex w-full gap-3 select-none', className)} style={{ height }} role="group" aria-label={ariaLabel}>
      {/* ось Y */}
      <div className="relative w-9 shrink-0" style={{ height: plotH }} aria-hidden>
        {ticks.map((v) => (
          <span
            key={v}
            className="tabular absolute right-0 -translate-y-1/2 text-[0.6875rem] text-faint"
            style={{ top: `${(1 - v / max) * 100}%` }}
          >
            {format(v)}
          </span>
        ))}
      </div>
      <div className="relative min-w-0 flex-1">
        {/* сетка */}
        <div className="pointer-events-none absolute inset-x-0 top-0" style={{ height: plotH }} aria-hidden>
          {ticks.map((v) => (
            <div key={v} className="absolute inset-x-0 border-t border-dashed border-border" style={{ top: `${(1 - v / max) * 100}%` }} />
          ))}
        </div>
        <div className="relative flex h-full items-stretch gap-[min(1.2%,10px)]" onMouseLeave={() => setActive(null)}>
          {data.map((d, i) => {
            const h = d.value > 0 ? Math.max(3, (d.value / max) * plotH) : 0
            const on = d.key === current
            return (
              <div key={d.key} className="flex min-w-0 flex-1 flex-col items-center">
                <button
                  type="button"
                  className="group relative flex w-full flex-col justify-end rounded-[10px] outline-none focus-visible:ring-3 focus-visible:ring-ring/40"
                  style={{ height: plotH }}
                  onMouseEnter={() => setActive(d.key)}
                  onFocus={() => setActive(d.key)}
                  aria-label={`${typeof d.title === 'string' ? d.title : typeof d.label === 'string' ? d.label : d.key}: ${format(d.value)}`}
                >
                  <span
                    className={cn(
                      'mx-auto block w-full max-w-16 rounded-t-[10px] rounded-b-[4px] transition-colors',
                      on ? (hatch ? 'hatch-primary' : 'bg-primary') : 'bg-bar group-hover:bg-bar-strong',
                    )}
                    style={{ height: h }}
                  />
                  {on && d.value > 0 && (
                    <span className="absolute left-1/2 size-2.5 -translate-x-1/2 translate-y-1/2 rounded-full border-2 border-card bg-primary" style={{ bottom: h }} />
                  )}
                </button>
                <span
                  className={cn(
                    'mt-2 h-4 w-full truncate text-center text-[0.6875rem] leading-4',
                    on ? 'font-medium text-foreground' : 'text-faint',
                    i % labelEvery !== 0 && !on && 'invisible',
                  )}
                >
                  {d.label}
                </span>
              </div>
            )
          })}
        </div>
        {cur && (
          <FloatingCard
            leftPct={((idx + 0.5) / data.length) * 100}
            n={data.length}
            barH={cur.value > 0 ? Math.max(3, (cur.value / max) * plotH) : 0}
            plotH={plotH}
            title={cur.title ?? cur.label}
            rows={cur.rows ?? [{ label: '', value: format(cur.value) }]}
          />
        )}
      </div>
    </div>
  )
}

function FloatingCard({
  leftPct,
  n,
  barH,
  plotH,
  title,
  rows,
}: {
  leftPct: number
  n: number
  barH: number
  plotH: number
  title: ReactNode
  rows: { label: ReactNode; value: ReactNode; color?: string }[]
}) {
  // Над низким столбцом карточка висит сверху; у высокого — сбоку, чтобы не вылезать за график.
  const beside = barH > plotH * 0.55
  const half = `min(${50 / n}%, 32px)`
  const style: CSSProperties = beside
    ? leftPct >= 50
      ? { top: Math.max(0, plotH - barH), left: `calc(${leftPct}% - ${half} - 10px)`, transform: 'translateX(-100%)' }
      : { top: Math.max(0, plotH - barH), left: `calc(${leftPct}% + ${half} + 10px)` }
    : { bottom: 28 + barH + 14, left: `${leftPct}%`, transform: `translateX(${leftPct < 18 ? '0%' : leftPct > 82 ? '-100%' : '-50%'})` }
  return (
    <div
      className="pointer-events-none absolute z-10 min-w-36 rounded-2xl bg-popover px-3.5 py-2.5 text-xs text-popover-foreground shadow-[0_10px_30px_-8px_rgb(15_20_30/0.22),0_0_0_1px_var(--border)]"
      style={style}
      aria-hidden
    >
      <div className="mb-1.5 font-medium whitespace-nowrap">{title}</div>
      <div className="flex flex-col gap-1">
        {rows.map((r, i) => (
          <div key={i} className="flex items-center gap-2 whitespace-nowrap">
            {r.color && <span className="size-2 shrink-0 rounded-full" style={{ background: r.color }} />}
            {r.label && <span className="text-muted-foreground">{r.label}</span>}
            <span className="tabular ml-auto pl-3 font-semibold">{r.value}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------------------------------
 * Полукруглые индикаторы: сегментный (референс 1) и дуговой (референс 2).
 * ---------------------------------------------------------------------------------------- */

const polar = (cx: number, cy: number, r: number, deg: number) => {
  const a = (deg * Math.PI) / 180
  return { x: cx + r * Math.cos(a), y: cy - r * Math.sin(a) }
}

/** Сегменты по дуге: заполненные — синие со спадом насыщенности, остальные — серые. */
export function SegmentGauge({
  value,
  segments = 20,
  children,
  label,
  className,
}: {
  value: number
  segments?: number
  children?: ReactNode
  label: string
  className?: string
}) {
  const filled = Math.max(value > 0 ? 1 : 0, Math.round(Math.max(0, Math.min(1, value)) * segments))
  const W = 300
  const cx = W / 2
  const cy = 150
  const r1 = 96
  const r2 = 138
  return (
    <div className={cn('relative w-full', className)}>
      <svg viewBox={`0 0 ${W} 160`} className="w-full" role="img" aria-label={label}>
        {Array.from({ length: segments }, (_, i) => {
          const deg = 180 - (i + 0.5) * (180 / segments)
          const a = polar(cx, cy, r1, deg)
          const b = polar(cx, cy, r2, deg)
          const on = i < filled
          const opacity = on ? 1 - (i / Math.max(1, filled)) * 0.55 : 1
          return (
            <line
              key={i}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              strokeWidth={10}
              strokeLinecap="round"
              stroke={on ? 'var(--primary)' : 'var(--bar)'}
              strokeOpacity={opacity}
            />
          )
        })}
      </svg>
      <div className="absolute inset-x-0 bottom-0 flex flex-col items-center">{children}</div>
    </div>
  )
}

/** Тонкая дуга со скруглёнными концами. */
export function ArcGauge({
  value,
  children,
  label,
  className,
  stroke = 14,
}: {
  value: number
  children?: ReactNode
  label: string
  className?: string
  stroke?: number
}) {
  const v = Math.max(0, Math.min(1, value))
  const W = 300
  const cx = W / 2
  const cy = 150
  const r = 130
  const start = polar(cx, cy, r, 180)
  const end = polar(cx, cy, r, 0)
  const at = polar(cx, cy, r, 180 - v * 180)
  const bg = `M ${start.x} ${start.y} A ${r} ${r} 0 0 1 ${end.x} ${end.y}`
  const fg = `M ${start.x} ${start.y} A ${r} ${r} 0 0 1 ${at.x} ${at.y}`
  return (
    <div className={cn('relative w-full', className)}>
      <svg viewBox={`0 0 ${W} ${160}`} className="w-full overflow-visible" role="img" aria-label={label}>
        <path d={bg} fill="none" stroke="var(--bar)" strokeWidth={stroke} strokeLinecap="round" />
        {v > 0 && <path d={fg} fill="none" stroke="var(--primary)" strokeWidth={stroke} strokeLinecap="round" />}
        {v > 0 && <circle cx={at.x} cy={at.y} r={stroke / 2 + 3} fill="var(--card)" stroke="var(--primary)" strokeWidth={3} />}
      </svg>
      <div className="absolute inset-x-0 bottom-0 flex flex-col items-center">{children}</div>
    </div>
  )
}

/* ------------------------------------------------------------------------------------------
 * Радарная диаграмма (референс 3): концентрические кольца, выбранный профиль — синим,
 * сравнение — серым контуром.
 * ---------------------------------------------------------------------------------------- */

export interface RadarSeries {
  name: string
  values: number[]
  tone: 'primary' | 'muted'
}

export function RadarChart({
  axes,
  series,
  format = (v) => v.toFixed(2),
  className,
  label,
}: {
  axes: { key: string; label: string }[]
  series: RadarSeries[]
  format?: (v: number) => string
  className?: string
  label: string
}) {
  const uid = useId().replace(/:/g, '')
  const S = 360
  const c = S / 2
  const R = 124
  const n = axes.length
  const pt = (i: number, v: number) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / n
    return { x: c + Math.cos(a) * R * v, y: c + Math.sin(a) * R * v }
  }
  const main = series.find((s) => s.tone === 'primary')
  const polys = useMemo(
    () =>
      series.map((s) => ({
        ...s,
        d: s.values.map((v, i) => pt(i, Math.max(0.02, Math.min(1, v)))).map((p, i) => `${i ? 'L' : 'M'}${p.x},${p.y}`).join(' ') + 'Z',
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [series, n],
  )
  return (
    <svg viewBox={`-62 -4 ${S + 124} ${S + 8}`} className={cn('w-full', className)} role="img" aria-label={label}>
      <defs>
        <radialGradient id={`rg-${uid}`}>
          <stop offset="0%" stopColor="var(--tile)" />
          <stop offset="100%" stopColor="var(--card)" />
        </radialGradient>
      </defs>
      {[1, 0.75, 0.5, 0.25].map((f) => (
        <circle key={f} cx={c} cy={c} r={R * f} fill={f === 1 ? `url(#rg-${uid})` : 'none'} stroke="var(--border)" strokeWidth={1} />
      ))}
      {axes.map((_, i) => {
        const p = pt(i, 1)
        return <line key={i} x1={c} y1={c} x2={p.x} y2={p.y} stroke="var(--border)" strokeWidth={1} />
      })}
      {polys
        .filter((p) => p.tone === 'muted')
        .map((p) => (
          <path key={p.name} d={p.d} fill="none" stroke="var(--faint)" strokeWidth={1.5} strokeDasharray="4 4" />
        ))}
      {polys
        .filter((p) => p.tone === 'primary')
        .map((p) => (
          <g key={p.name}>
            <path d={p.d} fill="var(--primary)" fillOpacity={0.12} stroke="var(--primary)" strokeWidth={2} strokeLinejoin="round" />
            {p.values.map((v, i) => {
              const q = pt(i, Math.max(0.02, Math.min(1, v)))
              return (
                <circle key={i} cx={q.x} cy={q.y} r={4.5} fill="var(--card)" stroke="var(--primary)" strokeWidth={2}>
                  <title>{`${axes[i].label}: ${format(v)}`}</title>
                </circle>
              )
            })}
          </g>
        ))}
      {axes.map((a, i) => {
        const p = pt(i, 1.2)
        const anchor = Math.abs(p.x - c) < 8 ? 'middle' : p.x > c ? 'start' : 'end'
        return (
          <text key={a.key} x={p.x} y={p.y} textAnchor={anchor} dominantBaseline="middle" fontSize={12}>
            {wrap(a.label, 16).map((line, li) => (
              <tspan key={li} x={p.x} dy={li ? 14 : 0} fill="var(--muted-foreground)">
                {line}
              </tspan>
            ))}
            {main && (
              <tspan x={p.x} dy={15} fill="var(--foreground)" fontWeight={600} className="tabular">
                {format(main.values[i] ?? 0)}
              </tspan>
            )}
          </text>
        )
      })}
    </svg>
  )
}

function wrap(s: string, max: number) {
  if (s.length <= max) return [s]
  const words = s.split(' ')
  const lines: string[] = []
  let cur = ''
  for (const w of words) {
    if (cur && (cur + ' ' + w).length > max) {
      lines.push(cur)
      cur = w
    } else cur = cur ? `${cur} ${w}` : w
  }
  if (cur) lines.push(cur)
  return lines.slice(0, 2)
}

/** Горизонтальная полоса «вклад из возможного»: серый трек = вес, синяя заливка = вклад. */
export function WeightBar({ value, max, scaleMax, className }: { value: number; max: number; scaleMax: number; className?: string }) {
  const track = (max / scaleMax) * 100
  const fill = (Math.max(0, value) / scaleMax) * 100
  return (
    <div className={cn('relative h-2.5 w-full', className)} aria-hidden>
      <div className="absolute inset-y-0 left-0 rounded-full bg-bar" style={{ width: `${track}%` }} />
      {value > 0 && <div className="absolute inset-y-0 left-0 rounded-full bg-primary" style={{ width: `${Math.max(fill, 1.2)}%` }} />}
    </div>
  )
}

/** Легенда в HTML: цвет всегда с подписью. */
export function Legend({
  items,
  className,
}: {
  items: { label: ReactNode; color?: string; shape?: 'dot' | 'dash' | 'hatch' }[]
  className?: string
}) {
  return (
    <div className={cn('flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground', className)}>
      {items.map((it, i) => (
        <span key={i} className="inline-flex items-center gap-1.5">
          {it.shape === 'dash' ? (
            <span className="w-4 border-t-2 border-dashed" style={{ borderColor: it.color }} />
          ) : it.shape === 'hatch' ? (
            <span className="hatch-primary size-2.5 rounded-[3px]" />
          ) : (
            <span className="size-2.5 shrink-0 rounded-full" style={{ background: it.color }} />
          )}
          {it.label}
        </span>
      ))}
    </div>
  )
}
