/**
 * Демо-ответы API для режима без сервера (VITE_USE_MOCKS=1). Данные выдуманы и генерируются
 * детерминированно; интерфейс показывает плашку «демо-режим». По умолчанию моки не используются.
 */
import type {
  ApiCheck,
  CartelGroup,
  CompanyDetail,
  CompanyList,
  Criteria,
  CriteriaInput,
  Facets,
  GroupGraph,
  Health,
  Level,
  Methodology,
  Overview,
  TenderDetail,
  TenderExplain,
  TenderList,
  TenderShort,
} from '@/api/types'
import { ApiError } from '@/api/types'
import { mockAgentStatus } from './agent'

type Q = Record<string, string | number | boolean | undefined | null> | undefined

let seed = 7
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
const pick = <T,>(a: T[]) => a[Math.floor(rnd() * a.length)]

const CHECKS: [string, 'during' | 'after', number, string, string][] = [
  ['A1', 'during', 8, 'Минимум участников (2)', 'Iştirokçilar soni minimal (2 ta)'],
  ['C1', 'during', 12, 'Связанные лица в лоте или комиссии', 'Lotda yoki komissiyada ózaro boğliq şaxslar'],
  ['A3', 'during', 4, 'Нереально короткий срок подачи', 'Muddat nereal darajada qisqa'],
  ['C2', 'during', 8, 'Общие телефон, адрес, e-mail, IP', 'Umumiy telefon, manzil, e-mail, IP'],
  ['A4', 'during', 8, 'Требования написаны под одну фирму', 'Talablar bitta firma uçun yozilgan'],
  ['C6', 'during', 8, 'Документы заявок в одном стиле', 'Takliflar hujjatlari óxşaş uslubda'],
  ['B4', 'during', 8, 'Стартовая цена намного выше рынка', 'Boşlanğiç narx bozordan juda qimmat'],
  ['C7', 'during', 6, 'Заявки поданы с разницей в минуты', 'Takliflar bir neça daqiqa farq bilan topşirilgan'],
  ['D1', 'during', 8, 'Новая фирма', 'Yangi firma'],
  ['D4', 'during', 4, 'В списке налоговых рисков', 'Soliq xavfi róyxatida'],
  ['D2', 'during', 4, 'Вид деятельности не соответствует предмету', 'Faoliyat turi predmetga mos emas'],
  ['D7', 'during', 8, 'Нагрузка выше возможностей фирмы', 'Imkoniyatdan ortiq yuk'],
  ['D8', 'during', 8, 'Репутация: средний балл в прошлых тендерах', 'Reputatsiya: oldingi tenderlardagi órtaça ball'],
  ['D5', 'during', 6, 'Постоянный победитель у одного заказчика', 'Doimiy ğolib: bir buyurtmaçidan qayta-qayta yutadi'],
  ['B3', 'after', 30, 'Цена выросла >10% после подписания', 'Imzodan keyin narx >10% oşgan'],
  ['C4', 'after', 25, 'Проигравший стал субподрядчиком', 'Yutqazgan iştirokçi ğolibga subpudratçi'],
  ['C8', 'after', 30, 'Участники созванивались или переписывались', 'Iştirokçilar ózaro qónğiroqlaşgan yoki yozişgan'],
  ['B5', 'after', 15, '2+ доп. соглашения или продление срока', '2+ qóşimça kelişuv yoki muddat uzaytirilgan'],
]
const LEVELS: [Level, number][] = [['urgent', 60], ['high', 40], ['medium', 20], ['low', 0]]
const levelOf = (s: number): Level => LEVELS.find(([, lo]) => s >= lo)![0]
const REGIONS = ['Самаркандская область', 'Ферганская область', 'город Ташкент', 'Навоийская область', 'Хорезмская область']
const CATS = ['Текущий ремонт', 'Капитальный ремонт', 'Строительство']
const FIRMS = Array.from({ length: 24 }, (_, i) => ({ id: String(900000100 + i * 37), name: `DEMO FIRMA ${i + 1} MÇJ` }))

interface MockLot extends TenderShort {
  checks: ApiCheck[]
  bidders: string[]
}

