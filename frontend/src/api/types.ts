/**
 * Типы ответов FastAPI (`app/api.py`). Все числа приходят из API; `null` значит «нет данных»
 * и в интерфейсе показывается словами, никогда не как 0.
 */

export type Level = 'urgent' | 'high' | 'medium' | 'low'
export type RiskLevel = Level | 'insufficient_data'
export type Phase = 'during' | 'after'
export type L10n = { ru: string; uz: string }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export interface Health {
  status: 'ok' | 'no_artifacts' | string
  artifacts: string
  n_tenders: number
  n_companies: number
  n_groups: number
  source?: 'real' | 'synthetic' | 'committee' | 'synth' | null
  n_scored?: number | null
  generated_at?: string | null
}

export interface TenderShort {
  tender_id: string
  lot_number?: string | null
  title?: string | null
  customer_name?: string | null
  customer_stir?: string | null
  region?: string | null
  category?: string | null
  published_date?: string | null
  award_date?: string | null
  starting_price_uzs?: number | null
  winning_price_uzs?: number | null
  n_bidders?: number | null
  winner_id?: string | null
  winner_stir?: string | null
  winner_name?: string | null
  protocol_url?: string | null
  source_url?: string | null
  risk_score: number | null
  risk_level: RiskLevel
  top_reasons: string[]
  score_during?: number | null
  score_after?: number | null
  checks_during?: string | null
  checks_after?: string | null
  computed_during?: number | null
  computed_after?: number | null
  ml_score?: number | null
  ml_points?: number | null
  rules_points?: number | null
}

export interface TenderList {
  total: number
  items: TenderShort[]
  hidden_insufficient?: number
  levels?: Partial<Record<RiskLevel, number>>
}

export interface TenderQuery {
  level?: string
  region?: string
  category?: string
  customer?: string
  date_from?: string
  date_to?: string
  min_price?: number
  max_price?: number
  q?: string
  sort?: 'score' | 'price' | 'date'
  order?: 'asc' | 'desc'
  limit?: number
  offset?: number
}

export interface Facets {
  regions: string[]
  categories: string[]
  levels: RiskLevel[]
  date_range: [string, string] | null
  price_range: [number, number] | null
}

export interface HistogramBin {
  from: number
  to: number
  count: number
  level: Level
}

export interface Overview {
  n_lots: number
  n_scored: number
  n_queue: number
  queue_levels: Level[]
  n_urgent: number
  levels: Record<Level, number>
  checks_computed_share: number | null
  n_checks: number
  generated_at: string | null
  period: [string, string] | null
  dataset: string | null
  histogram: HistogramBin[]
  top: TenderShort[]
}

export interface ApiCheck {
  id: string
  phase: Phase
  status: 'fired' | 'clear' | 'na'
  points: number
  max: number
  title_uz?: string
  title_ru?: string
  law?: string
  source?: string
  reason?: string | null
  why?: string | null
  evidence?: Record<string, unknown>
}

/** Подпись на двух языках (бэкенд отдаёт обе). */
export interface L2 {
  uz: string
  ru: string
}
/** Ячейка таблицы деталей: строка, подпись L2 или {v, hl} — hl=true значит «дало срабатывание». */
export type DetailCell = string | L2 | { v: string | L2; hl?: boolean; link?: string }

/** GET /tenders/{id}/checks/{cid} — исходные записи за одной проверкой. */
export interface CheckDetail {
  tender_id: string
  id: string
  status: 'fired' | 'clear' | 'na'
  points?: number
  max?: number
  title: L2
  law?: string | null
  reason?: string | null
  why?: string | null
  facts: { k: L2; v: string; hl?: boolean }[]
  tables: { title: L2; cols: L2[]; rows: DetailCell[][] }[]
  text?: { title: L2; body: string }
  note?: L2 | null
  source?: L2 | null
  full: boolean
}

export interface Bid {
  tender_id: string
  bidder_id: string
  bidder_name?: string | null
  bid_amount: number
  is_winner: number
  is_reserve?: number
  is_disqualified?: number
  submitted_at?: string | null
  is_start_price?: boolean
  discount_from_start?: number | null
}

export interface ShapItem {
  feature: string
  value: number | null
  contribution: number
  name: L10n
}

