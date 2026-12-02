import type { DictKey } from '@/i18n'

export type ModelTable = Record<string, Record<string, number>>

const numeric = (d: unknown): Record<string, number> =>
  d && typeof d === 'object' && !Array.isArray(d)
    ? Object.fromEntries(
        Object.entries(d as Record<string, unknown>).filter(
          (e): e is [string, number] => typeof e[1] === 'number' && Number.isFinite(e[1]),
        ),
      )
    : {}

/** Ищет в metrics.json словарь {подход: {метрика: число}} (портировано из app/data.py:metrics_table). */
function find(node: unknown, depth = 0): ModelTable {
  if (depth > 3 || !node || typeof node !== 'object') return {}
  if (Array.isArray(node)) {
    const key = ['model', 'name', 'approach', 'method'].find((k) => node[0] && k in node[0])
    if (key) return Object.fromEntries(node.map((x) => [String(x[key]), numeric(x)]).filter(([, v]) => Object.keys(v).length))
    return {}
  }
  const obj = node as Record<string, unknown>
  const children = Object.fromEntries(
    Object.entries(obj)
      .filter(([, v]) => v && typeof v === 'object' && !Array.isArray(v))
      .map(([k, v]) => [k, numeric(v)] as const)
      .filter(([, v]) => Object.keys(v).length >= 2),
  )
  if (Object.keys(children).length >= 2 && !('train' in children && 'test' in children)) return children
  for (const k of ['models', 'comparison', 'benchmark', 'test', 'results', 'holdout']) {
    if (k in obj) {
      const r = find(obj[k], depth + 1)
      if (Object.keys(r).length) return r
    }
  }
  for (const v of Object.values(obj)) {
    const r = find(v, depth + 1)
    if (Object.keys(r).length) return r
  }
  return {}
}

export function modelTable(metrics: Record<string, unknown> | undefined, section: 'models' | 'validation' = 'models'): ModelTable {
  if (!metrics) return {}
  if (section in metrics) {
    const direct = find({ [section]: metrics[section] })
    if (Object.keys(direct).length) return direct
  }
  return section === 'models' ? find(metrics) : {}
}

export function modelLabelKey(name: string): DictKey | null {
  const n = name.toLowerCase().replace(/[-\s]/g, '_')
  if (n.includes('isol') || n.includes('forest') || n === 'if') return 'model_iforest'
  if (n.includes('rule') || n.includes('screen')) return 'model_rules'
  if (n.includes('random') || n.includes('baseline')) return 'model_random'
  if (n === 'ml' || n.includes('boost') || n.includes('gb') || n.includes('xgb') || n.includes('lgbm')) return 'model_ml'
  return null
}

/** Порядок подходов в таблице: ML → правила → IsolationForest → случайный → прочее. */
export function modelOrder(name: string) {
  const k = modelLabelKey(name)
  return k ? ['model_ml', 'model_rules', 'model_iforest', 'model_random'].indexOf(k) : 9
}

export const METRIC_ORDER = ['roc_auc', 'pr_auc', 'precision_at_50', 'precision_at_100', 'f1', 'precision', 'recall', 'accuracy']

export function metricSortKey(m: string) {
  const i = METRIC_ORDER.indexOf(m)
  return i < 0 ? 50 + m.charCodeAt(0) : i
}

export function featureImportance(metrics: Record<string, unknown> | undefined): { feature: string; value: number }[] {
  if (!metrics) return []
  const key = Object.keys(metrics).find((k) => /importance/i.test(k) && typeof metrics[k] === 'object')
  if (!key) return []
  const raw = metrics[key]
  let rows: { feature: string; value: number }[] = []
  if (Array.isArray(raw)) {
    rows = raw
      .map((r) => ({ feature: String(r.feature ?? r.name ?? ''), value: Number(r.importance ?? r.value ?? r.score) }))
      .filter((r) => r.feature && Number.isFinite(r.value))
  } else {
    rows = Object.entries(numeric(raw)).map(([feature, value]) => ({ feature, value }))
  }
  return rows.sort((a, b) => b.value - a.value)
}

export interface SplitPart {
  name: string
  n?: number
  positives?: number
  prevalence?: number
  start?: string
  end?: string
}

export function splitParts(metrics: Record<string, unknown> | undefined): SplitPart[] {
  const s = metrics?.split
  if (!s || typeof s !== 'object' || Array.isArray(s)) return []
  return Object.entries(s as Record<string, Record<string, unknown>>)
    .filter(([, v]) => v && typeof v === 'object')
    .map(([name, v]) => ({
      name,
      n: typeof v.n === 'number' ? v.n : undefined,
      positives: typeof v.positives === 'number' ? v.positives : undefined,
      prevalence: typeof v.prevalence === 'number' ? v.prevalence : undefined,
      start: typeof v.start === 'string' ? v.start : undefined,
      end: typeof v.end === 'string' ? v.end : undefined,
    }))
}

/** Скалярные параметры верхнего уровня (seed, best_model, определения метрик). */
export function scalarParams(metrics: Record<string, unknown> | undefined): [string, string][] {
  if (!metrics) return []
  return Object.entries(metrics)
    .filter(([, v]) => ['string', 'number', 'boolean'].includes(typeof v))
    .map(([k, v]) => [k, String(v)])
}