const LOTS: MockLot[] = Array.from({ length: 60 }, (_, i) => {
  const checks: ApiCheck[] = CHECKS.map(([id, phase, max, ru, uz]) => {
    const na = rnd() < 0.15
    const fired = !na && rnd() < (i < 8 ? 0.35 : 0.06)
    return {
      id, phase, max, title_ru: ru, title_uz: uz, law: 'DX qonuni', source: 'bids',
      status: na ? 'na' : fired ? 'fired' : 'clear', points: fired ? max : 0,
      reason: fired ? `${uz} (demo).` : null, why: na ? 'demo: no data' : null,
    }
  })
  const d = Math.min(100, checks.filter((c) => c.phase === 'during').reduce((s, c) => s + c.points, 0))
  const a = Math.min(100, checks.filter((c) => c.phase === 'after').reduce((s, c) => s + c.points, 0))
  const ml = rnd() < 0.6 ? Math.round(rnd() * 100) / 100 : null
  const rules = Math.max(d, a)
  const score = ml === null ? rules : Math.round((0.85 * rules + 15 * ml) * 10) / 10
  const price = Math.round((2 + rnd() * 40) * 1e8)
  const bidders = Array.from(new Set([pick(FIRMS).id, pick(FIRMS).id, pick(FIRMS).id]))
  const code = (ph: string) => checks.filter((c) => c.phase === ph && c.status === 'fired').map((c) => `${c.id}:${c.points}`).join(';') || null
  return {
    tender_id: `DEMO-${String(i + 1).padStart(4, '0')}`,
    lot_number: `DEMO-${String(i + 1).padStart(4, '0')}`,
    title: `Demo obyekt ${i + 1}: maktab binosini ta’mirlaş`,
    customer_name: `DEMO BUYURTMAÇI ${1 + (i % 5)}`,
    customer_stir: String(800000100 + (i % 5)),
    region: REGIONS[i % REGIONS.length],
    category: CATS[i % CATS.length],
    published_date: `2026-0${1 + (i % 9)}-0${1 + (i % 8)}`,
    award_date: `2026-0${1 + (i % 9)}-2${i % 8}`,
    starting_price_uzs: price,
    winning_price_uzs: Math.round(price * 0.97),
    n_bidders: bidders.length,
    winner_id: bidders[0],
    winner_stir: bidders[0],
    winner_name: FIRMS.find((f) => f.id === bidders[0])!.name,
    risk_score: score,
    risk_level: levelOf(score),
    top_reasons: [],
    score_during: d,
    score_after: a,
    checks_during: code('during'),
    checks_after: code('after'),
    computed_during: checks.filter((c) => c.phase === 'during' && c.status !== 'na').length,
    computed_after: checks.filter((c) => c.phase === 'after' && c.status !== 'na').length,
    ml_score: ml,
    ml_points: ml === null ? null : Math.round(15 * ml * 10) / 10,
    rules_points: ml === null ? rules : Math.round(0.85 * rules * 10) / 10,
    checks,
    bidders,
  }
}).sort((x, y) => (y.risk_score ?? 0) - (x.risk_score ?? 0))

const short = ({ checks: _c, bidders: _b, ...t }: MockLot): TenderShort => (void _c, void _b, t)
const LEVEL_NAMES: Record<Level, { ru: string; uz: string }> = {
  urgent: { ru: 'Срочно', uz: 'Şoşilinç' }, high: { ru: 'Высокий', uz: 'Yuqori' },
  medium: { ru: 'Средний', uz: 'Órta' }, low: { ru: 'Низкий', uz: 'Past' },
}