export interface MlCriterion {
  feature: string
  name: L10n
  value: number | null
  cartel_median: number | null
  competitive_median: number | null
  closer_to: 'cartel' | 'competitive' | null
  shap: number
  points: number
  why: L10n
}

export interface MlSignal {
  criteria: {
    points_max: number
    points: number
    base_points: number
    other_points: number
    n_other_features: number
    criteria: MlCriterion[]
  }
  score: number
  members: string[]
  member_names: string[]
  n_lots: number
  base_log_odds: number
  remaining_log_odds: number
  top_shap: ShapItem[]
}

export interface FinalScore {
  score: number | null
  level: RiskLevel
  level_name: L10n | null
  rules_points: number | null
  ml_points: number | null
  ml_max: number
  rules_score: number
  ml_min_lots: number
}

export interface LotCoverage {
  computed: number
  total: number
  missing: { id: string; why?: string | null; source?: string | null; source_name?: L10n | null; title: L10n }[]
}

export interface GroupSummary {
  group_id: string
  type?: string
  members: string[]
  member_names?: string[]
  score: number | null
  n_shared_tenders?: number | null
  evidence?: string[]
}

export interface TenderDetail {
  tender: TenderShort & Record<string, unknown>
  risk_score: number | null
  risk_level: RiskLevel
  bids: Bid[]
  title?: string | null
  customer_name?: string | null
  starting_price_uzs?: number | null
  protocol_url?: string | null
  source_url?: string | null
  winner_name?: string | null
  group?: GroupSummary | null
  score_during?: number | null
  score_after?: number | null
  checks: ApiCheck[]
  final: FinalScore
  ml: MlSignal | null
  coverage: LotCoverage
}

export interface ExplainReason {
  id: string
  phase: Phase
  phase_name: string
  points: number
  max: number
  title: string
  reason: string
  law: string
  url?: string | null
}

export interface ExplainText {
  headings: [string, string, string, string]
  short: string
  why: ExplainReason[]
  ml: string | null
  check: string[]
  limits: string[]
  text: string
}

export interface TenderExplain {
  tender_id: string
  score_during: number
  score_after: number
  method: 'template'
  protocol_url?: string | null
  fired: string[]
  not_computed: string[]
  ru: ExplainText
  uz: ExplainText
}

/* --- методика --- */

export interface ScaleCheck {
  id: string
  group: 'A' | 'B' | 'C' | 'D'
  phase: Phase
  points: number
  title: L10n
  law: string
  source: string
  source_name: L10n
  computed: number | null
  fired: number | null
  rate: number | null
  enabled?: boolean
  status: 'works' | 'waits_for_data' | 'off' | null
}

export interface MetricRow {
  roc_auc: number | null
  pr_auc: number | null
  precision_at_50: number | null
  precision_at_100: number | null
}

export interface ModelCountry {
  country: string
  name: L10n
  n_rows: number | null
  positives: number | null
  prevalence: number | null
  n_train: number | null
  methods: Record<string, MetricRow>
  within_country: { n_test: number | null; methods: Record<string, MetricRow> } | null
  within_country_reason?: string | null
}

export interface ModelCard {
  id: string
  name: L10n
  task: L10n
  algorithm: {
    name: string
    params: Record<string, number | string | null>
    features: number
    feature_names: ({ id: string } & L10n)[]
    explain: string
  }
  data: {
    source: string | null
    label: string | null
    unit: string | null
    n_rows: number | null
    positives: number | null
    countries: string[]
    period: string | null
  }
  validation: { method: string; aggregation: string | null; group_kfold: string | null }
  macro: Record<string, MetricRow>
  countries: ModelCountry[]
  methods: Record<string, L10n>
  deployment_model: string | null
  effect: { points: number; min_joint_lots: number; lots_with_signal: number | null; n_lots: number | null; applied: boolean | null }
}

export interface Methodology {
  scale: {
    checks: ScaleCheck[]
    groups: Record<string, L10n>
    phases: Record<Phase, L10n & { n_checks: number; points: number }>
    levels: { id: Level; min: number; name: L10n }[]
    ml_points: number
    formula: L10n
    dataset: string | null
    customized?: boolean
  }
  models: ModelCard[]
  coverage: {
    dataset: string | null
    source: string | null
    n_lots: number
    n_bids: number | null
    n_companies: number
    period: [string, string] | null
    generated_at: string | null
    checks_computed_share: number | null
    n_checks: number
    labels_available: boolean
  }
  limitations: {
    labels_available: boolean
    training_countries: string[]
    distribution_shift: Record<string, { median_ks: number | null; n_features: number }> | null
    lots_with_ml: number | null
    n_lots: number | null
    dataset: string | null
  }
}

