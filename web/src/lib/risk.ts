import type { RiskLevel, ScoredLevel } from '@/api/types'
import type { DictKey } from '@/i18n'

/** Уровни с баллом, от высокого к низкому. */
export const RISK_LEVELS: ScoredLevel[] = ['urgent', 'high', 'medium', 'low']
export const QUEUE_LEVELS: ScoredLevel[] = ['urgent', 'high', 'medium']

export interface Thresholds {
  medium: number
  high: number
}
/** Шкала UzBrias v1.1: балл 0..100, пороги 25 и 50; «Срочно» — сработала критическая проверка (C1, D3, D6). */
export const SCORE_MAX = 100
export const DEFAULT_THRESHOLDS: Thresholds = { medium: 25, high: 50 }

export const riskKey: Record<RiskLevel, DictKey> = {
  urgent: 'risk.urgent',
  high: 'risk.high',
  medium: 'risk.medium',
  low: 'risk.low',
  insufficient_data: 'risk.insufficient_data',
}
export const riskVar: Record<RiskLevel, string> = {
  urgent: 'var(--risk-urgent)',
  high: 'var(--risk-high)',
  medium: 'var(--risk-medium)',
  low: 'var(--risk-low)',
  insufficient_data: 'var(--risk-none)',
}

export function levelOf(score: number, th: Thresholds = DEFAULT_THRESHOLDS): ScoredLevel {
  return score >= th.high ? 'high' : score >= th.medium ? 'medium' : 'low'
}

export function normLevel(v: unknown, score?: number | null): RiskLevel {
  if (v === 'urgent' || v === 'high' || v === 'medium' || v === 'low' || v === 'insufficient_data') return v
  if (score === null || score === undefined) return 'insufficient_data'
  return levelOf(score)
}

export const inQueue = (l: RiskLevel | null | undefined) => l === 'urgent' || l === 'high' || l === 'medium'