function filterLots(q: Q) {
  const g = (k: string) => (q?.[k] === undefined || q?.[k] === null ? '' : String(q[k]))
  let rows = LOTS.slice()
  const levels = g('level').split(',').filter(Boolean)
  if (levels.length) rows = rows.filter((r) => levels.includes(r.risk_level))
  if (g('region')) rows = rows.filter((r) => r.region === g('region'))
  if (g('category')) rows = rows.filter((r) => r.category === g('category'))
  if (g('customer')) rows = rows.filter((r) => `${r.customer_name} ${r.customer_stir}`.toLowerCase().includes(g('customer').toLowerCase()))
  if (g('q')) rows = rows.filter((r) => [r.tender_id, r.title, r.customer_stir, ...r.bidders].join(' ').toLowerCase().includes(g('q').toLowerCase()))
  if (g('date_from')) rows = rows.filter((r) => (r.award_date ?? '') >= g('date_from'))
  if (g('date_to')) rows = rows.filter((r) => (r.award_date ?? '') <= g('date_to'))
  if (g('min_price')) rows = rows.filter((r) => (r.starting_price_uzs ?? 0) >= Number(g('min_price')))
  if (g('max_price')) rows = rows.filter((r) => (r.starting_price_uzs ?? 0) <= Number(g('max_price')))
  const key = g('sort') === 'price' ? 'starting_price_uzs' : g('sort') === 'date' ? 'award_date' : 'risk_score'
  const dir = g('order') === 'asc' ? 1 : -1
  rows.sort((x, y) => ((x[key] ?? 0) > (y[key] ?? 0) ? dir : (x[key] ?? 0) < (y[key] ?? 0) ? -dir : 0))
  return rows
}

function tenders(q: Q): TenderList {
  const rows = filterLots(q)
  const off = Number(q?.offset ?? 0)
  const lim = Number(q?.limit ?? 100)
  const levels: Record<string, number> = {}
  rows.forEach((r) => (levels[r.risk_level] = (levels[r.risk_level] ?? 0) + 1))
  return { total: rows.length, items: rows.slice(off, off + lim).map(short), hidden_insufficient: 0, levels }
}

function tender(id: string): TenderDetail {
  const r = LOTS.find((x) => x.tender_id === id)
  if (!r) throw new ApiError(404, `Лот ${id} не найден`)
  const missing = r.checks.filter((c) => c.status === 'na')
  return {
    tender: short(r) as TenderDetail['tender'],
    risk_score: r.risk_score,
    risk_level: r.risk_level,
    title: r.title,
    customer_name: r.customer_name,
    starting_price_uzs: r.starting_price_uzs,
    protocol_url: null,
    source_url: null,
    winner_name: r.winner_name,
    group: null,
    score_during: r.score_during,
    score_after: r.score_after,
    checks: r.checks,
    bids: r.bidders.map((b, i) => ({
      tender_id: r.tender_id, bidder_id: b, bidder_name: FIRMS.find((f) => f.id === b)?.name,
      bid_amount: Math.round((r.starting_price_uzs ?? 0) * (0.97 + i * 0.01)), is_winner: i === 0 ? 1 : 0,
      submitted_at: `${r.award_date}T10:0${i}:00`, discount_from_start: 0.03 - i * 0.01,
    })),
    final: {
      score: r.risk_score, level: r.risk_level, level_name: LEVEL_NAMES[r.risk_level as Level] ?? null,
      rules_points: r.rules_points ?? null, ml_points: r.ml_points ?? null, ml_max: 15,
      rules_score: Math.max(r.score_during ?? 0, r.score_after ?? 0), ml_min_lots: 3,
    },
    ml: r.ml_score === null || r.ml_score === undefined ? null : {
      score: r.ml_score, members: r.bidders, member_names: r.bidders.map((b) => FIRMS.find((f) => f.id === b)!.name),
      n_lots: 4, base_log_odds: -1.2, remaining_log_odds: 0.1,
      // демо: баллы по критериям сходятся к ml_points
      criteria: (() => {
        const total = r.ml_points ?? 0
        const base = 0.5
        const rows = [0.6, 0.3, -0.1].map((k, j) => ({
          feature: ['median3cvbid', 'mean3RD1', 'max3Spread'][j], name: { ru: ['разброс ставок: медиана', 'разрыв между двумя лучшими ставками: среднее', 'размах ставок: максимум'][j], uz: ['takliflar tarqoqligi: mediana', 'ikki eng yaxşi taklif farqi: órtaça', 'takliflar oraliği: maksimum'][j] },
          value: [0.8, 1.4, 0.1][j], cartel_median: [3.4, 1.2, 0.05][j], competitive_median: [23.9, 0.6, 0.3][j],
          closer_to: 'cartel' as const, shap: k, points: Math.round((total - base) * k * 100) / 100,
          why: { ru: 'Демо-пояснение критерия.', uz: 'Mezonning demo izohi.' },
        }))
        const other = Math.round((total - base - rows.reduce((x, y) => x + y.points, 0)) * 100) / 100
        return { points_max: 15, points: total, base_points: base, other_points: other, n_other_features: 29, criteria: rows }
      })(),
      top_shap: [
        { feature: 'median3cvbid', value: 0.8, contribution: 0.9, name: { ru: 'разброс ставок: медиана по совместным лотам', uz: 'takliflar tarqoqligi: qóşma lotlar bóyiça mediana' } },
        { feature: 'mean3RD1', value: 1.4, contribution: 0.4, name: { ru: 'разрыв между двумя лучшими ставками: среднее', uz: 'ikki eng yaxşi taklif orasidagi farq: órtaça' } },
        { feature: 'max3Spread', value: 0.1, contribution: -0.3, name: { ru: 'размах ставок: максимум', uz: 'takliflar oraliği: maksimum' } },
      ],
    },
    coverage: {
      computed: r.checks.length - missing.length, total: r.checks.length,
      missing: missing.map((c) => ({ id: c.id, why: c.why, source: c.source, source_name: { ru: 'Заявки и протокол лота', uz: 'Takliflar va lot bayonnomasi' }, title: { ru: c.title_ru!, uz: c.title_uz! } })),
    },
  }
}

