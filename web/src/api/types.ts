/**
 * Типы ответов FastAPI (`app/api.py`). Поля помечены как необязательные там,
 * где бэкенд может их не вернуть (колонки зависят от артефактов пайплайна).
 */

export type RiskLevel = 'low' | 'medium' | 'high'

export interface Health {
  status: 'ok' | 'no_artifacts' | string
  artifacts: string
  n_tenders: number
  n_companies: number
  n_groups: number
}

/** Строка из GET /tenders */
export interface TenderShort {
  tender_id: string
  procuring_entity?: string | null
  region?: string | null
  category?: string | null
  announce_date?: string | null
  estimated_price?: number | null
  n_bidders?: number | null
  winner_id?: string | null
  winning_bid?: number | null
  risk_score: number
  risk_level: RiskLevel
  top_reasons: string[]
}

export interface TenderList {
  total: number
  items: TenderShort[]
}

export interface TenderQuery {
  risk_level?: RiskLevel
  region?: string
  category?: string
  min_score?: number
  limit?: number
  offset?: number
}

/** Вклад признака (explanations.json) */
export interface Contribution {
  feature: string
  value?: number | string | null
  contribution?: number | null
  text?: string | null
}

export interface Bid {
  tender_id: string
  bidder_id: string
  bidder_name?: string
  bid_amount: number
  is_winner: number
  submit_time?: string | null
}

/** Полная строка tender_scores.csv (+ атрибуты из data/tenders.csv) */
export type TenderRecord = Omit<TenderShort, 'top_reasons'> & Record<string, unknown>

/** GET /tenders/{id} */
export interface TenderDetail {
  tender: TenderRecord
  risk_score: number
  risk_level: RiskLevel
  top_reasons: string[]
  explanation: Contribution[]
  bids: Bid[]
}

export interface CartelGroup {
  group_id: string
  members: string[]
  member_names?: string[]
  score: number | null
  n_shared_tenders: number | null
  evidence: string[]
  [key: string]: unknown
}

export interface Company {
  company_id: string
  name?: string | null
  risk_score?: number | null
  n_bids?: number | null
  n_wins?: number | null
  win_rate?: number | null
  group_id?: string | null
  region?: string | null
  registration_date?: string | null
  director?: string | null
  address?: string | null
  phone?: string | null
  [key: string]: unknown
}

/** Строка истории участия: ставка + атрибуты тендера */
export interface HistoryRow {
  tender_id: string
  bidder_id: string
  bid_amount: number
  is_winner: number
  submit_time?: string | null
  announce_date?: string | null
  region?: string | null
  category?: string | null
  procuring_entity?: string | null
  estimated_price?: number | null
  risk_score?: number | null
  risk_level?: RiskLevel | null
}

/** GET /companies/{id} */
export interface CompanyDetail {
  company: Company
  group: CartelGroup | null
  history: HistoryRow[]
}

/** metrics.json — структура задаётся ядром, поэтому читаем гибко */
export type Metrics = Record<string, unknown>

/** POST /score */
export interface ScoredTender extends Record<string, unknown> {
  tender_id: string
  risk_score: number
  risk_level: RiskLevel
  top_reasons: string[]
  explanation?: Contribution[]
}

export interface ScoreResult {
  n_tenders: number
  by_level: Partial<Record<RiskLevel, number>>
  items: ScoredTender[]
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}
