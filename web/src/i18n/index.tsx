import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ru, type DictKey } from './ru'
import { uz } from './uz'
import { newAlphabet } from '@/lib/alphabet'
import { dataText } from '@/lib/datatext'

export type Lang = 'ru' | 'uz'
export type { DictKey }
export const LANGS: { code: Lang; label: string }[] = [
  { code: 'uz', label: newAlphabet('O‘zbekcha') },
  { code: 'ru', label: 'Русский' },
]

/** Узбекский словарь — сразу в новой редакции латиницы (ó, ǵ, ş, ç). */
const UZ = Object.fromEntries(Object.entries(uz).map(([k, v]) => [k, v && newAlphabet(v)])) as Partial<Record<DictKey, string>>
const DICTS: Record<Lang, Partial<Record<DictKey, string>>> = { ru, uz: UZ }
export type Vars = Record<string, string | number>
export type TFunc = (key: DictKey, vars?: Vars) => string

interface I18nValue {
  lang: Lang
  setLang: (l: Lang) => void
  t: TFunc
  /** Перевод для ключей, известных только во время выполнения (признаки, модели). */
  tx: (key: string, fallback?: string, vars?: Vars) => string
  locale: string
  /** Текст из данных (регион, категория, название лота, сигнал) — на языке интерфейса. */
  dt: {
    (s: string): string
    (s: string | null | undefined): string | null | undefined
  }
}

const I18nContext = createContext<I18nValue | null>(null)
const STORAGE_KEY = 'uzbrias.lang'

function interpolate(s: string, vars?: Vars) {
  if (!vars) return s
  return s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m))
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = localStorage.getItem(STORAGE_KEY)
    return saved === 'ru' ? 'ru' : 'uz'
  })

  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])

  const setLang = useCallback((l: Lang) => {
    localStorage.setItem(STORAGE_KEY, l)
    setLangState(l)
  }, [])

  const value = useMemo<I18nValue>(() => {
    const dict = DICTS[lang]
    const lookup = (key: string): string | undefined =>
      (dict as Record<string, string | undefined>)[key] ?? (ru as Record<string, string>)[key]
    return {
      lang,
      setLang,
      locale: lang === 'uz' ? 'uz-Latn-UZ' : 'ru-RU',
      t: (key, vars) => interpolate(lookup(key) ?? key, vars),
      tx: (key, fallback, vars) => interpolate(lookup(key) ?? fallback ?? key, vars),
      dt: ((s: string | null | undefined) => dataText(s, lang)) as I18nValue['dt'],
    }
  }, [lang, setLang])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n() {
  const ctx = useContext(I18nContext)
  if (!ctx) throw new Error('useI18n must be used within I18nProvider')
  return ctx
}