function explain(id: string): TenderExplain {
  const d = tender(id)
  const fired = d.checks.filter((c) => c.status === 'fired')
  const mk = (ru: boolean) => ({
    headings: (ru ? ['Коротко', 'Почему', 'Что проверить', 'Ограничения'] : ['Qisqaça', 'Nega', 'Nimani tekşiriş kerak', 'Çeklovlar']) as [string, string, string, string],
    short: ru ? `Демо-лот ${id}: итоговый балл ${d.final.score}.` : `Demo lot ${id}: yakuniy ball ${d.final.score}.`,
    why: fired.map((c) => ({ id: c.id, phase: c.phase, phase_name: c.phase, points: c.points, max: c.max, title: (ru ? c.title_ru : c.title_uz) ?? c.id, reason: c.reason ?? '', law: c.law ?? '—' })),
    ml: null,
    check: [ru ? 'Демо-режим: проверьте протокол лота.' : 'Demo rejim: lot bayonnomasini tekşiring.'],
    limits: [ru ? 'Данные выдуманы.' : 'Ma’lumotlar óylab topilgan.'],
    text: '',
  })
  return { tender_id: id, score_during: d.score_during ?? 0, score_after: d.score_after ?? 0, method: 'template', fired: fired.map((c) => c.id), not_computed: [], ru: mk(true), uz: mk(false) }
}

function overview(): Overview {
  const levels = { urgent: 0, high: 0, medium: 0, low: 0 } as Record<Level, number>
  LOTS.forEach((r) => (levels[r.risk_level as Level] += 1))
  return {
    n_lots: LOTS.length, n_scored: LOTS.length, queue_levels: ['urgent', 'high', 'medium'],
    n_queue: levels.urgent + levels.high + levels.medium, n_urgent: levels.urgent, levels,
    checks_computed_share: LOTS.reduce((s, r) => s + ((r.computed_during ?? 0) + (r.computed_after ?? 0)) / 18, 0) / LOTS.length,
    n_checks: 18, generated_at: '2026-12-01T09:00:00+05:00', period: ['2026-01-01', '2026-09-27'], dataset: 'mock',
    histogram: Array.from({ length: 10 }, (_, i) => ({
      from: i * 10, to: i * 10 + 10, level: levelOf(i * 10),
      count: LOTS.filter((r) => (r.risk_score ?? 0) >= i * 10 && ((r.risk_score ?? 0) < i * 10 + 10 || (i === 9 && r.risk_score === 100))).length,
    })),
    top: LOTS.slice(0, 10).map(short),
  }
}

