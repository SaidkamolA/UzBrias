import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Общие настройки осей Recharts: приглушённые, тонкие, без лишних линий. */
export const axisProps = {
  stroke: 'var(--border)',
  tick: { fill: 'var(--muted-foreground)', fontSize: 11 },
  tickLine: false,
  axisLine: false,
} as const

export const gridProps = {
  stroke: 'var(--grid)',
  strokeDasharray: '0',
  vertical: false,
} as const

export interface TipRow {
  label: ReactNode
  value: ReactNode
  color?: string
  shape?: 'dot' | 'line' | 'square'
}

/** Карточка всплывающей подсказки (используется как content у Recharts Tooltip). */
export function TipCard({ title, rows, className }: { title?: ReactNode; rows: TipRow[]; className?: string }) {
  return (
    <div
      className={cn(
        'min-w-40 rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md',
        className,
      )}
    >
      {title && <div className="mb-1.5 font-medium">{title}</div>}
      <div className="flex flex-col gap-1">
        {rows.map((r, i) => (
          <div key={i} className="flex items-center gap-2">
            {r.color && (
              <span
                className={cn(
                  'shrink-0',
                  r.shape === 'line' ? 'h-0.5 w-3' : r.shape === 'square' ? 'size-2.5 rounded-[2px]' : 'size-2 rounded-full',
                )}
                style={{ background: r.color }}
              />
            )}
            <span className="text-muted-foreground">{r.label}</span>
            <span className="tabular ml-auto pl-3 font-medium">{r.value}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

/** Легенда в HTML: цвет всегда сопровождается подписью. */
export function Legend({ items, className }: { items: { label: ReactNode; color: string; shape?: 'dot' | 'line' | 'square' | 'dash' }[]; className?: string }) {
  return (
    <div className={cn('flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground', className)}>
      {items.map((it, i) => (
        <span key={i} className="inline-flex items-center gap-1.5">
          {it.shape === 'dash' ? (
            <span className="w-4 border-t-2 border-dashed" style={{ borderColor: it.color }} />
          ) : (
            <span
              className={cn(
                'shrink-0',
                it.shape === 'line' ? 'h-0.5 w-4' : it.shape === 'dot' ? 'size-2 rounded-full' : 'size-2.5 rounded-[2px]',
              )}
              style={{ background: it.color }}
            />
          )}
          {it.label}
        </span>
      ))}
    </div>
  )
}

/** Подпись категориальной оси без переноса строк (Recharts переносит длинные подписи). */
export function categoryTick(maxChars = 24, format?: (v: string | number) => string) {
  return function Tick(p: { x?: number | string; y?: number | string; payload?: { value?: string | number } }) {
    const raw = p.payload?.value ?? ''
    const v = format ? format(raw) : String(raw)
    return (
      <text x={Number(p.x)} y={Number(p.y)} dy="0.35em" textAnchor="end" fontSize={12} fill="var(--foreground)">
        <title>{v}</title>
        {v.length > maxChars ? `${v.slice(0, maxChars - 1)}…` : v}
      </text>
    )
  }
}
