import type { RiskLevel, ScoredLevel } from '@/api/types'
import type { DictKey } from '@/i18n'

/** Уровни с баллом, от высокого к низкому. */
export const RISK_LEVELS: ScoredLevel[] = ['high', 'medium', 'low']
export const QUEUE_LEVELS: ScoredLevel[] = ['high', 'medium']

export interface Thresholds {
  medium: number
  high: number
}
/** Пороги узбекского балла (metrics.uzbekistan.thresholds); берём из API, если пришли. */
export const DEFAULT_THRESHOLDS: Thresholds = { medium: 0.3, high: 0.6 }

export const riskKey: Record<RiskLevel, DictKey> = {
  high: 'risk.high',
  medium: 'risk.medium',
  low: 'risk.low',
  insufficient_data: 'risk.insufficient_data',
}
export const riskVar: Record<RiskLevel, string> = {
  high: 'var(--risk-high)',
  medium: 'var(--risk-medium)',
  low: 'var(--risk-low)',
  insufficient_data: 'var(--risk-none)',
}

export function levelOf(score: number, th: Thresholds = DEFAULT_THRESHOLDS): ScoredLevel {
  return score >= th.high ? 'high' : score >= th.medium ? 'medium' : 'low'
}

export function normLevel(v: unknown, score?: number | null): RiskLevel {
  if (v === 'high' || v === 'medium' || v === 'low' || v === 'insufficient_data') return v
  if (score === null || score === undefined) return 'insufficient_data'
  return levelOf(score)
}

export const inQueue = (l: RiskLevel | null | undefined) => l === 'high' || l === 'medium'
