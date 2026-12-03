import type { TFunc } from '@/i18n'

/**
 * Формат чисел для ru и uz одинаковый (как принято в Узбекистане): пробел между тысячами, запятая в дробях,
 * дата dd.mm.yyyy. null/undefined/NaN → «нет данных» (никогда не 0).
 */
const NF = (digits: number, min = 0) =>
  new Intl.NumberFormat('ru-RU', { maximumFractionDigits: digits, minimumFractionDigits: min, useGrouping: true })

const missing = (n: unknown): n is null | undefined => n === null || n === undefined || (typeof n === 'number' && !Number.isFinite(n))

export function fmtInt(n: number | null | undefined, t: TFunc) {
  return missing(n) ? t('common.no_data') : NF(0).format(n)
}

/** Десятичное число с фиксированным числом знаков: 0,76. */
export function fmtDec(n: number | null | undefined, t: TFunc, digits = 2) {
  return missing(n) ? t('common.no_data') : NF(digits, digits).format(n)
}

/** Балл 0–100: целое, если дробная часть 0, иначе один знак. */
export function fmtScore(n: number | null | undefined, t: TFunc) {
  if (missing(n)) return t('common.no_data')
  return NF(Number.isInteger(n) ? 0 : 1).format(n)
}

/** Доля 0..1 → «48%» (до одного знака для малых долей). */
export function fmtPct(n: number | null | undefined, t: TFunc, digits?: number) {
  if (missing(n)) return t('common.no_data')
  const v = n * 100
  const d = digits ?? (v !== 0 && Math.abs(v) < 10 ? 1 : 0)
  return `${NF(d).format(v)}%`
}

/** Полная сумма: «1 250 000 000 сум». */
export function fmtUzs(n: number | null | undefined, t: TFunc) {
  return missing(n) ? t('common.no_data') : `${NF(0).format(n)} ${t('unit.sum')}`
}

/** Короткая сумма для узких колонок: «1,3 млрд сум»; полная — в title. */
export function fmtUzsShort(n: number | null | undefined, t: TFunc) {
  if (missing(n)) return t('common.no_data')
  const abs = Math.abs(n)
  if (abs >= 1e9) return `${NF(1).format(n / 1e9)} ${t('unit.bln')} ${t('unit.sum')}`
  if (abs >= 1e6) return `${NF(1).format(n / 1e6)} ${t('unit.mln')} ${t('unit.sum')}`
  return fmtUzs(n, t)
}

export function fmtDate(s: string | null | undefined, t: TFunc) {
  if (!s) return t('common.no_data')
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  return new Intl.DateTimeFormat('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(d)
}

export function fmtDateTime(s: string | null | undefined, t: TFunc) {
  if (!s) return t('common.no_data')
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  return new Intl.DateTimeFormat('ru-RU', {
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(d).replace(',', '')
}

/** Название компании без кавычек — для узких мест (граф). */
export function shortName(s: string | null | undefined) {
  if (!s) return '—'
  return s.replace(/["«»“”]/g, '').replace(/\s+(MCHJ|MChJ|XK|DM|OK|AJ|QK|XT|ООО)$/i, '').trim()
}
