/**
 * Детерминированная синтетика для режима VITE_USE_MOCKS=1.
 * Повторяет логику bidrig/synth.py в упрощённом виде: 150 компаний, 5 картелей
 * (ротация побед, прикрывающие заявки, аффилированность), честная конкуренция как шум.
 * Формы данных совпадают с ответами app/api.py.
 */
import type {
  Bid,
  CartelGroup,
  Company,
  Contribution,
  Metrics,
  RiskLevel,
  TenderRecord,
} from '@/api/types'

function mulberry32(seed: number) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const rnd = mulberry32(2026)
const uniform = (a: number, b: number) => a + (b - a) * rnd()
const int = (n: number) => Math.floor(rnd() * n)
const normal = (mu = 0, sd = 1) => {
  const u = Math.max(rnd(), 1e-9)
  const v = rnd()
  return mu + sd * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v)
}
function sample<T>(xs: readonly T[], k: number): T[] {
  const copy = [...xs]
  const out: T[] = []
  while (out.length < k && copy.length) out.push(copy.splice(int(copy.length), 1)[0])
  return out
}

export const REGIONS = [
  'Ташкент',
  'Самаркандская область',
  'Ферганская область',
  'Бухарская область',
  'Андижанская область',
] as const
export const CATEGORIES = ['Строительство', 'Медикаменты', 'Продукты питания', 'ИТ', 'Мебель', 'ГСМ', 'Транспорт'] as const
const MEDIAN = [1200, 280, 140, 340, 125, 220, 490].map((x) => x * 1_000_000)
const NAMES = ['Zarafshon', 'Ipak', 'Turon', 'Atlas', 'Chinor', 'Samar', 'Ziyo']

const N_COMPANIES = 150
const N_TENDERS = 1800

// ---------- компании и картели ----------
const companyIds = Array.from({ length: N_COMPANIES }, (_, i) => `C${String(i + 1).padStart(4, '0')}`)
const home = companyIds.map(() => int(5))
const sector = companyIds.map(() => int(7))
const perm = sample(companyIds.map((_, i) => i), 23)
const cartels = [perm.slice(0, 5), perm.slice(5, 9), perm.slice(9, 14), perm.slice(14, 18), perm.slice(18, 23)]
cartels.forEach((members, g) => members.forEach((m) => ((home[m] = g), (sector[m] = g))))

export const companiesRaw: Company[] = companyIds.map((id, i) => ({
  company_id: id,
  name: `ООО «${NAMES[sector[i]]} ${i + 101}»`,
  region: REGIONS[home[i]],
  registration_date: new Date(Date.UTC(2005, 0, 1) + int(6200) * 864e5).toISOString().slice(0, 10),
  director: `Директор ${i + 101}`,
  address: `${REGIONS[home[i]]}, ул. Навои, ${i + 1}`,
  phone: `+998 00 ${i + 1000000}`,
}))
const sharedCol = ['address', 'director', 'phone', 'address', 'director'] as const
cartels.forEach((members, g) => {
  const col = sharedCol[g]
  members.slice(1, 3).forEach((m) => (companiesRaw[m][col] = companiesRaw[members[0]][col]))
})
const cartelOf = new Map<number, number>()
cartels.forEach((members, g) => members.forEach((m) => cartelOf.set(m, g)))

// ---------- тендеры и ставки ----------
const FEATURE_TEXT: Record<string, (v: number) => string> = {
  bid_cv: (v) => `Разброс ставок ${(v * 100).toFixed(1)}% — заметно ниже нормы для категории`,
  bid_spread: (v) => `Разница между крайними ставками всего ${(v * 100).toFixed(1)}%`,
  relative_distance: (v) => `Победитель оторван от остальных: RD = ${v.toFixed(2)} (норма около 1)`,
  winning_price_ratio: (v) => `Победная цена — ${(v * 100).toFixed(0)}% от ожидаемой, снижения почти нет`,
  first_second_gap: (v) => `Отрыв 1-й и 2-й ставки ${(v * 100).toFixed(1)}% — типично для прикрывающих заявок`,
  affiliated_share: (v) => `${(v * 100).toFixed(0)}% участников связаны общим директором, адресом или телефоном`,
  submission_span_minutes: (v) => `Все заявки поданы в течение ${v.toFixed(0)} мин`,
  market_rotation: (v) => `Победители на рынке заказчика чередуются по кругу (индекс ротации ${v.toFixed(2)})`,
  max_pair_frequency: (v) => `Пара участников встречается вместе в ${(v * 100).toFixed(0)}% своих торгов`,
  n_bidders: (v) => `Всего ${v.toFixed(0)} участника — конкуренция ограничена`,
  chronic_loser_share: (v) => `${(v * 100).toFixed(0)}% участников — «вечные проигравшие»`,
}