/* --- группы и компании --- */

export interface SharedTender {
  tender_id: string
  title?: string | null
  customer_name?: string | null
  region?: string | null
  starting_price_uzs?: number | null
  winner_id?: string | null
  winner_name?: string | null
  n_bidders?: number | null
  risk_score?: number | null
  risk_level?: RiskLevel | null
}

export interface CartelGroup {
  group_id: string
  rank?: number
  type?: 'pair' | 'triple' | string
  members: string[]
  member_names?: string[]
  members_info?: { company_id: string; name: string; region?: string | null }[]
  score: number | null
  n_shared_tenders: number | null
  evidence: string[]
  evidence_plain?: string[]
  shared_tenders?: SharedTender[]
}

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

export interface CompanyShort {
  company_id: string
  name?: string | null
  region?: string | null
  risk_score?: number | null
  n_bids?: number | null
  n_wins?: number | null
  win_rate?: number | null
  group_id?: string | null
  n_groups_positive?: number
}

export interface CompanyList {
  total: number
  items: CompanyShort[]
}

export interface HistoryRow {
  tender_id: string
  title?: string | null
  region?: string | null
  category?: string | null
  bid_amount?: number | null
  is_winner?: number
  is_disqualified?: number
  submitted_at?: string | null
  risk_score?: number | null
  risk_level?: RiskLevel | null
  lot_number?: string | null
  customer_name?: string | null
  procuring_entity?: string | null
  award_date?: string | null
  published_date?: string | null
  starting_price_uzs?: number | null
  checks_during?: string | null
  checks_after?: string | null
}

export interface CompanyDetail {
  company: CompanyShort & {
    registration_date?: string | null
    charter_capital_uzs?: number | null
    address?: string | null
    status?: string | null
    max_score?: number | null
    [key: string]: unknown
  }
  groups: GroupSummary[]
  history: HistoryRow[]
}

/* --- чат инспектора (/agent/*) --- */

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
  /** llm — ответила локальная модель; templates — шаблонный режим */
  mode: 'llm' | 'templates'
  unverified: string[]
  elapsed_ms: number
  intent?: string | null
  fallback_reason?: string | null
}

export type AgentEvent =
  | { type: 'status'; text: string }
  | { type: 'text'; text: string }
  /** кусок ответа, пока модель печатает; text потом заменяет весь показанный текст */
  | { type: 'delta'; text: string }
  | ({ type: 'tool_call' } & AgentToolCall)
  | ({ type: 'done' } & AgentDone)
  | { type: 'error'; status: number; detail: string }

export interface AgentStatus {
  /** local — модель доступна; templates — шаблонный режим (выбран или модель недоступна) */
  mode: 'local' | 'templates'
  backend: 'local' | 'templates'
  model: string
  base_url: string
  available: boolean
  latency_ms: number | null
  offline: boolean
  grounding: boolean
  classifier_loaded: boolean
  error?: string | null
}

/* --- критерии оценки (GET/PUT/DELETE /criteria) --- */

export interface CriteriaParam {
  key: string
  /** share — доля (0,7), в интерфейсе в процентах */
  kind: 'int' | 'float' | 'share'
  min: number
  max: number
  value: number
  default: number
  unit: L10n
  label: L10n
}

export interface CriteriaCheck {
  id: string
  group: 'A' | 'B' | 'C' | 'D'
  phase: Phase
  title: L10n
  law: string
  enabled: boolean
  points: number
  default_points: number
  params: CriteriaParam[]
}

export interface Criteria {
  checks: CriteriaCheck[]
  totals: Record<Phase, { points: number; n_checks: number; n_total: number }>
  max_points: number
  target: number
  customized: boolean
  updated_at: string | null
  editable: boolean
  readonly_reason: string | null
  dataset: string | null
  scored_at: string | null
  n_lots: number
  rescored?: { n_lots: number; changed: number; levels: Record<string, number>; seconds: number }
}

export interface CriteriaInput {
  checks: Record<string, { enabled: boolean; points: number }>
  params: Record<string, number>
}
