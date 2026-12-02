import type { TFunc } from '@/i18n'

/** ICU для uz-Latn даёт «3,000» и «M01»; в Узбекистане приняты пробелы и dd.mm.yyyy — как в ru. */
const intl = (locale: string) => (locale.startsWith('uz') ? 'ru-RU' : locale)
const UZ_MONTHS = ['yan', 'fev', 'mar', 'apr', 'may', 'iyn', 'iyl', 'avg', 'sen', 'okt', 'noy', 'dek']

export function fmtInt(n: number | null | undefined, locale = 'ru-RU') {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  return new Intl.NumberFormat(intl(locale), { maximumFractionDigits: 0 }).format(n)
}

export function fmtNum(n: number | null | undefined, digits = 2, locale = 'ru-RU') {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  return new Intl.NumberFormat(intl(locale), { maximumFractionDigits: digits, minimumFractionDigits: 0 }).format(n)
}

export function fmtPct(n: number | null | undefined, digits = 1, locale = 'ru-RU') {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  return new Intl.NumberFormat(intl(locale), { style: 'percent', maximumFractionDigits: digits }).format(n)
}

export function fmtScore(n: number | null | undefined) {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  return n.toFixed(2)
}

/** Сумма в сумах: «1,2 млрд сум». */
export function fmtUzs(n: number | null | undefined, t: TFunc, locale = 'ru-RU', withUnit = true) {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  const abs = Math.abs(n)
  const f = (x: number, d = 1) => new Intl.NumberFormat(intl(locale), { maximumFractionDigits: d }).format(x)
  const cur = withUnit ? ` ${t('unit.sum')}` : ''
  if (abs >= 1e12) return `${f(n / 1e12)} ${t('unit.trln')}${cur}`
  if (abs >= 1e9) return `${f(n / 1e9)} ${t('unit.bln')}${cur}`
  if (abs >= 1e6) return `${f(n / 1e6)} ${t('unit.mln')}${cur}`
  return `${f(n, 0)}${cur}`
}

/** Полная сумма без сокращений: «1 234 500 000 сум». */
export function fmtUzsFull(n: number | null | undefined, t: TFunc, locale = 'ru-RU') {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  return `${fmtInt(n, locale)} ${t('unit.sum')}`
}

export function fmtDate(s: string | null | undefined, locale = 'ru-RU') {
  if (!s) return '—'
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  return new Intl.DateTimeFormat(intl(locale), { day: '2-digit', month: '2-digit', year: 'numeric' }).format(d)
}

export function fmtDateTime(s: string | null | undefined, locale = 'ru-RU') {
  if (!s) return '—'
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  return new Intl.DateTimeFormat(intl(locale), {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(d)
}

export function fmtMonth(key: string, locale = 'ru-RU') {
  const [y, m] = key.split('-').map(Number)
  if (locale.startsWith('uz')) return `${UZ_MONTHS[m - 1]} ${String(y).slice(2)}`
  return new Intl.DateTimeFormat(intl(locale), { month: 'short', year: '2-digit' }).format(new Date(Date.UTC(y, m - 1, 1)))
}

export function monthKey(s: string | null | undefined) {
  return s ? s.slice(0, 7) : ''
}

export function fmtMinutes(min: number, t: TFunc, locale = 'ru-RU') {
  if (min < 120) return `${fmtInt(min, locale)} ${t('unit.min')}`
  const h = min / 60
  if (h < 48) return `${fmtNum(h, 1, locale)} ${t('unit.hour')}`
  return `${fmtNum(h / 24, 1, locale)} ${t('unit.day')}`
}

/** Число из произвольного значения API (строки «0.5» тоже). */
export function num(v: unknown): number | null {
  if (typeof v === 'number') return Number.isFinite(v) ? v : null
  if (typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v))) return Number(v)
  return null
}

/** Короткая дата-время без года: «19.06 05:50». */
export function fmtDateTimeShort(s: string | null | undefined, locale = 'ru-RU') {
  if (!s) return '—'
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  return new Intl.DateTimeFormat(intl(locale), { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
    .format(d)
    .replace(',', '')
}