function methodology(): Methodology {
  const row = (x: number) => ({ roc_auc: x, pr_auc: x - 0.2, precision_at_50: x - 0.05, precision_at_100: x - 0.1 })
  const countries = [['Switzerland', 'Швейцария', 'Şveytsariya'], ['Japan', 'Япония', 'Yaponiya'], ['Italy', 'Италия', 'Italiya']].map(([c, ru, uz], i) => ({
    country: c, name: { ru, uz }, n_rows: 1000 + i * 500, positives: 200 + i * 50, prevalence: 0.2, n_train: 3000,
    methods: { gradient_boosting: row(0.75 + i * 0.02), logistic_regression: row(0.74), rule_based: row(0.7) }, within_country: null,
  }))
  return {
    scale: {
      checks: CHECKS.map(([id, phase, points, ru, uz]) => ({
        id, group: id[0] as 'A', phase, points, title: { ru, uz }, law: 'DX qonuni', source: 'bids',
        source_name: { ru: 'Заявки и протокол лота', uz: 'Takliflar va lot bayonnomasi' },
        computed: LOTS.length, fired: LOTS.filter((l) => l.checks.find((c) => c.id === id)?.status === 'fired').length,
        rate: LOTS.filter((l) => l.checks.find((c) => c.id === id)?.status === 'fired').length / LOTS.length, status: 'works',
      })),
      groups: { A: { ru: 'Процедура закупки', uz: 'Xarid tartibi' }, B: { ru: 'Цена и договор', uz: 'Narx va şartnoma' }, C: { ru: 'Связи участников', uz: 'Iştirokçilar aloqalari' }, D: { ru: 'Победитель', uz: 'Ğolib' } },
      phases: { during: { ru: 'До подписания договора', uz: 'Şartnoma imzolangunça', n_checks: 14, points: 100 }, after: { ru: 'После подписания', uz: 'Imzolangandan keyin', n_checks: 4, points: 100 } },
      levels: LEVELS.map(([id, min]) => ({ id, min, name: LEVEL_NAMES[id] })),
      ml_points: 15,
      formula: { ru: 'Демо: балл = правила × 0,85 + ML × 15.', uz: 'Demo: ball = qoidalar × 0,85 + ML × 15.' },
      dataset: 'synthetic',
    },
    models: [{
      id: 'bid_screens', name: { ru: 'Модель ставок (демо)', uz: 'Takliflar modeli (demo)' },
      task: { ru: 'Демо-описание модели.', uz: 'Modelning demo tavsifi.' },
      algorithm: { name: 'HistGradientBoostingClassifier', params: { max_iter: 90 }, features: 32, feature_names: [], explain: 'TreeSHAP' },
      data: { source: null, label: 'cartelperiod', unit: null, n_rows: 4500, positives: 750, countries: countries.map((c) => c.country), period: null },
      validation: { method: 'leave_one_country_out', aggregation: null, group_kfold: null },
      macro: { gradient_boosting: row(0.77), logistic_regression: row(0.74), rule_based: row(0.7) },
      countries,
      methods: { gradient_boosting: { ru: 'Градиентный бустинг (используется)', uz: 'Gradient busting (işlatiladi)' }, logistic_regression: { ru: 'Логистическая регрессия', uz: 'Logistik regressiya' }, rule_based: { ru: 'Базовое правило Imhof', uz: 'Imhof bazaviy qoidasi' } },
      deployment_model: 'gradient_boosting',
      effect: { points: 15, min_joint_lots: 3, lots_with_signal: LOTS.filter((l) => l.ml_score !== null).length, n_lots: LOTS.length, applied: true },
    }],
    coverage: { dataset: 'mock', source: 'demo', n_lots: LOTS.length, n_bids: LOTS.length * 3, n_companies: FIRMS.length, period: ['2026-01-01', '2026-09-27'], generated_at: '2026-12-01T09:00:00+05:00', checks_computed_share: overview().checks_computed_share, n_checks: 18, labels_available: false },
    limitations: { labels_available: false, training_countries: ['Switzerland', 'Japan', 'Italy'], distribution_shift: null, lots_with_ml: LOTS.filter((l) => l.ml_score !== null).length, n_lots: LOTS.length, dataset: 'synthetic' },
  }
}