export const tenders: TenderRecord[] = []
export const bids: Bid[] = []
export const explanations: Record<string, Contribution[]> = {}
export const reasons: Record<string, string[]> = {}
const rotations = [0, 0, 0, 0, 0]

function level(score: number): RiskLevel {
  return score >= 0.7 ? 'high' : score >= 0.4 ? 'medium' : 'low'
}

/** Скрининги + псевдо-SHAP по набору ставок одного тендера. Используется и для POST /score. */
export function screenTender(
  amounts: number[],
  minutes: number[],
  estimate: number | null,
  affiliated: number,
  rotation: number,
  pairFreq: number,
) {
  const sorted = [...amounts].sort((a, b) => a - b)
  const n = amounts.length
  const mean = amounts.reduce((s, x) => s + x, 0) / n
  const sd = n > 1 ? Math.sqrt(amounts.reduce((s, x) => s + (x - mean) ** 2, 0) / (n - 1)) : 0
  const losers = sorted.slice(1)
  const lm = losers.reduce((s, x) => s + x, 0) / Math.max(losers.length, 1)
  const lsd = losers.length > 1 ? Math.sqrt(losers.reduce((s, x) => s + (x - lm) ** 2, 0) / (losers.length - 1)) : 0
  const gap = n > 1 ? sorted[1] - sorted[0] : 0
  const f: Record<string, number> = {
    bid_cv: n > 1 ? sd / mean : 0,
    bid_spread: (sorted[n - 1] - sorted[0]) / sorted[0],
    relative_distance: lsd > 0 ? gap / lsd : 0,
    winning_price_ratio: estimate ? sorted[0] / estimate : 1,
    first_second_gap: gap / sorted[0],
    n_bidders: n,
    affiliated_share: affiliated,
    submission_span_minutes: Math.max(...minutes) - Math.min(...minutes),
    market_rotation: rotation,
    max_pair_frequency: pairFreq,
    chronic_loser_share: Math.min(1, pairFreq * 0.8),
  }
  // вклады: знак «+» — в сторону сговора
  const c: Record<string, number> = {
    bid_cv: (0.05 - f.bid_cv) * 6,
    bid_spread: (0.15 - f.bid_spread) * 1.6,
    relative_distance: Math.min(f.relative_distance - 1.5, 4) * 0.08,
    winning_price_ratio: (f.winning_price_ratio - 0.88) * 2.2,
    first_second_gap: f.n_bidders > 1 && f.first_second_gap > 0.025 && f.first_second_gap < 0.16 ? 0.22 : -0.08,
    n_bidders: (4 - f.n_bidders) * 0.05,
    affiliated_share: f.affiliated_share * 0.9 - 0.04,
    submission_span_minutes: f.submission_span_minutes < 90 ? 0.28 : -0.06,
    market_rotation: (f.market_rotation - 0.15) * 1.3,
    max_pair_frequency: (f.max_pair_frequency - 0.2) * 1.1,
    chronic_loser_share: (f.chronic_loser_share - 0.12) * 0.5,
  }
  const raw = Object.values(c).reduce((s, x) => s + x, 0) - 0.55
  const score = 1 / (1 + Math.exp(-raw * 2.4))
  const top = Object.entries(c)
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
    .slice(0, 5)
    .map(([feature, contribution]) => ({
      feature,
      value: Number(f[feature].toFixed(4)),
      contribution: Number(contribution.toFixed(4)),
      text:
        contribution > 0
          ? FEATURE_TEXT[feature](f[feature])
          : `Признак «${feature}» в норме (${Number(f[feature].toFixed(3))}) — снижает риск`,
    }))
  const why = top.filter((t) => t.contribution > 0).map((t) => t.text)
  return { features: f, score: Math.min(0.995, Math.max(0.005, score)), explanation: top, reasons: why }
}

