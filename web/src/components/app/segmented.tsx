import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Переключатель-пилюли: активный пункт — тёмная заливка. */
export function Segmented<T extends string>({
  value,
  onChange,
  options,
  label,
  className,
}: {
  value: T
  onChange: (v: T) => void
  options: { value: T; label: ReactNode; count?: ReactNode }[]
  label: string
  className?: string
}) {
  return (
    <div role="radiogroup" aria-label={label} className={cn('flex h-10 w-fit max-w-full items-center gap-0.5 overflow-x-auto rounded-full bg-tile p-1', className)}>
      {options.map((o) => {
        const on = o.value === value
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.value)}
            className={cn(
              'flex h-8 shrink-0 items-center gap-1.5 rounded-full px-3.5 text-[0.8125rem] font-medium whitespace-nowrap transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
              on ? 'bg-foreground text-background' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            {o.label}
            {o.count !== undefined && <span className={cn('tabular text-xs', on ? 'opacity-70' : 'text-faint')}>{o.count}</span>}
          </button>
        )
      })}
    </div>
  )
}

/** Поле поиска-пилюля в шапке карточки (как «Search products…» в референсе). */
export function SearchPill({
  value,
  onChange,
  placeholder,
  className,
}: {
  value: string
  onChange: (v: string) => void
  placeholder: string
  className?: string
}) {
  return (
    <label className={cn('relative flex h-10 items-center rounded-full bg-tile pr-3 pl-10 focus-within:ring-3 focus-within:ring-ring/40', className)}>
      <svg viewBox="0 0 24 24" className="pointer-events-none absolute left-3.5 size-4 text-muted-foreground" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-3.5-3.5" />
      </svg>
      <span className="sr-only">{placeholder}</span>
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-full w-full min-w-0 bg-transparent text-sm outline-none placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:hidden"
      />
      {value && (
        <button type="button" onClick={() => onChange('')} className="ml-1 rounded-full px-1 text-muted-foreground hover:text-foreground" aria-label="×">
          ×
        </button>
      )}
    </label>
  )
}
