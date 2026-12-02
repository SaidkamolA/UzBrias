/**
 * Типы ответов FastAPI (`app/api.py`) на реальных данных Shaffof Qurilish (tender.mc.uz).
 * Поля помечены как необязательные там, где бэкенд может их не вернуть
 * (синтетический режим `BIDRIG_SOURCE=synth` отдаёт урезанный набор колонок).
 */

/** Уровень балла. `insufficient_data` — у лота нет полного комплекта заявок, балл не считается. */
export type RiskLevel = 'low' | 'medium' | 'high' | 'urgent' | 'insufficient_data'
export type ScoredLevel = Exclude<RiskLevel, 'insufficient_data'>

export interface Health {
  status: 'ok' | 'no_artifacts' | string
  artifacts: string
  n_tenders: number
  n_companies: number
  n_groups: number
  source?: 'real' | 'synth' | null
  n_scored?: number | null
}

/** GET /coverage — охват данных */
export interface Coverage {
  source?: string
  n_catalog: number
  n_catalog_2026?: number
  n_reference_2024?: number
  n_complete_bids: number
  complete_share: number
  n_no_result_snapshot?: number
  n_scored: number
  n_insufficient_data?: number
  risk_levels?: Partial<Record<RiskLevel, number>>
  n_bids?: number | null
  n_bids_complete_2026?: number
  n_companies: number
  n_companies_registry_verified?: number
  n_company_pairs?: number
  n_groups?: number
  n_groups_positive?: number
  groups_by_type?: Partial<Record<'pair' | 'triple', number>>
  discount_lots?: number
  discount_5pct?: number
  discount_at_legal_limit?: number
  single_bidder_lots?: number
  published_range_catalog?: [string, string]
  published_range_complete?: [string, string]
  starting_price_sum_2026_uzs?: number
  legal_discount_note?: string
  legal_discount_url?: string
  labels_available?: boolean
  note?: string
  coverage_doc?: string
  coverage_table?: { metric: string; value: string }[]
}

/** Строка из GET /tenders */
export interface TenderShort {
  tender_id: string
  lot_number?: string | null
  title?: string | null
  customer_name?: string | null
  customer_stir?: string | null
  procuring_entity?: string | null
  region?: string | null
  category?: string | null
  announce_date?: string | null
  published_date?: string | null
  award_date?: string | null
  starting_price_uzs?: number | null
  estimated_price?: number | null
  winning_price_uzs?: number | null
  n_bidders?: number | null
  winner_id?: string | null
  winner_stir?: string | null
  winner_name?: string | null
  winning_bid?: number | null
  bid_coverage?: string | null
  cohort?: string | null
  coalition_group_id?: string | null
  protocol_url?: string | null
  source_url?: string | null
  /** null — только у insufficient_data */
  risk_score: number | null
  risk_level: RiskLevel
  top_reasons: string[]
}

export interface TenderList {
  total: number
  items: TenderShort[]
  hidden_insufficient?: number
}

export interface TenderQuery {
  risk_level?: RiskLevel
  region?: string
  category?: string
  min_score?: number
  include_insufficient?: boolean
  q?: string
  limit?: number
  offset?: number
}

/** Вклад сигнала в балл (explanations.json) */
export interface Contribution {
  feature: string
  value?: number | string | null
  contribution?: number | null
  text?: string | null
  text_plain?: string | null
  protocol_url?: string | null
  source_url?: string | null
  /** Шкала v1.1: ID проверки (A1…D6), статья закона, критичность */
  check?: string | null
  law?: string | null
  title?: string | null
  title_uz?: string | null
  critical?: boolean
}

export interface Bid {
  tender_id: string
  bidder_id: string
  bidder_name?: string
  company_name?: string
  company_stir?: string
  bid_amount: number
  bid_price_uzs?: number
  is_winner: number
  is_reserve?: number
  is_disqualified?: number
  submitted_date?: string | null
  submit_time?: string | null
  starting_price_uzs?: number | null
  protocol_url?: string | null
  discount_limit?: number | null
  floor_price_uzs?: number | null
  bid_to_floor?: number | null
  /** |ставка − стартовая цена| ≤ 0,01 сум */
  is_start_price?: boolean
  discount_from_start?: number | null
}

/** Полная строка tender_scores.csv: признаки и вклады `contribution_*` */
export type TenderRecord = Omit<TenderShort, 'top_reasons'> & Record<string, unknown>

/** Краткая карточка группы внутри лота/компании */
export interface GroupSummary {
  group_id: string
  type?: 'pair' | 'triple' | string
  members: string[]
  member_names?: string[]
  score: number | null
  n_shared_tenders?: number | null
  cover_lots?: string[]
  components?: Record<string, number>
  evidence?: string[]
}

/** GET /tenders/{id} */
export interface TenderDetail {
  tender: TenderRecord
  risk_score: number | null
  risk_level: RiskLevel
  top_reasons: string[]
  reasons?: { text: string; url?: string | null }[]
  explanation: Contribution[]
  bids: Bid[]
  title?: string | null
  customer_name?: string | null
  starting_price_uzs?: number | null
  protocol_url?: string | null
  source_url?: string | null
  winner_name?: string | null
  group?: GroupSummary | null
  insufficient_data?: boolean
  /** Шкала UzBrias v1.1: сработавшие проверки и покрытие (из 21) */
  checks?: { fired: string[]; computed?: number | null; total: number; groups: Record<string, number | null> }
}

