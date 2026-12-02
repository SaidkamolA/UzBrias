import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'

const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/** Число, которое «набегает» от прежнего значения к новому. */
export function CountUp({ value, format = (v) => String(v), duration = 900 }: { value: number; format?: (v: number) => string; duration?: number }) {
  const [shown, setShown] = useState(0)
  const from = useRef(0)
  useEffect(() => {
    const start = performance.now()
    const a = from.current
    let raf = 0
    const tick = (now: number) => {
      const p = reduced() ? 1 : Math.min(1, (now - start) / duration)
      const e = 1 - Math.pow(1 - p, 3)
      const v = a + (value - a) * e
      setShown(v)
      if (p < 1) raf = requestAnimationFrame(tick)
      else from.current = value
    }
    raf = requestAnimationFrame(tick)
    // если кадры не приходят (вкладка в фоне), всё равно показываем итог
    const done = window.setTimeout(() => {
      cancelAnimationFrame(raf)
      from.current = value
      setShown(value)
    }, duration + 150)
    return () => {
      cancelAnimationFrame(raf)
      window.clearTimeout(done)
    }
  }, [value, duration])
  return <span className="tabular">{format(Math.round(shown))}</span>
}

/** Кольцо-доля: заполняется при появлении. */
export function Ring({
  value,
  max,
  size = 120,
  stroke = 10,
  color = 'var(--primary)',
  track = 'var(--bar)',
  children,
  className,
  label,
}: {
  value: number
  max: number
  size?: number
  stroke?: number
  color?: string
  track?: string
  children?: ReactNode
  className?: string
  label?: string
}) {
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  const share = max > 0 ? Math.min(1, Math.max(0, value / max)) : 0
  return (
    <div className={cn('relative inline-grid shrink-0 place-items-center', className)} style={{ width: size, height: size }} role="img" aria-label={label}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="absolute inset-0 -rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={track} strokeWidth={stroke} />
        {share > 0 && (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke={color}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={c}
            strokeDashoffset={c * (1 - share)}
            className="ring-fill"
            style={{ '--ring-c': c, transition: 'stroke-dashoffset .8s cubic-bezier(.3,.7,.1,1)' } as CSSProperties}
          />
        )}
      </svg>
      <div className="relative flex flex-col items-center text-center leading-none">{children}</div>
    </div>
  )
}
