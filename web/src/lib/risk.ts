import type { RiskLevel } from '@/api/types'
import type { DictKey } from '@/i18n'

export const RISK_LEVELS: RiskLevel[] = ['high', 'medium', 'low']

export interface Thresholds {
  medium: number
  high: number
}
/** Запасные пороги — как в app/data.py, если уровни не пришли из артефактов. */
export const DEFAULT_THRESHOLDS: Thresholds = { medium: 0.4, high: 0.7 }

/**
 * Пороги уровней задаёт ядро (high — порог модели, medium — его половина),
 * поэтому восстанавливаем их по данным: минимальный скор в каждом уровне.
 */
export function thresholdsFrom(items: { risk_score: number; risk_level: RiskLevel }[] | undefined): Thresholds {
  let high = Infinity
  let medium = Infinity
  for (const x of items ?? []) {
    if (x.risk_level === 'high') high = Math.min(high, x.risk_score)
    if (x.risk_level === 'medium') medium = Math.min(medium, x.risk_score)
  }
  if (!Number.isFinite(high)) return DEFAULT_THRESHOLDS
  return { high, medium: Number.isFinite(medium) ? medium : high / 2 }
}

export const riskKey: Record<RiskLevel, DictKey> = {
  high: 'risk.high',
  medium: 'risk.medium',
  low: 'risk.low',
}
export const riskVar: Record<RiskLevel, string> = {
  high: 'var(--risk-high)',
  medium: 'var(--risk-medium)',
  low: 'var(--risk-low)',
}

export function levelOf(score: number, th: Thresholds = DEFAULT_THRESHOLDS): RiskLevel {
  return score >= th.high ? 'high' : score >= th.medium ? 'medium' : 'low'
}

export function normLevel(v: unknown, score?: number | null): RiskLevel {
  if (v === 'high' || v === 'medium' || v === 'low') return v
  return levelOf(score ?? 0)
}

/** Направление причины: текст ядра оканчивается на «повышает/снижает оценку риска». */
export function reasonTone(text: string, contribution?: number | null): 'up' | 'down' {
  if (typeof contribution === 'number') return contribution >= 0 ? 'up' : 'down'
  return /снижает|kamaytiradi/i.test(text) ? 'down' : 'up'
}

/** Главная причина для таблиц — первая, повышающая риск. */
export function mainReason(reasons: string[] | undefined): string | undefined {
  if (!reasons?.length) return undefined
  return reasons.find((r) => reasonTone(r) === 'up') ?? reasons[0]
}