for (let i = 0; i < N_TENDERS; i++) {
  const tid = `T${String(i + 1).padStart(5, '0')}`
  const date = new Date(Date.UTC(2023, 0, 1) + Math.floor(i / 2) * 864e5)
  const g = int(5)
  const active = rnd() < 0.24
  const region = active && rnd() < 0.8 ? g : int(5)
  const cat = active ? g : int(7)
  const buyer = int(8)
  const entity = `Заказчик ${region + 1}-${String(buyer + 1).padStart(2, '0')}`
  const estimated = Math.round((MEDIAN[cat] * Math.exp(normal(0, 0.6)) * (1 + i * 0.0001)) / 1000) * 1000

  let participants: number[]
  let ratios: number[]
  let affiliated = 0
  let rotation = 0
  let pairFreq = uniform(0, 0.25)
  let minutes: number[]

  if (active) {
    const members = cartels[g]
    const leader = members[rotations[g]++ % members.length]
    const covers = sample(members.filter((m) => m !== leader), Math.min(members.length - 1, 1 + int(3)))
    const outsiders = sample(
      companyIds.map((_, k) => k).filter((k) => !cartelOf.has(k)),
      int(2),
    )
    participants = [leader, ...covers, ...outsiders]
    const base = uniform(0.93, 0.995)
    const margin = uniform(0.04, 0.13)
    ratios = participants.map((p, j) =>
      j === 0 ? base : cartelOf.get(p) === g ? base * (1 + Math.min(0.15, Math.max(0.03, normal(margin, 0.01)))) : base + uniform(0.01, 0.08),
    )
    affiliated = Math.min(1, (2 + int(2)) / participants.length)
    rotation = uniform(0.35, 0.8)
    pairFreq = uniform(0.4, 0.85)
    const close = int(4000)
    minutes = participants.map((p) => (cartelOf.get(p) === g && rnd() < 0.6 ? close + int(12) : int(3 * 1440)))
  } else {
    const n = 3 + int(5)
    participants = sample(companyIds.map((_, k) => k), n)
    ratios = participants.map(() => Math.max(0.6, normal(0.89, 0.07)))
    affiliated = rnd() < 0.08 ? 0.4 : 0
    rotation = uniform(0, 0.25)
    minutes = participants.map(() => int(3 * 1440))
    if (rnd() < 0.05) minutes = participants.map(() => int(80)) // подозрительно, но честно
  }

  const amounts = ratios.map((r) => Math.round((estimated * r) / 100) * 100)
  const winIdx = amounts.indexOf(Math.min(...amounts))
  const start = date.getTime() + (3 + int(6)) * 864e5 + 8 * 36e5
  participants.forEach((p, j) =>
    bids.push({
      tender_id: tid,
      bidder_id: companyIds[p],
      bid_amount: amounts[j],
      is_winner: j === winIdx ? 1 : 0,
      submit_time: new Date(start + minutes[j] * 6e4).toISOString().slice(0, 19),
    }),
  )
  const s = screenTender(amounts, minutes, estimated, affiliated, rotation, pairFreq)
  const noise = normal(0, 0.06)
  const score = Math.min(0.995, Math.max(0.005, s.score + noise))
  explanations[tid] = s.explanation
  reasons[tid] = s.reasons
  tenders.push({
    tender_id: tid,
    procuring_entity: entity,
    region: REGIONS[region],
    category: CATEGORIES[cat],
    announce_date: date.toISOString().slice(0, 10),
    estimated_price: estimated,
    n_bidders: participants.length,
    winner_id: companyIds[participants[winIdx]],
    winning_bid: amounts[winIdx],
    ...Object.fromEntries(Object.entries(s.features).map(([k, v]) => [k, Number(v.toFixed(4))])),
    risk_score: Number(score.toFixed(4)),
    risk_level: level(score),
  })
}
tenders.sort((a, b) => b.risk_score - a.risk_score)

// ---------- компании: скоры ----------
const tenderById = new Map(tenders.map((t) => [t.tender_id, t]))
export const bidsByCompany = new Map<string, Bid[]>()
export const bidsByTender = new Map<string, Bid[]>()
for (const b of bids) {
  ;(bidsByCompany.get(b.bidder_id) ?? bidsByCompany.set(b.bidder_id, []).get(b.bidder_id)!).push(b)
  ;(bidsByTender.get(b.tender_id) ?? bidsByTender.set(b.tender_id, []).get(b.tender_id)!).push(b)
}

export const companies: Company[] = companiesRaw
  .map((c, i) => {
    const mine = bidsByCompany.get(c.company_id) ?? []
    const wins = mine.filter((b) => b.is_winner).length
    const meanRisk = mine.length
      ? mine.reduce((s, b) => s + (tenderById.get(b.tender_id)?.risk_score ?? 0), 0) / mine.length
      : 0
    const g = cartelOf.get(i)
    return {
      ...c,
      risk_score: Number(Math.min(0.99, meanRisk * 1.15).toFixed(4)),
      n_bids: mine.length,
      n_wins: wins,
      win_rate: mine.length ? Number((wins / mine.length).toFixed(4)) : 0,
      group_id: g === undefined ? '' : `G0${g + 1}`,
    }
  })
  .sort((a, b) => (b.risk_score ?? 0) - (a.risk_score ?? 0))
