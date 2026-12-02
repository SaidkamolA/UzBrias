import { useMemo } from 'react'
import { ALL_TENDERS_LIMIT, useTenders } from './hooks'
import type { TenderShort } from './types'
import { fromTender, type LotScore } from '@/lib/uzscore'

export interface UzScores {
  /** Все лоты каталога */
  lots: TenderShort[]
  byId: Map<string, TenderShort>
  /** Два балла лота, посчитанные backend (bidrig/rules.py) */
  scores: Map<string, LotScore>
}

/** Баллы приходят готовыми в списке `/tenders` — один запрос, ничего не пересчитывается в браузере. */
export function useUzScores() {
  const lotsQ = useTenders({ limit: ALL_TENDERS_LIMIT, include_insufficient: true })
  const data = useMemo<UzScores | undefined>(() => {
    if (!lotsQ.data) return undefined
    const lots = lotsQ.data.items
    const scores = new Map<string, LotScore>()
    for (const l of lots) {
      const s = fromTender(l)
      if (s) scores.set(l.tender_id, s)
    }
    return { lots, byId: new Map(lots.map((l) => [l.tender_id, l])), scores }
  }, [lotsQ.data])

  return {
    data,
    isPending: lotsQ.isPending,
    isError: lotsQ.isError,
    error: lotsQ.error,
    refetch: lotsQ.refetch,
    progress: data ? 1 : 0,
  }
}

export interface CompanyUz {
  /** Лот с наибольшим баллом среди лотов, где компания участвовала */
  top?: LotScore
  /** Лотов компании, где сработала хотя бы одна проверка */
  action: number
  lots: number
}

/** Сводка по компаниям: лот с наибольшим баллом и число лотов с сигналами (победитель лота). */
export function companyRollup(d: UzScores | undefined): Map<string, CompanyUz> {
  const out = new Map<string, CompanyUz>()
  if (!d) return out
  for (const l of d.lots) {
    const s = d.scores.get(l.tender_id)
    const id = l.winner_id ?? l.winner_stir
    if (!s || !id) continue
    const c = out.get(id) ?? { action: 0, lots: 0 }
    c.lots++
    if (s.during > 0 || s.after > 0) c.action++
    if (!c.top || s.total > c.top.total) c.top = s
    out.set(id, c)
  }
  return out
}
