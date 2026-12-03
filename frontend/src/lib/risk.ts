import type { Level, RiskLevel } from '@/api/types'
import type { DictKey } from '@/i18n'

/** Порядок уровней: от срочного к низкому. Пороги — только в bidrig/rules.py (приходят из /methodology). */
export const LEVELS: Level[] = ['urgent', 'high', 'medium', 'low']

export const levelKey: Record<RiskLevel, DictKey> = {
  urgent: 'level.urgent',
  high: 'level.high',
  medium: 'level.medium',
  low: 'level.low',
  insufficient_data: 'level.insufficient_data',
}

export const levelVar: Record<RiskLevel, string> = {
  urgent: 'var(--lvl-urgent)',
  high: 'var(--lvl-high)',
  medium: 'var(--lvl-medium)',
  low: 'var(--lvl-low)',
  insufficient_data: 'var(--lvl-none)',
}

export const levelSoftVar: Record<RiskLevel, string> = {
  urgent: 'var(--lvl-urgent-soft)',
  high: 'var(--lvl-high-soft)',
  medium: 'var(--lvl-medium-soft)',
  low: 'var(--lvl-low-soft)',
  insufficient_data: 'var(--lvl-none-soft)',
}

export function asLevel(v: unknown): RiskLevel {
  return v === 'urgent' || v === 'high' || v === 'medium' || v === 'low' ? v : 'insufficient_data'
}