/** Совместный лот группы */
export interface SharedTender {
  tender_id: string
  title?: string | null
  customer_name?: string | null
  procuring_entity?: string | null
  region?: string | null
  announce_date?: string | null
  starting_price_uzs?: number | null
  estimated_price?: number | null
  winning_bid?: number | null
  winner_id?: string | null
  winner_name?: string | null
  n_bidders?: number | null
  risk_score?: number | null
  risk_level?: RiskLevel | null
  protocol_url?: string | null
  source_url?: string | null
  /** победитель и участник со ставкой на старте — оба из группы */
  directed_cover?: boolean
  /** состав участников лота — ровно эта группа */
  exact_field?: boolean
}

/** Элемент GET /groups и GET /groups/{id} */
export interface CartelGroup {
  group_id: string
  rank?: number
  type?: 'pair' | 'triple' | string
  members: string[]
  member_names?: string[]
  members_info?: { company_id: string; name: string; region?: string | null }[]
  score: number | null
  coalition_score?: number | null
  components?: Record<string, number>
  n_shared_tenders: number | null
  n_informative?: number | null
  evidence: string[]
  evidence_plain?: string[]
  cover_lots?: string[]
  exact_buyer_count?: number
  exact_winner_count?: number
  screens?: Record<string, number | null>
  /** выход ML-модели по группе (объект ядра) или null */
  ml?: unknown
  shared_tenders?: SharedTender[]
  [key: string]: unknown
}

/** GET /groups/graph */
export interface GroupGraph {
  groups: { group_id: string; rank: number; type?: string; score: number | null; members: string[]; n_shared_tenders?: number | null }[]
  nodes: {
    id: string
    name: string
    region?: string | null
    risk_score?: number | null
    n_bids?: number | null
    n_wins?: number | null
    groups: string[]
    top_group: string
  }[]
  edges: { source: string; target: string; weight: number; groups: string[] }[]
}

export interface Company {
  company_id: string
  name?: string | null
  risk_score?: number | null
  n_bids?: number | null
  n_wins?: number | null
  n_scored?: number | null
  win_rate?: number | null
  group_id?: string | null
  region?: string | null
  registration_date?: string | null
  address?: string | null
  registry_verified?: boolean | null
  source_url?: string | null
  location_source_url?: string | null
  location_source_type?: string | null
  location_status?: string | null
  location_notes?: string | null
  [key: string]: unknown
}

/** Строка GET /companies */
export interface CompanyShort {
  company_id: string
  name?: string | null
  region?: string | null
  risk_score?: number | null
  n_bids?: number | null
  n_wins?: number | null
  n_scored?: number | null
  win_rate?: number | null
  group_id?: string | null
  n_groups_positive?: number
}

export interface CompanyList {
  total: number
  items: CompanyShort[]
}

/** Строка истории участия: заявка + атрибуты лота */
export interface HistoryRow extends Bid {
  announce_date?: string | null
  published_date?: string | null
  title?: string | null
  region?: string | null
  category?: string | null
  procuring_entity?: string | null
  estimated_price?: number | null
  risk_score?: number | null
  risk_level?: RiskLevel | null
  source_url?: string | null
}

/** GET /companies/{id} */
export interface CompanyDetail {
  company: Company
  group: CartelGroup | null
  groups?: GroupSummary[]
  history: HistoryRow[]
}

/** Строка бенчмарка по стране (benchmark_by_country / group_kfold_by_country) */
export interface CountryRow {
  country: string
  country_ru?: string
  method: string | null
  method_ru?: string | null
  n_test?: number | null
  positives?: number | null
  prevalence?: number | null
  status?: string
  reason?: string | null
  roc_auc?: number | null
  pr_auc?: number | null
  precision_at_50?: number | null
  precision_at_100?: number | null
  f1?: number | null
}

/** metrics.json + поля, которые добавляет API для реальных данных */
export interface Metrics {
  best_model?: string
  deployment_model?: string
  deployment_rationale?: string
  selection_metric?: string
  aggregation?: string
  models?: Record<string, Record<string, number>>
  features?: string[]
  source?: string
  unit?: string
  group_kfold_method?: string
  benchmark_by_country?: CountryRow[]
  group_kfold_by_country?: CountryRow[]
  distribution_shift?: Record<string, Record<string, { reference_median?: number; uz_median?: number; ks?: number; uz_n?: number }>>
  uzbekistan?: {
    labels_available: boolean
    note?: string
    n_catalog?: number
    n_scored?: number
    ml_triples?: number
    weights?: Record<string, number>
    thresholds?: { medium: number; high: number }
    [key: string]: unknown
  }
  uzbekistan_ml_note?: string
  [key: string]: unknown
}

/** POST /score */
export interface ScoredTender extends Record<string, unknown> {
  tender_id: string
  risk_score: number | null
  risk_level: RiskLevel
  top_reasons: string[]
  explanation?: Contribution[]
}

export interface ScoreResult {
  n_tenders: number
  by_level: Partial<Record<RiskLevel, number>>
  items: ScoredTender[]
}

/* --- агент инспектора (/agent/chat/stream) --- */

export interface AgentMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AgentToolCall {
  name: string
  input: Record<string, unknown>
  summary: string
}

export interface AgentDone {
  answer: string
  tool_calls: AgentToolCall[]
  sources: string[]
  model?: string | null
  usage?: Record<string, number> | null
}

export type AgentEvent =
  | { type: 'text'; text: string }
  | ({ type: 'tool_call' } & AgentToolCall)
  | ({ type: 'done' } & AgentDone)
  | { type: 'error'; status: number; detail: string }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}
