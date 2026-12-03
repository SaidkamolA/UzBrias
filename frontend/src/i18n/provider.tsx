import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { dataText } from '@/lib/datatext'
import { I18nContext, type DictKey, type I18nValue, type Lang, type Vars } from './core'
import { ru } from './ru'
import { uz } from './uz'

const DICTS: Record<Lang, Record<DictKey, string>> = { ru, uz }
const STORAGE_KEY = 'uzbrias.lang'

function interpolate(s: string, vars?: Vars) {
  if (!vars) return s
  return s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m))
}

function readLang(): Lang {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'ru' ? 'ru' : 'uz'
  } catch {
    return 'uz'
  }
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(readLang)

  useEffect(() => {
    document.documentElement.lang = lang === 'uz' ? 'uz-Latn' : 'ru'
  }, [lang])

  const setLang = useCallback((l: Lang) => {
    try {
      localStorage.setItem(STORAGE_KEY, l)
    } catch {
      /* приватный режим: язык живёт до перезагрузки */
    }
    setLangState(l)
  }, [])

  const value = useMemo<I18nValue>(() => {
    const dict = DICTS[lang]
    return {
      lang,
      setLang,
      t: (key, vars) => interpolate(dict[key] ?? ru[key] ?? key, vars),
      l: (v) => (v ? (v[lang] ?? v.ru) : ''),
      dt: (s) => (s ? (dataText(s, lang) ?? s) : ''),
    }
  }, [lang, setLang])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}
