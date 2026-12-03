import { createContext, useContext } from 'react'
import type { L10n } from '@/api/types'
import type { DictKey } from './ru'

export type Lang = 'ru' | 'uz'
export type { DictKey }
export type Vars = Record<string, string | number>
export type TFunc = (key: DictKey, vars?: Vars) => string

export const LANGS: { code: Lang; label: string; short: string }[] = [
  { code: 'uz', label: 'Ózbekça', short: 'UZ' },
  { code: 'ru', label: 'Русский', short: 'RU' },
]

export interface I18nValue {
  lang: Lang
  setLang: (l: Lang) => void
  t: TFunc
  /** Строка из API в двух языках ({ru, uz}). */
  l: (v: L10n | null | undefined) => string
  /** Текст из данных (регион, категория, причина) — на языке интерфейса. */
  dt: (s: string | null | undefined) => string
}

export const I18nContext = createContext<I18nValue | null>(null)

export function useI18n() {
  const ctx = useContext(I18nContext)
  if (!ctx) throw new Error('useI18n must be used within I18nProvider')
  return ctx
}
