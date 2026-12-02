import { cn } from '@/lib/utils'

/** Переключатель-пилюля с подписью. */
export function Switch({ checked, onChange, label, className }: { checked: boolean; onChange: (v: boolean) => void; label: string; className?: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className={cn(
        'flex h-9 items-center gap-2.5 rounded-md border bg-card pr-3 pl-2 text-[0.8125rem] font-medium whitespace-nowrap outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
        className,
      )}
    >
      <span className={cn('relative h-5 w-9 rounded-full transition-colors', checked ? 'bg-primary' : 'bg-bar-strong')}>
        <span className={cn('absolute top-0.5 left-0.5 size-4 rounded-full bg-white shadow-sm transition-transform', checked && 'translate-x-4')} />
      </span>
      <span className={checked ? 'text-foreground' : 'text-muted-foreground'}>{label}</span>
    </button>
  )
}
