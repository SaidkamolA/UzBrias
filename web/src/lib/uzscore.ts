/**
 * UzBrias — два отдельных балла лота, как в презентации (слайды «Tender davomida» и «Tenderdan keyin»).
 *
 *   1. Во время тендера (от объявления до подписания договора) — 14 проверок, вместе ровно 100
 *   2. После тендера (исполнение договора)                     — 4 проверки,  вместе ровно 100
 *
 * Балл = сумма сработавших проверок. Уровней нет: лоты упорядочены по баллу.
 * Баллы считает backend (bidrig/rules.py); здесь только описание проверок и разбор ответа API.
 */
import type { ApiCheck, TenderShort } from '@/api/types'

export type Phase = 'during' | 'after'
export type CheckId =
  | 'A1' | 'C1' | 'A3' | 'C2' | 'A4' | 'C6' | 'B4' | 'C7' | 'D1' | 'D4' | 'D2' | 'D7' | 'D8' | 'D5'
  | 'B3' | 'C4' | 'C8' | 'B5'
export type CheckStatus = 'hit' | 'clear' | 'na'
/** Буква проверки — тема: A конкуренция, B цена, C сговор, D фирма. Используется только для цвета. */
export type GroupId = 'A' | 'B' | 'C' | 'D'

/** Источник данных, без которого проверка не считается (ключ словаря `src.*`). */
export type DataSource =
  | 'bids' | 'deadlines' | 'spec' | 'market' | 'owners' | 'contacts' | 'documents' | 'registry' | 'tax'
  | 'activity' | 'capacity' | 'history' | 'award' | 'contract' | 'subcontracts' | 'communications'

export interface CheckDef {
  id: CheckId
  phase: Phase
  /** Баллы при срабатывании (у D1 и D8 — максимальный вариант) */
  points: number
  source: DataSource
}

export const PHASES: { id: Phase; max: number; count: number }[] = [
  { id: 'during', max: 100, count: 14 },
  { id: 'after', max: 100, count: 4 },
]

/** В порядке слайдов презентации. */
export const CHECKS: CheckDef[] = [
  { id: 'A1', phase: 'during', points: 8, source: 'bids' },
  { id: 'C1', phase: 'during', points: 12, source: 'owners' },
  { id: 'A3', phase: 'during', points: 4, source: 'deadlines' },
  { id: 'C2', phase: 'during', points: 8, source: 'contacts' },
  { id: 'A4', phase: 'during', points: 8, source: 'spec' },
  { id: 'C6', phase: 'during', points: 8, source: 'documents' },
  { id: 'B4', phase: 'during', points: 8, source: 'market' },
  { id: 'C7', phase: 'during', points: 6, source: 'bids' },
  { id: 'D1', phase: 'during', points: 8, source: 'registry' },
  { id: 'D4', phase: 'during', points: 4, source: 'tax' },
  { id: 'D2', phase: 'during', points: 4, source: 'activity' },
  { id: 'D7', phase: 'during', points: 8, source: 'capacity' },
  { id: 'D8', phase: 'during', points: 8, source: 'history' },
  { id: 'D5', phase: 'during', points: 6, source: 'award' },
  { id: 'B3', phase: 'after', points: 30, source: 'contract' },
  { id: 'C4', phase: 'after', points: 25, source: 'subcontracts' },
  { id: 'C8', phase: 'after', points: 30, source: 'communications' },
  { id: 'B5', phase: 'after', points: 15, source: 'contract' },
]
export const CHECK_BY_ID = new Map(CHECKS.map((c) => [c.id, c]))
export const groupOf = (id: CheckId) => id[0] as GroupId

export interface CheckResult {
  id: CheckId
  phase: Phase
  status: CheckStatus
  points: number
  /** Причина (узб.) от backend */
  reason?: string | null
  law?: string | null
  /** Почему проверку не удалось посчитать */
  why?: string | null
}

export interface LotScore {
  tender_id: string
  /** Балл 1 — во время тендера */
  during: number
  /** Балл 2 — после тендера */
  after: number
  /** Для сортировки: балл 1, при равенстве — балл 2 */
  total: number
  hits: CheckId[]
  /** Сработавшие проверки с баллами; статусы «нет данных» известны только в карточке лота */
  checks: CheckResult[]
  evaluated: number
  evaluatedAfter: number
}

const parseHits = (s: string | null | undefined, phase: Phase): CheckResult[] =>
  String(s ?? '')
    .split(';')
    .filter(Boolean)
    .map((x) => {
      const [id, pts] = x.split(':')
      return { id: id as CheckId, phase, status: 'hit' as const, points: Number(pts) || 0 }
    })

/** Балл лота из строки списка `/tenders`. */
export function fromTender(t: TenderShort): LotScore | undefined {
  if (t.score_during == null && t.score_after == null) return undefined
  const checks = [...parseHits(t.checks_during, 'during'), ...parseHits(t.checks_after, 'after')]
  const during = Number(t.score_during ?? 0)
  const after = Number(t.score_after ?? 0)
  return {
    tender_id: t.tender_id,
    during,
    after,
    total: during + after / 1000,
    hits: checks.map((c) => c.id),
    checks,
    evaluated: Number(t.computed_during ?? 0),
    evaluatedAfter: Number(t.computed_after ?? 0),
  }
}

/** Полный набор проверок из карточки лота `/tenders/{id}`. */
export function fromDetail(tender_id: string, during: number, after: number, api: ApiCheck[]): LotScore {
  const checks: CheckResult[] = api.map((c) => ({
    id: c.id as CheckId,
    phase: c.phase,
    status: c.status === 'fired' ? 'hit' : c.status,
    points: c.points,
    reason: c.reason,
    law: c.law,
    why: c.why,
  }))
  return {
    tender_id,
    during,
    after,
    total: during + after / 1000,
    hits: checks.filter((c) => c.status === 'hit').map((c) => c.id),
    checks,
    evaluated: checks.filter((c) => c.phase === 'during' && c.status !== 'na').length,
    evaluatedAfter: checks.filter((c) => c.phase === 'after' && c.status !== 'na').length,
  }
}

/** Лот «с сигналами» — сработала хотя бы одна проверка в любом из двух баллов. */
export const hasSignals = (s: LotScore | undefined) => !!s && (s.during > 0 || s.after > 0)