const GROUPS: CartelGroup[] = [0, 1, 2].map((i) => {
  const members = [FIRMS[i * 2].id, FIRMS[i * 2 + 1].id]
  return {
    group_id: `P${String(i + 1).padStart(4, '0')}`, rank: i + 1, type: 'pair', members,
    member_names: members.map((m) => FIRMS.find((f) => f.id === m)!.name),
    members_info: members.map((m) => ({ company_id: m, name: FIRMS.find((f) => f.id === m)!.name, region: REGIONS[i] })),
    score: 1 - i * 0.2, n_shared_tenders: 6 - i, evidence: ['Demo: birga qatnaşiş.'],
    shared_tenders: LOTS.slice(i * 3, i * 3 + 3).map((l) => ({ tender_id: l.tender_id, title: l.title, starting_price_uzs: l.starting_price_uzs, winner_name: l.winner_name, risk_score: l.risk_score, risk_level: l.risk_level })),
  }
})

function graph(): GroupGraph {
  const ids = GROUPS.flatMap((g) => g.members)
  return {
    groups: GROUPS.map((g) => ({ group_id: g.group_id, rank: g.rank!, type: g.type, score: g.score, members: g.members, n_shared_tenders: g.n_shared_tenders })),
    nodes: ids.map((id) => ({ id, name: FIRMS.find((f) => f.id === id)!.name, groups: GROUPS.filter((g) => g.members.includes(id)).map((g) => g.group_id), top_group: GROUPS.find((g) => g.members.includes(id))!.group_id, n_bids: 5 })),
    edges: GROUPS.map((g) => ({ source: g.members[0], target: g.members[1], weight: g.n_shared_tenders ?? 1, groups: [g.group_id] })),
  }
}

function companies(): CompanyList {
  const items = FIRMS.map((f) => {
    const lots = LOTS.filter((l) => l.bidders.includes(f.id))
    const wins = lots.filter((l) => l.winner_id === f.id).length
    return {
      company_id: f.id, name: f.name, region: REGIONS[Number(f.id) % REGIONS.length], n_bids: lots.length, n_wins: wins,
      win_rate: lots.length ? wins / lots.length : null,
      risk_score: lots.length ? lots.reduce((s, l) => s + (l.risk_score ?? 0), 0) / lots.length : null,
      n_groups_positive: GROUPS.filter((g) => g.members.includes(f.id)).length,
    }
  }).sort((a, b) => (b.risk_score ?? 0) - (a.risk_score ?? 0))
  return { total: items.length, items }
}

function company(id: string): CompanyDetail {
  const c = companies().items.find((x) => x.company_id === id)
  if (!c) throw new ApiError(404, `Компания ${id} не найдена`)
  return {
    company: { ...c, registration_date: '2019-05-01', charter_capital_uzs: 150_000_000 },
    groups: GROUPS.filter((g) => g.members.includes(id)),
    history: LOTS.filter((l) => l.bidders.includes(id)).map((l) => ({ tender_id: l.tender_id, title: l.title, bid_amount: l.winning_price_uzs, is_winner: l.winner_id === id ? 1 : 0, submitted_at: l.award_date, risk_score: l.risk_score, risk_level: l.risk_level })),
  }
}

export function mockGet(path: string, q: Q): unknown {
  const facets: Facets = { regions: REGIONS, categories: CATS, levels: ['urgent', 'high', 'medium', 'low'], date_range: ['2026-01-01', '2026-09-27'], price_range: null }
  const health: Health = { status: 'ok', artifacts: 'mock', n_tenders: LOTS.length, n_companies: FIRMS.length, n_groups: GROUPS.length, source: null, n_scored: LOTS.length, generated_at: '2026-12-01T09:00:00+05:00' }
  if (path === '/health') return health
  if (path === '/agent/status') return mockAgentStatus
  if (path === '/overview') return overview()
  if (path === '/methodology') return methodology()
  if (path === '/criteria') return criteria()
  if (path === '/tenders') return tenders(q)
  if (path === '/tenders/facets') return facets
  if (path === '/companies') return companies()
  if (path === '/groups') return GROUPS
  if (path === '/groups/graph') return graph()
  let m = path.match(/^\/tenders\/([^/]+)\/explain$/)
  if (m) return explain(decodeURIComponent(m[1]))
  m = path.match(/^\/tenders\/([^/]+)$/)
  if (m) return tender(decodeURIComponent(m[1]))
  m = path.match(/^\/companies\/([^/]+)$/)
  if (m) return company(decodeURIComponent(m[1]))
  throw new ApiError(404, `mock: ${path}`)
}