export const companyById = new Map(companies.map((c) => [c.company_id, c]))

// ---------- группы ----------
const EVIDENCE_SHARED: Record<string, string> = {
  address: 'общий юридический адрес',
  director: 'общий директор',
  phone: 'общий телефон',
}
export const groups: CartelGroup[] = cartels
  .map((members, g) => {
    const ids = members.map((m) => companyIds[m])
    const tset = new Map<string, number>()
    ids.forEach((id) => (bidsByCompany.get(id) ?? []).forEach((b) => tset.set(b.tender_id, (tset.get(b.tender_id) ?? 0) + 1)))
    const shared = [...tset.values()].filter((v) => v >= 2).length
    const wins = ids.map((id) => (bidsByCompany.get(id) ?? []).filter((b) => b.is_winner).length)
    const totalWins = wins.reduce((s, x) => s + x, 0)
    return {
      group_id: `G0${g + 1}`,
      members: ids,
      score: Number((0.92 - g * 0.07 + uniform(-0.02, 0.02)).toFixed(3)),
      n_shared_tenders: shared,
      evidence: [
        `Участники вместе подавали заявки на ${shared} тендерах; внутри группы победы распределены почти поровну (${wins.join(' / ')})`,
        `Проигрывающие ставки членов группы выше победной на 4–13% с разбросом менее 1 п.п. — признак прикрывающих заявок`,
        `${ids.slice(0, 3).join(', ')}: ${EVIDENCE_SHARED[sharedCol[g]]}`,
        `${Math.round((totalWins / Math.max(1, shared)) * 100)}% совместных тендеров выиграл кто-то из группы`,
      ],
    }
  })
  .sort((a, b) => (b.score ?? 0) - (a.score ?? 0))

// ---------- метрики ----------
const importance: Record<string, number> = {
  bid_cv: 0.21,
  first_second_gap: 0.16,
  market_rotation: 0.14,
  max_pair_frequency: 0.12,
  affiliated_share: 0.09,
  submission_span_minutes: 0.08,
  relative_distance: 0.07,
  winning_price_ratio: 0.05,
  bid_spread: 0.04,
  n_bidders: 0.02,
  chronic_loser_share: 0.02,
}

export const metrics: Metrics = {
  best_model: 'gradient_boosting',
  selection_metric: 'validation average precision',
  split: {
    train: { n: 1080, positives: 259, prevalence: 0.24, start: '2023-01-01', end: '2024-06-24' },
    validation: { n: 360, positives: 86, prevalence: 0.239, start: '2024-06-25', end: '2024-12-20' },
    test: { n: 360, positives: 88, prevalence: 0.244, start: '2024-12-21', end: '2025-06-17' },
  },
  validation: {
    rule_based: { roc_auc: 0.83, pr_auc: 0.61, precision_at_50: 0.8, precision_at_100: 0.66, f1: 0.63, threshold: 0.33 },
    isolation_forest: { roc_auc: 0.72, pr_auc: 0.4, precision_at_50: 0.46, precision_at_100: 0.42, f1: 0.5, threshold: 0.44 },
    gradient_boosting: { roc_auc: 0.94, pr_auc: 0.84, precision_at_50: 0.96, precision_at_100: 0.8, f1: 0.76, threshold: 0.42 },
  },
  models: {
    rule_based: { roc_auc: 0.842, pr_auc: 0.688, precision_at_50: 0.84, precision_at_100: 0.77, f1: 0.664, threshold: 0.33 },
    isolation_forest: { roc_auc: 0.713, pr_auc: 0.452, precision_at_50: 0.58, precision_at_100: 0.51, f1: 0.471, threshold: 0.44 },
    gradient_boosting: { roc_auc: 0.934, pr_auc: 0.861, precision_at_50: 0.96, precision_at_100: 0.91, f1: 0.812, threshold: 0.42 },
  },
  pr_auc_definition: 'average_precision',
  precision_at_k_denominator: 'min(k, n_test)',
  feature_importance: importance,
  importance_method: 'mean_absolute_TreeSHAP_on_test (mock)',
  seed: 2026,
}
