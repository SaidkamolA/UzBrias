import type { ReactNode } from 'react'
import { Search, X } from 'lucide-react'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'

/** Сегментированный переключатель: активный пункт — белая «клавиша» на сером фоне. */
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
    <div role="radiogroup" aria-label={label} className={cn('flex h-9 w-fit max-w-full items-center gap-0.5 overflow-x-auto rounded-md border bg-muted p-0.5', className)}>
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
              'flex h-full shrink-0 items-center gap-1.5 rounded-[5px] px-3 text-[0.8125rem] font-medium whitespace-nowrap transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
              on ? 'bg-card text-foreground shadow-[0_1px_2px_rgb(16_24_40/0.08),0_0_0_1px_var(--border)]' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            {o.label}
            {o.count !== undefined && <span className="tabular text-xs text-faint">{o.count}</span>}
          </button>
        )
      })}
    </div>
  )
}

/** Поле поиска для шапки карточки или панели фильтров. */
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
  const { t } = useI18n()
  return (
    <label
      className={cn(
        'relative flex h-9 items-center rounded-md border border-input bg-card pr-2 pl-9 transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/25',
        className,
      )}
    >
      <Search className="pointer-events-none absolute left-3 size-4 text-muted-foreground" aria-hidden />
      <span className="sr-only">{placeholder}</span>
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-full w-full min-w-0 bg-transparent text-sm outline-none placeholder:text-faint [&::-webkit-search-cancel-button]:hidden"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange('')}
          className="ml-1 flex size-6 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground"
          aria-label={t('common.reset')}
        >
          <X className="size-3.5" />
        </button>
      )}
    </label>
  )
}
