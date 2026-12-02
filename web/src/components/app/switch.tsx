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
        'flex h-10 items-center gap-2.5 rounded-full bg-card pr-4 pl-1.5 text-[0.8125rem] font-medium whitespace-nowrap outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
        className,
      )}
    >
      <span className={cn('relative h-7 w-12 rounded-full transition-colors', checked ? 'bg-primary' : 'bg-bar-strong')}>
        <span className={cn('absolute top-1 left-1 size-5 rounded-full bg-white shadow-sm transition-transform', checked && 'translate-x-5')} />
      </span>
      <span className={checked ? 'text-foreground' : 'text-muted-foreground'}>{label}</span>
    </button>
  )
}
