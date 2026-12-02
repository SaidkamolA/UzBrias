import { type CSSProperties, useMemo, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Объёмная заливка: цвет переходит в более светлый оттенок того же цвета. */
const fill = (c: string, dir = 'to top') => `linear-gradient(${dir}, ${c}, color-mix(in oklab, ${c} 62%, white))`

/*
 * Графики UzBrias — простые HTML/SVG-компоненты без библиотек.
 * Правила: тонкие метки, сплошная светлая сетка, подписи текстом (не цветом),
 * подсказка при наведении и фокусе, значения всегда доступны и без наведения
 * (подписи, легенда или таблица рядом).
 */

/* ------------------------------------------------------------------------------------------
 * Вертикальные столбцы
 * ---------------------------------------------------------------------------------------- */

export interface ColumnDatum {
  key: string
  label: ReactNode
  value: number
  /** Цвет столбца (по умолчанию — акцент) */
  color?: string
  /** Заголовок подсказки (по умолчанию — label) */
  title?: ReactNode
  rows?: { label: ReactNode; value: ReactNode; color?: string }[]
}

/** Шаги оси: 4–5 «круглых» делений, для малых целых — без дробей. */
function axisTicks(maxValue: number) {
  if (maxValue <= 0) return { max: 1, ticks: [0, 1] }
  // шаг — «круглое» число (1, 2, 5 × 10ⁿ), не меньше 1: деления 0, 10, 20… а не 13, 25, 38
  const raw = maxValue / 4
  const mag = 10 ** Math.floor(Math.log10(raw))
  const r = raw / mag
  const step = Math.max(1, (r <= 1 ? 1 : r <= 2 ? 2 : r <= 5 ? 5 : 10) * mag)
  const n = Math.max(1, Math.ceil(maxValue / step))
  const max = n * step
  return { max, ticks: Array.from({ length: n + 1 }, (_, i) => i * step) }
}

const X_AXIS = 26

export function ColumnChart({
  data,
  height = 240,
  format = (v) => String(v),
  ariaLabel,
  labelEvery = 1,
  touching = false,
  className,
  footer,
}: {
  data: ColumnDatum[]
  /** @deprecated выделение больше не используется — все столбцы равноправны */
  highlight?: string
  height?: number
  format?: (v: number) => string
  /** @deprecated штриховка убрана */
  hatch?: boolean
  ariaLabel: string
  /** Показывать подпись каждого n-го столбца */
  labelEvery?: number
  /** Гистограмма: столбцы занимают всю ячейку, между ними — 2px */
  touching?: boolean
  className?: string
  /** Дополнительная полоса под осью X (например, зоны уровней) */
  footer?: ReactNode
}) {
  const { max, ticks } = axisTicks(Math.max(0, ...data.map((d) => d.value)))
  const [active, setActive] = useState<number | null>(null)
  const plotH = height - X_AXIS
  const cur = active !== null ? data[active] : undefined

  return (
    <div className={cn('flex w-full flex-col', className)}>
      <div className="relative flex w-full gap-2 select-none" style={{ height }} role="group" aria-label={ariaLabel}>
        {/* ось Y */}
        <div className="relative w-8 shrink-0" style={{ height: plotH }} aria-hidden>
          {ticks.map((v) => (
            <span key={v} className="tabular absolute right-0 -translate-y-1/2 text-[0.6875rem] text-faint" style={{ top: `${(1 - v / max) * 100}%` }}>
              {format(v)}
            </span>
          ))}
        </div>
        <div className="relative min-w-0 flex-1">
          {/* сетка: сплошные тонкие линии, нулевая — темнее */}
          <div className="pointer-events-none absolute inset-x-0 top-0" style={{ height: plotH }} aria-hidden>
            {ticks.map((v) => (
              <div key={v} className={cn('absolute inset-x-0 border-t', v === 0 ? 'border-bar-strong' : 'border-grid')} style={{ top: `${(1 - v / max) * 100}%` }} />
            ))}
          </div>
          <div className={cn('relative flex h-full items-stretch', touching ? 'gap-0.5' : 'gap-1')} onMouseLeave={() => setActive(null)}>
            {data.map((d, i) => {
              const h = d.value > 0 ? Math.max(2, (d.value / max) * plotH) : 0
              const on = active === i
              const dim = active !== null && !on
              return (
                <div key={d.key} className="flex min-w-0 flex-1 flex-col items-center">
                  <button
                    type="button"
                    className="relative flex w-full flex-col items-center justify-end rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
                    style={{ height: plotH }}
                    onMouseEnter={() => setActive(i)}
                    onFocus={() => setActive(i)}
                    onBlur={() => setActive(null)}
                    aria-label={`${typeof d.title === 'string' ? d.title : typeof d.label === 'string' ? d.label : d.key}: ${format(d.value)}`}
                  >
                    <span
                      className={cn('grow-y block rounded-t-[4px] transition-[opacity,filter]', touching ? 'w-full' : 'w-full max-w-6', dim && 'opacity-45', on && 'brightness-110')}
                      style={{ height: h, background: fill(d.color ?? 'var(--primary)'), '--i': i } as CSSProperties}
                    />
                  </button>
                  <span
                    className={cn(
                      'mt-1.5 h-4 w-full truncate text-center text-[0.6875rem] leading-4',
                      on ? 'font-medium text-foreground' : 'text-muted-foreground',
                      i % labelEvery !== 0 && !on && 'invisible',
                    )}
                    title={typeof d.title === 'string' ? d.title : undefined}
                  >
                    {d.label}
                  </span>
                </div>
              )
            })}
          </div>
          {cur && active !== null && (
            <ChartTooltip
              leftPct={((active + 0.5) / data.length) * 100}
              bottom={X_AXIS + (cur.value > 0 ? Math.max(2, (cur.value / max) * plotH) : 0) + 8}
              title={cur.title ?? cur.label}
              rows={cur.rows ?? [{ label: '', value: format(cur.value) }]}
            />
          )}
        </div>
      </div>
      {footer && <div className="pl-10">{footer}</div>}
    </div>
  )
}

function ChartTooltip({
  leftPct,
  bottom,
  title,
  rows,
}: {
  leftPct: number
  bottom: number
  title: ReactNode
  rows: { label: ReactNode; value: ReactNode; color?: string }[]
}) {
  const shift = leftPct < 20 ? '0%' : leftPct > 80 ? '-100%' : '-50%'
  return (
    <div
      className="pointer-events-none absolute z-10 min-w-32 rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-[0_4px_16px_-4px_rgb(16_24_40/0.16)]"
      style={{ left: `${leftPct}%`, bottom, transform: `translateX(${shift})` }}
      aria-hidden
    >
      <div className="mb-1 font-medium whitespace-nowrap">{title}</div>
      <div className="flex flex-col gap-0.5">
        {rows.map((r, i) => (
          <div key={i} className="flex items-center gap-2 whitespace-nowrap">
            {r.color && <span className="size-2 shrink-0 rounded-[2px]" style={{ background: r.color }} />}
            {r.label && <span className="text-muted-foreground">{r.label}</span>}
            <span className="tabular ml-auto pl-3 font-semibold">{r.value}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------------------------------
 * Горизонтальные полосы: подпись слева, значение справа.
 * С `total` — серый трек показывает целое, цветная заливка — часть (например «в очереди из оценённых»).
 * ---------------------------------------------------------------------------------------- */

export interface HBarDatum {
  key: string
  label: ReactNode
  value: number
  total?: number
  color?: string
  /** Текст справа (по умолчанию — format(value)) */
  valueLabel?: ReactNode
  /** Мелкая подпись под названием */
  note?: ReactNode
  title?: string
}

export function HBarChart({
  data,
  format = (v) => String(v),
  ariaLabel,
  scaleMax,
  className,
  labelWidth = '9.5rem',
}: {
  data: HBarDatum[]
  format?: (v: number) => string
  ariaLabel: string
  /** Масштаб шкалы; по умолчанию — максимум из total/value */
  scaleMax?: number
  className?: string
  labelWidth?: string
}) {
  const max = scaleMax ?? Math.max(1, ...data.map((d) => d.total ?? d.value))
  return (
    <ul className={cn('flex flex-col gap-2.5', className)} aria-label={ariaLabel}>
      {data.map((d, i) => (
        <li
          key={d.key}
          className="rise grid items-center gap-x-3 gap-y-1"
          style={{ gridTemplateColumns: `minmax(0, ${labelWidth}) minmax(0, 1fr) auto`, '--i': i } as CSSProperties}
          title={d.title}
        >
          <span className="flex min-w-0 flex-col">
            <span className="truncate text-[0.8125rem] leading-tight">{d.label}</span>
            {d.note && <span className="truncate text-[0.6875rem] leading-tight text-muted-foreground">{d.note}</span>}
          </span>
          <span className="relative h-3.5 w-full" aria-hidden>
            {d.total !== undefined && (
              <span className="grow-x absolute inset-y-0 left-0 rounded-r-full bg-bar" style={{ width: `${(d.total / max) * 100}%`, '--i': i } as CSSProperties} />
            )}
            {d.value > 0 && (
              <span
                className="grow-x shine absolute inset-y-0 left-0 rounded-r-full"
                style={{ width: `${Math.max(0.8, (d.value / max) * 100)}%`, background: fill(d.color ?? 'var(--primary)', 'to left'), '--i': i + 2 } as CSSProperties}
              />
            )}
          </span>
          <span className="tabular min-w-10 text-right text-[0.8125rem] font-medium whitespace-nowrap">{d.valueLabel ?? format(d.value)}</span>
        </li>
      ))}
    </ul>
  )
}

/* ------------------------------------------------------------------------------------------
 * Сегментированная полоса: одно целое, разбитое на части (доли уровней, охват).
 * ---------------------------------------------------------------------------------------- */

export interface SegmentPart {
  key: string
  label: ReactNode
  value: number
  color: string
  /** Цвет текста внутри сегмента */
  ink?: 'light' | 'dark'
}

export function SegmentBar({
  parts,
  format = (v) => String(v),
  formatShare = (s) => `${Math.round(s * 100)}%`,
  ariaLabel,
  thin = false,
  legend = true,
  className,
}: {
  parts: SegmentPart[]
  format?: (v: number) => string
  formatShare?: (share: number) => string
  ariaLabel: string
  /** Тонкая полоса 8px без подписей */
  thin?: boolean
  legend?: boolean
  className?: string
}) {
  const total = parts.reduce((a, p) => a + Math.max(0, p.value), 0)
  const visible = parts.filter((p) => p.value > 0)
  const summary = parts.map((p) => `${typeof p.label === 'string' ? p.label : p.key}: ${format(p.value)} (${formatShare(total ? p.value / total : 0)})`).join('; ')
  return (
    <div className={cn('flex flex-col gap-3', className)}>
      <div className={cn('reveal flex w-full gap-0.5', thin ? 'h-2' : 'h-7')} role="img" aria-label={`${ariaLabel}. ${summary}`}>
        {total === 0 && <span className="h-full w-full rounded-[4px] bg-bar" />}
        {visible.map((p) => {
          const share = p.value / total
          return (
            <span
              key={p.key}
              className={cn('shine flex h-full min-w-[3px] items-center overflow-hidden', thin ? 'rounded-full' : 'rounded-[4px] px-2')}
              style={{ width: `${share * 100}%`, background: fill(p.color, 'to left') }}
              title={`${typeof p.label === 'string' ? p.label : p.key}: ${format(p.value)} · ${formatShare(share)}`}
            >
              {!thin && share >= 0.09 && (
                <span className={cn('tabular text-xs font-semibold whitespace-nowrap', p.ink === 'dark' ? 'text-[#161a22]' : 'text-white')}>
                  {formatShare(share)}
                </span>
              )}
            </span>
          )
        })}
      </div>
      {legend && (
        <ul className="flex flex-col divide-y">
          {parts.map((p) => (
            <li key={p.key} className="flex items-center gap-2.5 py-2 text-[0.8125rem] first:pt-0 last:pb-0">
              <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: p.color }} aria-hidden />
              <span className="min-w-0 flex-1 truncate">{p.label}</span>
              <span className="tabular font-semibold">{format(p.value)}</span>
              <span className="tabular w-12 text-right text-muted-foreground">{formatShare(total ? p.value / total : 0)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------------------------------
 * Шкала балла 0..1 с зонами уровней и отметкой значения.
 * ---------------------------------------------------------------------------------------- */

export function ScoreScale({
  value,
  thresholds,
  labels,
  format = (v) => v.toFixed(2),
  className,
  ariaLabel,
}: {
  value: number
  thresholds: { medium: number; high: number }
  labels: { low: string; medium: string; high: string }
  format?: (v: number) => string
  className?: string
  ariaLabel: string
}) {
  const v = Math.max(0, Math.min(1, value))
  const zones = [
    { key: 'low', from: 0, to: thresholds.medium, color: 'var(--risk-low)', soft: 'var(--risk-low-soft)', label: labels.low },
    { key: 'medium', from: thresholds.medium, to: thresholds.high, color: 'var(--risk-medium)', soft: 'var(--risk-medium-soft)', label: labels.medium },
    { key: 'high', from: thresholds.high, to: 1, color: 'var(--risk-high)', soft: 'var(--risk-high-soft)', label: labels.high },
  ]
  return (
    <div className={cn('flex flex-col gap-1.5', className)} role="img" aria-label={`${ariaLabel}: ${format(v)}`}>
      <div className="relative h-7">
        <div className="absolute inset-x-0 top-2 flex h-3 gap-0.5">
          {zones.map((z) => (
            <span
              key={z.key}
              className="h-full first:rounded-l-[4px] last:rounded-r-[4px]"
              style={{ width: `${(z.to - z.from) * 100}%`, background: `color-mix(in oklab, ${z.color} 28%, var(--card))` }}
            />
          ))}
        </div>
        <span
          className="absolute top-0 h-7 w-[3px] -translate-x-1/2 rounded-full bg-foreground ring-2 ring-card"
          style={{ left: `${v * 100}%` }}
          aria-hidden
        />
      </div>
      <div className="relative h-4 text-[0.6875rem] text-muted-foreground" aria-hidden>
        <span className="tabular absolute left-0">0</span>
        <span className="tabular absolute -translate-x-1/2" style={{ left: `${thresholds.medium * 100}%` }}>{format(thresholds.medium)}</span>
        <span className="tabular absolute -translate-x-1/2" style={{ left: `${thresholds.high * 100}%` }}>{format(thresholds.high)}</span>
        <span className="tabular absolute right-0">1</span>
      </div>
      <div className="flex text-[0.6875rem] font-medium text-muted-foreground" aria-hidden>
        {zones.map((z) => (
          <span key={z.key} className="truncate text-center" style={{ width: `${(z.to - z.from) * 100}%` }}>
            {z.label}
          </span>
        ))}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------------------------------
 * Радарная диаграмма: выбранный профиль — акцентом, сравнение — серым пунктиром.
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
  const ring = (f: number) => axes.map((_, i) => pt(i, f)).map((p, i) => `${i ? 'L' : 'M'}${p.x},${p.y}`).join(' ') + 'Z'
  return (
    <svg viewBox={`-62 -4 ${S + 124} ${S + 8}`} className={cn('w-full', className)} role="img" aria-label={label}>
      {[1, 0.75, 0.5, 0.25].map((f) => (
        <path key={f} d={ring(f)} fill="none" stroke={f === 1 ? 'var(--bar-strong)' : 'var(--grid)'} strokeWidth={1} />
      ))}
      {axes.map((_, i) => {
        const p = pt(i, 1)
        return <line key={i} x1={c} y1={c} x2={p.x} y2={p.y} stroke="var(--grid)" strokeWidth={1} />
      })}
      {polys
        .filter((p) => p.tone === 'muted')
        .map((p) => (
          <path key={p.name} d={p.d} fill="none" stroke="var(--faint)" strokeWidth={1.5} strokeDasharray="4 3" />
        ))}
      {polys
        .filter((p) => p.tone === 'primary')
        .map((p) => (
          <g key={p.name}>
            <path d={p.d} fill="var(--primary)" fillOpacity={0.1} stroke="var(--primary)" strokeWidth={2} strokeLinejoin="round" />
            {p.values.map((v, i) => {
              const q = pt(i, Math.max(0.02, Math.min(1, v)))
              return (
                <circle key={i} cx={q.x} cy={q.y} r={4} fill="var(--primary)" stroke="var(--card)" strokeWidth={2}>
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

/** Полоса «вклад из возможного»: серый трек = вес, заливка = вклад. */
export function WeightBar({ value, max, scaleMax, className }: { value: number; max: number; scaleMax: number; className?: string }) {
  const track = (max / scaleMax) * 100
  const fill = (Math.max(0, value) / scaleMax) * 100
  return (
    <div className={cn('relative h-2 w-full', className)} aria-hidden>
      <div className="absolute inset-y-0 left-0 rounded-r-[3px] bg-bar" style={{ width: `${track}%` }} />
      {value > 0 && <div className="grow-x absolute inset-y-0 left-0 rounded-r-[3px] bg-primary" style={{ width: `${Math.max(fill, 1.2)}%` }} />}
    </div>
  )
}

/** Легенда: цвет всегда с подписью. */
export function Legend({
  items,
  className,
}: {
  items: { label: ReactNode; color?: string; shape?: 'dot' | 'dash' | 'hatch' | 'square' }[]
  className?: string
}) {
  return (
    <div className={cn('flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground', className)}>
      {items.map((it, i) => (
        <span key={i} className="inline-flex items-center gap-1.5">
          {it.shape === 'dash' ? (
            <span className="w-4 border-t-2 border-dashed" style={{ borderColor: it.color }} />
          ) : (
            <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: it.color ?? 'var(--primary)' }} />
          )}
          {it.label}
        </span>
      ))}
    </div>
  )
}
