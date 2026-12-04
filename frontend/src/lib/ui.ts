import { cn } from '@/lib/utils'

/** Классы полей и кнопок формы; btn-p / btn-s — метки для светлого вида кнопок на тёмном баннере (index.css). */
export const fieldCls =
  'h-10 w-full rounded-lg border border-input bg-paper px-3 text-sm shadow-xs outline-none transition-colors focus-visible:border-primary focus-visible:ring-3 focus-visible:ring-primary/15'
export const btnCls =
  'btn inline-flex h-10 cursor-pointer items-center justify-center gap-2 rounded-xl border px-4 text-sm font-semibold whitespace-nowrap max-sm:h-auto max-sm:min-h-10 max-sm:max-w-full max-sm:py-2 max-sm:text-center max-sm:whitespace-normal select-none outline-none transition-all duration-200 ease-out hover:-translate-y-px active:translate-y-0 active:scale-[0.97] focus-visible:ring-3 focus-visible:ring-primary/30 disabled:pointer-events-none disabled:opacity-50 disabled:shadow-none [&_svg]:shrink-0 [&_svg]:transition-colors'
export const btnPrimary = cn(
  btnCls,
  'btn-p border-transparent bg-gradient-to-r from-[#0a3fd0] to-[#1a8cff] text-white shadow-md shadow-blue-600/25 hover:shadow-lg hover:shadow-blue-600/35 hover:brightness-110',
)
export const btnSecondary = cn(
  btnCls,
  'btn-s border-border bg-paper text-foreground shadow-xs hover:border-primary/40 hover:text-primary hover:shadow-md hover:shadow-slate-900/5 [&_svg]:text-muted-foreground hover:[&_svg]:text-primary',
)

/** Коды сработавших проверок «A1:8;C7:6» → «A1, C7». */
export function checkCodes(r: { checks_during?: string | null; checks_after?: string | null }) {
  return [r.checks_during, r.checks_after]
    .filter(Boolean)
    .flatMap((s) => String(s).split(';'))
    .map((x) => x.split(':')[0])
    .filter(Boolean)
}