/* Критерии в демо-режиме: правки живут до перезагрузки страницы, баллы лотов не пересчитываются. */
const MOCK_PARAMS: Record<string, CriteriaParamMock> = {
  A1: ['A1_MAX_BIDDERS', 'int', 1, 20, 2, 'участн.', 'iştirokçi', 'Срабатывает, если участников не больше', 'Iştirokçilar soni kópi bilan'],
  C7: ['C7_MINUTES', 'float', 0.1, 1440, 5, 'мин', 'daqiqa', 'Заявки поданы с разницей не больше', 'Takliflar orasidagi farq kópi bilan'],
  B3: ['B3_RISE', 'share', 0.01, 10, 0.1, '%', '%', 'Цена договора выросла после подписания больше чем на', 'Imzodan keyin şartnoma narxi oşişi'],
}
type CriteriaParamMock = [string, 'int' | 'float' | 'share', number, number, number, string, string, string, string]
let mockCriteria: CriteriaInput = { checks: {}, params: {} }

function criteria(extra?: Partial<Criteria>): Criteria {
  const checks = CHECKS.map(([id, phase, points, ru, uz]) => {
    const row = mockCriteria.checks[id]
    const p = MOCK_PARAMS[id]
    return {
      id, group: id[0] as 'A', phase, title: { ru, uz }, law: 'DX qonuni', enabled: row?.enabled ?? true,
      points: row?.points ?? points, default_points: points,
      params: p ? [{ key: p[0], kind: p[1], min: p[2], max: p[3], value: mockCriteria.params[p[0]] ?? p[4], default: p[4], unit: { ru: p[5], uz: p[6] }, label: { ru: p[7], uz: p[8] } }] : [],
    }
  })
  const totals = Object.fromEntries((['during', 'after'] as const).map((ph) => {
    const on = checks.filter((c) => c.phase === ph && c.enabled)
    return [ph, { points: on.reduce((a, c) => a + c.points, 0), n_checks: on.length, n_total: checks.filter((c) => c.phase === ph).length }]
  })) as Criteria['totals']
  const customized = checks.some((c) => !c.enabled || c.points !== c.default_points || c.params.some((p) => p.value !== p.default))
  return {
    checks, totals, max_points: 100, target: 100, customized, updated_at: null, editable: true, readonly_reason: null,
    dataset: 'synthetic', scored_at: '2026-12-01T09:00:00+05:00', n_lots: LOTS.length, ...extra,
  }
}

export function mockSend(method: string, path: string, body: unknown): unknown {
  if (path === '/criteria' && (method === 'PUT' || method === 'DELETE')) {
    mockCriteria = method === 'DELETE' ? { checks: {}, params: {} } : (body as CriteriaInput)
    return criteria({ rescored: { n_lots: LOTS.length, changed: 0, levels: {}, seconds: 0 } })
  }
  throw new ApiError(404, `mock: ${method} ${path}`)
}

export function mockText(path: string, q: Q): { body: string; type: string } {
  if (path === '/tenders/export.csv') {
    const rows = filterLots(q)
    const head = 'tender_id;title;customer_name;region;starting_price_uzs;risk_score;risk_level'
    return { body: '﻿' + [head, ...rows.map((r) => [r.tender_id, r.title, r.customer_name, r.region, r.starting_price_uzs, r.risk_score, r.risk_level].join(';'))].join('\n'), type: 'text/csv' }
  }
  return { body: '# UzBrias — model card (демо-режим)\n\nДанные выдуманы.\n', type: 'text/markdown' }
}
