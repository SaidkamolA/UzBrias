/**
 * Детерминированный мок реальных данных Shaffof Qurilish для режима VITE_USE_MOCKS=1.
 * Формы записей совпадают с ответами app/api.py на artifacts_real: лоты MC-…, ИНН (STIR) строками,
 * ставки на стартовой цене или на законном пределе скидки 5%, лоты без полного комплекта заявок
 * (insufficient_data), группы-пары и тройки с прозрачной формулой балла.
 * Демо-кейс MC-293439 / G0001 воспроизведён как в реальных данных.
 */
import type { Bid, CartelGroup, Company, Contribution, RiskLevel, SharedTender, TenderRecord } from '@/api/types'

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
const int = (n: number) => Math.floor(rnd() * n)
const pick = <T,>(xs: readonly T[]) => xs[int(xs.length)]
function sample<T>(xs: readonly T[], k: number): T[] {
  const copy = [...xs]
  const out: T[] = []
  while (out.length < k && copy.length) out.push(copy.splice(int(copy.length), 1)[0])
  return out
}
const hex = (n: number) => Array.from({ length: n }, () => int(16).toString(16)).join('')

// ---------- справочники ----------

interface Customer {
  stir: string
  name: string
  region: string
}
const CUSTOMERS: Record<string, Customer> = {
  X: { stir: '207254393', name: '"XORAZM MINTAQAVIY YO`LLARGA BUYURTMACHI XIZMATI" DM', region: 'Хорезмская область' },
  S: { stir: '207254149', name: 'SAMARQAND MINTAQAVIY YO`LLARGA BUYURTMACHI XIZMATI DM', region: 'Самаркандская область' },
  F: { stir: '207254510', name: '"FARG`ONA MINTAQAVIY YO`LLARGA BUYURTMACHI XIZMATI" DM', region: 'Ферганская область' },
  B: { stir: '207254622', name: 'BUXORO VILOYATI AVTOMOBIL YO`LLARI HUDUDIY BOSHQARMASI', region: 'Бухарская область' },
  T: { stir: '207254733', name: '"TOSHKENT VILOYATI YO`LLARGA BUYURTMACHI XIZMATI" DM', region: 'Ташкентская область' },
  Q: { stir: '207254844', name: 'QASHQADARYO MINTAQAVIY YO`LLARGA BUYURTMACHI XIZMATI DM', region: 'Кашкадарьинская область' },
}
type CK = keyof typeof CUSTOMERS

/** [STIR, название, регион-заказчик] — ключевые компании из реальных групп и фон. */
const COMPANY_ROWS: [string, string, CK][] = [
  ['306587809', '"DIZAYN MUSO" MCHJ', 'X'],
  ['310795589', '"IPAK YO`LI LOYIXA" MCHJ', 'X'],
  ['306615075', 'XORAZM MILLIY ARXITEKTURA LOYIHA XK', 'X'],
  ['300384037', '"XORAZM YO`L KO`PRIK QURILISH " MCHJ', 'X'],
  ['302792937', '"URGANCH ASFALT SERVIS" MCHJ', 'X'],
  ['305114820', '"XIVA YO`L TA`MIR" MCHJ', 'X'],
  ['307722461', '"AMUDARYO QURILISH INVEST" MCHJ', 'X'],
  ['309481173', '"GURLAN OBOD QURILISH" MCHJ', 'X'],
  ['300907673', '"FARG`ONA YO`L QURILISH" MCHJ', 'F'],
  ['303018069', '"QO`QON ASFALT BETON" MCHJ', 'F'],
  ['306797697', '"MARG`ILON SAVDO QURILISH" MCHJ', 'F'],
  ['304256118', '"VODIY TEMIR BETON" MCHJ', 'F'],
  ['308830245', '"RISHTON YO`L SERVIS" MCHJ', 'F'],
  ['301662934', '"BESHARIQ OBOD" MCHJ', 'F'],
  ['305540712', '"SAMARQAND YO`L QURILISH TRESTI" AJ', 'S'],
  ['302218867', '"URGUT ASFALT" MCHJ', 'S'],
  ['307163390', '"REGISTON QURILISH MONTAJ" MCHJ', 'S'],
  ['309935026', '"KATTAQO`RG`ON YO`L TA`MIR" MCHJ', 'S'],
  ['303774581', '"ZARAFSHON BUNYODKOR" MCHJ', 'S'],
  ['306402219', '"PAYARIQ TEXNO QURILISH" MCHJ', 'S'],
  ['301128450', '"BUXORO YO`L QURILISH" MCHJ', 'B'],
  ['304690372', '"G`IJDUVON ASFALT SERVIS" MCHJ', 'B'],
  ['308157604', '"KOGON OBOD QURILISH" MCHJ', 'B'],
  ['302945518', '"VOBKENT YO`L TA`MIR" MCHJ', 'B'],
  ['305806693', '"BUXORO SHAHAR OBODONLASHTIRISH" DUK', 'B'],
  ['309189184', '"CHIRCHIQ YO`L QURILISH" MCHJ', 'T'],
  ['306859230', '"OHANGARON ASFALT BETON" MCHJ', 'T'],
  ['303351947', '"ANGREN TEXNIKA SERVIS" MCHJ', 'T'],
  ['307598012', '"BEKOBOD QURILISH INVEST" MCHJ', 'T'],
  ['301877365', '"ZANGIOTA OBOD" MCHJ', 'T'],
  ['304412890', '"QARSHI YO`L QURILISH" MCHJ', 'Q'],
  ['308063157', '"SHAHRISABZ ASFALT" MCHJ', 'Q'],
  ['302530674', '"KITOB QURILISH SERVIS" MCHJ', 'Q'],
  ['305267341', '"G`UZOR YO`L TA`MIR" MCHJ', 'Q'],
  ['309706428', '"KASBI OBOD QURILISH" MCHJ', 'Q'],
]
const STREETS_LAT = ['Chinobod', 'Navbahor', 'Guliston', 'Yangiyer', 'Do`stlik', 'Bog`bon', 'Mustaqillik', 'Istiqlol', 'Ziyokor', 'Tinchlik', 'Navro`z', 'Bunyodkor']
const STREETS_CYR = ['Гулистон', 'Эхтиром', 'Бунёдкор', 'Дурдона', 'Ўрикзор', 'Навбаҳор', 'Тинчлик', 'Мустақиллик', 'Дўстлик', 'Олтин бошоқ']
const CATEGORIES = ['Текущий ремонт', 'Текущий ремонт', 'Текущий ремонт', 'Капитальный ремонт', 'Благоустройство'] as const

function title() {
  if (rnd() < 0.5) {
    const s = pick(STREETS_LAT)
    return `${pick(STREETS_LAT)} mahallasi ${s} ko'chasiga asfalt qoplamasi yotqizish.`
  }
  return `${pick(STREETS_CYR)} маҳалласи ${pick(STREETS_CYR)} кўчасининг ${(2 + int(30)) * 10} метр қисмига асфалт ётқизиш`
}

// ---------- компании ----------

export const companyRegion = new Map<string, string>()
const poolOf: Record<CK, string[]> = { X: [], S: [], F: [], B: [], T: [], Q: [] }
for (const [id, , ck] of COMPANY_ROWS) {
  companyRegion.set(id, CUSTOMERS[ck].region)
  poolOf[ck].push(id)
}
export const companyName = new Map(COMPANY_ROWS.map(([id, n]) => [id, n]))
export const nameOf = (id: string) => companyName.get(id) ?? id

// ---------- лоты ----------

const DAY = 864e5
const dateOf = (num: number) => new Date(Date.UTC(2026, 8, 16) + Math.floor((num - 289000) / 220) * DAY)
const iso = (d: Date) => d.toISOString().slice(0, 10)
const isoT = (d: Date) => `${iso(d)}T00:00:00`

type Role = 'win' | 'start' | 'floor' | 'mid' | 'disq'
interface LotSpec {
  num: number
  ck: CK
  start: number
  bidders: [string, Role][]
  title?: string
}

const DEMO_PROTOCOL: Record<number, string> = {
  293439: 'https://apisitender.mc.uz/storage/293439/protocol/protocol-91fe38da-f18c-4606-85e6-c6b1d08ce78c-26411012293439.pdf',
  293433: 'https://apisitender.mc.uz/storage/293433/protocol/protocol-6639d3b6-a5a6-4292-b725-de2eccc9bbf2-26411012293433.pdf',
  293435: 'https://apisitender.mc.uz/storage/293435/protocol/protocol-af2675a5-1df6-412e-9d0a-0cbbb5d15677-26411012293435.pdf',
  291884: 'https://apisitender.mc.uz/storage/291884/protocol/protocol-bc021cca-0a48-4411-9bde-ba821376b6e0-26411012291884.pdf',
}

const specs: LotSpec[] = []
const used = new Set<number>()
const price = (lo: number, hi: number) => Math.round((lo + rnd() * (hi - lo)) / 100_000) * 100_000
function addSpec(s: LotSpec) {
  used.add(s.num)
  specs.push(s)
}
const DIZ = '306587809'
const IPAK = '310795589'

// G0001: 5 лотов «только эта пара», IPAK выигрывает на пределе скидки, DIZAYN ставит стартовую цену
addSpec({ num: 293439, ck: 'X', start: 8_200_000, bidders: [[IPAK, 'win'], [DIZ, 'start']], title: "Chinobod mahallasi Chinobod ko'chasiga asfalt qoplamasi yotqizish." })
addSpec({ num: 293433, ck: 'X', start: 5_700_000, bidders: [[IPAK, 'win'], [DIZ, 'start']], title: 'Бунёдкор маҳалласи П.Махмуд кўчаси билан Хонқа кўчасини боғловчи Олтин бошок мактабгача таълим муассасаси жойлашган йўлнинг 250 метр қисмига асфалт ётқизиш' })
addSpec({ num: 293435, ck: 'X', start: 5_000_000, bidders: [[IPAK, 'win'], [DIZ, 'start']], title: '"Эхтиром" маҳалласи Ўрикзор кўчасининг 210 метр қисмига асфалт ётқизиш' })
addSpec({ num: 291884, ck: 'X', start: 12_400_000, bidders: [[IPAK, 'win'], [DIZ, 'start']] })
addSpec({ num: 293441, ck: 'X', start: 9_600_000, bidders: [[IPAK, 'win'], [DIZ, 'start']] })
// и ещё 7 совместных лотов G0001 в широком составе
addSpec({ num: 291520, ck: 'X', start: 24_900_000, bidders: [[DIZ, 'win'], [IPAK, 'floor'], ['306615075', 'floor'], ['305114820', 'mid'], ['307722461', 'start'], ['309481173', 'floor']], title: "Yangiyer mahallasida E'tiqod ko'cha, Yangilik ko'cha, Yog'du ko'cha va uning tor ko'chalarini asfalt qilish." })
addSpec({ num: 291521, ck: 'X', start: 26_900_000, bidders: [['306615075', 'win'], [IPAK, 'floor'], [DIZ, 'floor'], ['305114820', 'start'], ['307722461', 'floor'], ['309481173', 'mid']] })
addSpec({ num: 290725, ck: 'X', start: 30_000_000, bidders: [['305114820', 'win'], [IPAK, 'floor'], [DIZ, 'mid'], ['309481173', 'start']] })
addSpec({ num: 292110, ck: 'X', start: 14_300_000, bidders: [[IPAK, 'win'], [DIZ, 'floor'], ['307722461', 'floor']] })
addSpec({ num: 292947, ck: 'X', start: 18_100_000, bidders: [['307722461', 'win'], [DIZ, 'floor'], [IPAK, 'start'], ['306615075', 'floor']] })
addSpec({ num: 294208, ck: 'X', start: 21_500_000, bidders: [[IPAK, 'win'], [DIZ, 'floor'], ['309481173', 'floor'], ['305114820', 'disq']] })
addSpec({ num: 295310, ck: 'X', start: 11_800_000, bidders: [['309481173', 'win'], [DIZ, 'floor'], [IPAK, 'floor']] })
// G0002: пара 302792937 (победитель) + 300384037 (стартовая цена) — три лота
addSpec({ num: 292592, ck: 'X', start: 6_900_000, bidders: [['302792937', 'win'], ['300384037', 'start']] })
addSpec({ num: 292596, ck: 'X', start: 7_300_000, bidders: [['302792937', 'win'], ['300384037', 'start']] })
addSpec({ num: 292598, ck: 'X', start: 4_800_000, bidders: [['302792937', 'win'], ['300384037', 'start']] })
// G0006: IPAK + 302792937 — один лот с ролями, ещё один «только они», плюс широкие составы
addSpec({ num: 295823, ck: 'X', start: 9_900_000, bidders: [[IPAK, 'win'], ['302792937', 'start']] })
addSpec({ num: 296410, ck: 'X', start: 15_200_000, bidders: [[IPAK, 'win'], ['302792937', 'floor']] })
// G0003: Фергана, пара 300907673 / 303018069 — 4 лота только вдвоём, один с ролями
addSpec({ num: 297863, ck: 'F', start: 16_700_000, bidders: [['300907673', 'win'], ['303018069', 'start']] })
addSpec({ num: 297120, ck: 'F', start: 22_400_000, bidders: [['300907673', 'win'], ['303018069', 'floor']] })
addSpec({ num: 298044, ck: 'F', start: 13_900_000, bidders: [['300907673', 'win'], ['303018069', 'floor']] })
addSpec({ num: 299215, ck: 'F', start: 27_600_000, bidders: [['300907673', 'win'], ['303018069', 'floor']] })
// G0004: Самарканд, тройка, состав повторяется у одного заказчика, победы чередуются
const TRIPLE_S = ['305540712', '302218867', '307163390']
;[296020, 296540, 297310, 298120].forEach((num, i) =>
  addSpec({ num, ck: 'S', start: price(10e6, 40e6), bidders: TRIPLE_S.map((c, j) => [c, j === i % 3 ? 'win' : 'floor'] as [string, Role]) }),
)
// G0007/G0008: Ташкент, две тройки с общей парой и ценовым разбросом (ML-часть)
addSpec({ num: 301023, ck: 'T', start: 19_800_000, bidders: [['309189184', 'win'], ['306859230', 'start'], ['303351947', 'mid'], ['307598012', 'mid']] })
addSpec({ num: 301025, ck: 'T', start: 23_100_000, bidders: [['309189184', 'win'], ['306859230', 'start'], ['303351947', 'mid'], ['307598012', 'mid']] })
addSpec({ num: 300870, ck: 'T', start: 17_400_000, bidders: [['306859230', 'win'], ['309189184', 'mid'], ['303351947', 'mid'], ['307598012', 'floor']] })
// G0009: Кашкадарья, тройка с разбросом цен
const TRIPLE_Q = ['304412890', '308063157', '302530674']
;[299480, 300115, 300640, 301390, 302010].forEach((num, i) =>
  addSpec({ num, ck: 'Q', start: price(8e6, 35e6), bidders: TRIPLE_Q.map((c, j) => [c, j === i % 3 ? 'win' : 'mid'] as [string, Role]) }),
)

// G0005: Бухара, пара — два лота только вдвоём (обе ставки на пределе скидки)
addSpec({ num: 298530, ck: 'B', start: 12_600_000, bidders: [['301128450', 'win'], ['304690372', 'floor']] })
addSpec({ num: 300260, ck: 'B', start: 9_100_000, bidders: [['301128450', 'win'], ['304690372', 'floor']] })

// фон: широкие составы из пула региона (компании групп G0001–G0004 сюда не попадают)
const RESERVED = new Set([DIZ, IPAK, '302792937', '300384037', '300907673', '303018069', ...TRIPLE_S, '309189184', '306859230'])
const BG_PER: Record<CK, number> = { X: 9, S: 12, F: 14, B: 14, T: 10, Q: 10 }
for (const ck of Object.keys(BG_PER) as CK[]) {
  const pool = poolOf[ck].filter((c) => !RESERVED.has(c))
  for (let i = 0; i < BG_PER[ck]; i++) {
    let num = 290000 + int(12500)
    while (used.has(num)) num++
    const k = Math.min(pool.length, 2 + int(4))
    const who = sample(pool, k)
    const bidders: [string, Role][] = who.map((c, j) => {
      if (j === 0) return [c, 'win']
      const r = rnd()
      return [c, r < 0.7 ? 'floor' : r < 0.8 ? 'start' : r < 0.95 ? 'mid' : 'disq']
    })
    // Фергана: «пара-завсегдатай» G0003 подмешивается в часть лотов
    if (ck === 'F' && i < 9) bidders.push(['300907673', 'floor'], ['303018069', i % 3 === 0 ? 'start' : 'floor'])
    addSpec({ num, ck, start: price(5e6, 60e6), bidders })
  }
}

// ---------- сборка лотов, ставок и балла (прозрачная формула, как в artifacts_real) ----------

// Демо-режим без API: вклады в баллах 0..100, пороги шкалы v1.1 (25 и 50).
export const WEIGHTS = {
  coalition_score: 44,
  cover_at_start: 18,
  group_repeat: 12,
  winner_rotation: 8,
  rel_distance_vs_history: 7,
  winner_customer_repeat: 8,
  outside_winner_share: 3,
} as const
export const THRESHOLDS = { medium: 25, high: 50 }
export const levelOf = (s: number): RiskLevel => (s >= THRESHOLDS.high ? 'high' : s >= THRESHOLDS.medium ? 'medium' : 'low')

/** Положительные группы: состав, балл и компоненты закреплены (как в реальном cartel_groups.json). */
interface GroupDef {
  members: string[]
  score: number
  components: Record<string, number>
  ml?: number
}
const POSITIVE: GroupDef[] = [
  { members: [DIZ, IPAK], score: 0.85, components: { directed_cover: 0.5, exact_buyer: 0.25, exact_winner: 0.1, ml: 0 } },
  { members: ['300384037', '302792937'], score: 0.425, components: { directed_cover: 0.25, exact_buyer: 0.125, exact_winner: 0.05, ml: 0 } },
  { members: ['300907673', '303018069'], score: 0.2625, components: { directed_cover: 0, exact_buyer: 0.1875, exact_winner: 0.075, ml: 0 } },
  { members: TRIPLE_S, score: 0.2625, components: { directed_cover: 0, exact_buyer: 0.1875, exact_winner: 0.075, ml: 0 } },
  { members: ['301128450', '304690372'], score: 0.0875, components: { directed_cover: 0, exact_buyer: 0.0625, exact_winner: 0.025, ml: 0 } },
  { members: ['302792937', IPAK], score: 0.0875, components: { directed_cover: 0, exact_buyer: 0.0625, exact_winner: 0.025, ml: 0 } },
  { members: ['303351947', '306859230', '309189184'], score: 0.0085, components: { directed_cover: 0, exact_buyer: 0, exact_winner: 0, ml: 0.0085 }, ml: 0.0565 },
  { members: ['306859230', '307598012', '309189184'], score: 0.0085, components: { directed_cover: 0, exact_buyer: 0, exact_winner: 0, ml: 0.0085 }, ml: 0.0565 },
  { members: TRIPLE_Q, score: 0.0072, components: { directed_cover: 0, exact_buyer: 0, exact_winner: 0, ml: 0.0072 }, ml: 0.0573 },
]

export const tenders: TenderRecord[] = []
export const bids: Bid[] = []
export const explanations: Record<string, Contribution[]> = {}
export const reasons: Record<string, string[]> = {}

const sortedSpecs = [...specs].sort((a, b) => a.num - b.num)
const setKey = (ids: string[]) => [...ids].sort().join('|')
const groupFor = (bidderSet: Set<string>) =>
  POSITIVE.map((g, i) => ({ g, i })).filter(({ g }) => g.members.every((m) => bidderSet.has(m)))

// предварительно: роли групп по всем лотам (нужны для текста coalition_score)
interface LotRoles {
  num: number
  ck: CK
  set: Set<string>
  winner: string
  starters: Set<string>
}
const lotRoles: LotRoles[] = sortedSpecs.map((s) => ({
  num: s.num,
  ck: s.ck,
  set: new Set(s.bidders.filter(([, r]) => r !== 'disq').map(([c]) => c)),
  winner: s.bidders.find(([, r]) => r === 'win')![0],
  starters: new Set(s.bidders.filter(([, r]) => r === 'start').map(([c]) => c)),
}))
function groupStats(members: string[]) {
  const mine = lotRoles.filter((l) => members.every((m) => l.set.has(m)))
  const directed = mine.filter((l) => members.includes(l.winner) && members.some((m) => m !== l.winner && l.starters.has(m)))
  const exact = mine.filter((l) => l.set.size === members.length)
  return { mine, directed, exact }
}

const priorSet = new Map<string, number>() // ck|состав → сколько раз встречался
const priorWins = new Map<string, number>() // ck|победитель → победы
const lastWinnerOfSet = new Map<string, string>()

for (const s of sortedSpecs) {
  const id = `MC-${s.num}`
  const lot = `26411012${s.num}`
  const cust = CUSTOMERS[s.ck]
  const d = dateOf(s.num)
  const award = new Date(d.getTime() + 8 * DAY)
  const submitted = iso(new Date(d.getTime() + 7 * DAY))
  const floor = Math.round(s.start * 0.95)
  const protocol = DEMO_PROTOCOL[s.num] ?? `https://apisitender.mc.uz/storage/${s.num}/protocol/protocol-${hex(8)}-${hex(4)}-${hex(4)}-${hex(4)}-${hex(12)}-${lot}.pdf`
  const source = `https://tender.mc.uz/tender-list/tender/${s.num}/view`
  const amounts = s.bidders.map(([, r]) =>
    r === 'win' || r === 'floor' ? floor : r === 'start' ? s.start : Math.round((floor + rnd() * (s.start - floor)) / 1000) * 1000,
  )
  const winnerIdx = s.bidders.findIndex(([, r]) => r === 'win')
  const valid = s.bidders.map(([, r], i) => r !== 'disq' && i !== winnerIdx)
  let reserveIdx = -1
  valid.forEach((ok, i) => {
    if (ok && (reserveIdx < 0 || amounts[i] < amounts[reserveIdx])) reserveIdx = i
  })
  const winner = s.bidders[winnerIdx][0]
  const winBid = amounts[winnerIdx]

  s.bidders.forEach(([c, r], i) =>
    bids.push({
      tender_id: id,
      company_stir: c,
      bid_price_uzs: amounts[i],
      is_winner: i === winnerIdx ? 1 : 0,
      is_reserve: i === reserveIdx ? 1 : 0,
      is_disqualified: r === 'disq' ? 1 : 0,
      submitted_date: submitted,
      source_url: source,
      company_name: nameOf(c),
      company_region: companyRegion.get(c),
      starting_price_uzs: s.start,
      published_date: iso(d),
      protocol_url: protocol,
      cohort: 'catalog_2026',
      discount_limit: 0.05,
      floor_price_uzs: floor,
      bid_to_floor: amounts[i] / floor,
      bidder_id: c,
      bid_amount: amounts[i],
    } as Bid & Record<string, unknown>),
  )

  // признаки
  const set = lotRoles.find((l) => l.num === s.num)!.set
  const key = `${s.ck}|${setKey([...set])}`
  // группа даёт вклад, только если в лоте она — весь состав или разыгрывает роли «старт + победа»
  const starters = new Set(s.bidders.filter(([, r]) => r === 'start').map(([c]) => c))
  const groups = groupFor(set).filter(
    ({ g }) => set.size === g.members.length || (g.members.includes(winner) && g.members.some((m) => m !== winner && starters.has(m))),
  )
  const top = groups[0]
  const coalition = top?.g.score ?? 0
  const cover = s.bidders.some(([, r], i) => r === 'start' && i !== winnerIdx) && winBid < s.start ? 1 : 0
  const groupRepeat = priorSet.get(key) ?? 0
  const winnerRepeat = priorWins.get(`${s.ck}|${winner}`) ?? 0
  const prevWinner = lastWinnerOfSet.get(key)
  const rotation = prevWinner && prevWinner !== winner ? 1 : 0
  const relDist = reserveIdx >= 0 ? amounts[reserveIdx] / winBid - 1 : 0
  const contrib = {
    coalition_score: WEIGHTS.coalition_score * coalition,
    cover_at_start: WEIGHTS.cover_at_start * cover,
    group_repeat: (WEIGHTS.group_repeat * Math.min(groupRepeat, 3)) / 3,
    winner_rotation: WEIGHTS.winner_rotation * rotation,
    rel_distance_vs_history: relDist > 0 ? WEIGHTS.rel_distance_vs_history * Math.min(relDist / 0.05, 1) : 0,
    winner_customer_repeat: (WEIGHTS.winner_customer_repeat * Math.min(winnerRepeat, 3)) / 3,
    outside_winner_share: 0,
  }
  priorSet.set(key, groupRepeat + 1)
  priorWins.set(`${s.ck}|${winner}`, winnerRepeat + 1)
  lastWinnerOfSet.set(key, winner)
  const score = Object.values(contrib).reduce((a, b) => a + b, 0)
  const gid = top ? `G${String(top.i + 1).padStart(4, '0')}` : null
  const values: Record<keyof typeof contrib, number> = {
    coalition_score: coalition,
    cover_at_start: cover,
    group_repeat: groupRepeat,
    winner_rotation: rotation,
    rel_distance_vs_history: relDist,
    winner_customer_repeat: winnerRepeat,
    outside_winner_share: 0,
  }
  const text = (f: keyof typeof contrib): string => {
    switch (f) {
      case 'coalition_score': {
        const st = groupStats(top!.g.members)
        return `Группа ${gid} встречалась в ${st.mine.length} лотах. Одинаковые роли победителя и участника на старте — в ${st.directed.length}, полный состав у одного заказчика — в ${st.exact.length}.`
      }
      case 'cover_at_start':
        return 'Допущенная проигравшая заявка равна стартовой цене при более дешёвой победной.'
      case 'group_repeat':
        return `Этот состав встречался ранее у того же заказчика в ${groupRepeat} лотах сегмента.`
      case 'winner_rotation':
        return 'Победа в повторяющемся составе перешла к другому участнику (чередование победителей).'
      case 'rel_distance_vs_history':
        return `Разрыв между резервом и победителем выше медианы предыдущих лотов сегмента на ${(relDist * 100).toFixed(2)} п. п.`
      case 'winner_customer_repeat':
        return `Компания уже выигрывала у заказчика в ${winnerRepeat} предыдущих лотах выборки.`
      default:
        return 'Победитель работает за пределами своего региона.'
    }
  }
  const expl: Contribution[] = (Object.keys(contrib) as (keyof typeof contrib)[])
    .filter((f) => contrib[f] > 0)
    .sort((a, b) => contrib[b] - contrib[a])
    .slice(0, 5)
    .map((f) => ({
      feature: f,
      value: values[f],
      contribution: contrib[f],
      text: `${text(f)} ${protocol}`,
      protocol_url: protocol,
      source_url: source,
      text_plain: text(f),
    }))
  explanations[id] = expl
  reasons[id] = expl.map((e) => e.text_plain!)

  const level = levelOf(score)
  tenders.push({
    tender_id: id,
    lot_number: lot,
    title: s.title ?? title(),
    customer_stir: cust.stir,
    customer_name: cust.name,
    region: cust.region,
    category: s.num % 5 === 0 ? 'Капитальный ремонт' : 'Текущий ремонт',
    lot_type: '2',
    currency: 'UZS',
    starting_price_uzs: s.start,
    published_date: isoT(d),
    award_date: isoT(award),
    winner_stir: winner,
    winning_price_uzs: winBid,
    portal_bidders: s.bidders.length,
    status: 'completed_status5',
    cohort: 'catalog_2026',
    bid_coverage: 'complete',
    source_url: source,
    protocol_url: protocol,
    risk_level: level,
    risk_score: score,
    coalition_group_id: gid,
    coalition_score: top ? coalition : null,
    cover_at_start: cover,
    group_repeat: groupRepeat,
    winner_rotation: rotation,
    rel_distance: relDist,
    rel_distance_baseline: 0,
    rel_distance_vs_history: relDist,
    winner_customer_repeat: winnerRepeat,
    outside_winner_share: 0,
    winner_region: companyRegion.get(winner),
    cv_bids: cvOf(amounts),
    discount: 1 - winBid / s.start,
    discount_limit: 0.05,
    floor_price_uzs: floor,
    ...Object.fromEntries(Object.entries(contrib).map(([k, v]) => [`contribution_${k}`, v])),
    procuring_entity: cust.name,
    announce_date: isoT(d),
    estimated_price: s.start,
    winning_bid: winBid,
    winner_id: winner,
    n_bidders: s.bidders.length,
  })
}

function cvOf(xs: number[]) {
  const m = xs.reduce((a, b) => a + b, 0) / xs.length
  if (xs.length < 2 || !m) return 0
  return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / (xs.length - 1)) / m
}

// лоты каталога без полного комплекта заявок (insufficient_data)
const N_INSUFFICIENT = 180
const INSUFFICIENT_REASON = 'Нет подтверждённого полного комплекта заявок и результата для этой когорты.'
for (let i = 0; i < N_INSUFFICIENT; i++) {
  let num = 262000 + int(41500)
  while (used.has(num)) num++
  used.add(num)
  const ck = pick(Object.keys(CUSTOMERS) as CK[])
  const cust = CUSTOMERS[ck]
  const d = dateOf(num)
  const start = price(3e6, 120e6)
  const id = `MC-${num}`
  const source = `https://tender.mc.uz/tender-list/tender/${num}/view`
  const nb = 1 + int(7)
  tenders.push({
    tender_id: id,
    lot_number: `26411012${num}`,
    title: title(),
    customer_stir: cust.stir,
    customer_name: cust.name,
    region: cust.region,
    category: pick(CATEGORIES),
    lot_type: '2',
    currency: 'UZS',
    starting_price_uzs: start,
    published_date: isoT(d),
    award_date: isoT(new Date(d.getTime() + 9 * DAY)),
    winner_stir: null,
    winning_price_uzs: null,
    portal_bidders: nb,
    status: 'completed_status5',
    cohort: 'catalog_2026',
    bid_coverage: 'no_result_snapshot',
    source_url: source,
    protocol_url: null,
    risk_level: 'insufficient_data',
    risk_score: null,
    coalition_group_id: null,
    procuring_entity: cust.name,
    announce_date: isoT(d),
    estimated_price: start,
    winning_bid: null,
    winner_id: null,
    n_bidders: nb,
  })
  explanations[id] = []
  reasons[id] = [INSUFFICIENT_REASON]
}

// порядок как в API: балл ↓, затем ID; лоты без балла — в конце
tenders.sort((a, b) => {
  const sa = a.risk_score ?? -1
  const sb = b.risk_score ?? -1
  return sb - sa || a.tender_id.localeCompare(b.tender_id)
})
export const tenderById = new Map(tenders.map((t) => [t.tender_id, t]))
export const scored = tenders.filter((t) => t.risk_score !== null)

export const bidsByTender = new Map<string, Bid[]>()
export const bidsByCompany = new Map<string, Bid[]>()
for (const b of bids) {
  ;(bidsByTender.get(b.tender_id) ?? bidsByTender.set(b.tender_id, []).get(b.tender_id)!).push(b)
  ;(bidsByCompany.get(b.bidder_id) ?? bidsByCompany.set(b.bidder_id, []).get(b.bidder_id)!).push(b)
}

// ---------- группы: положительные + пары/тройки с нулевым баллом ----------

function sharedOf(members: string[]): SharedTender[] {
  return lotRoles
    .filter((l) => members.every((m) => l.set.has(m)))
    .map((l) => {
      const id = `MC-${l.num}`
      const t = tenderById.get(id)!
      return {
        tender_id: id,
        protocol_url: t.protocol_url ?? null,
        source_url: t.source_url ?? null,
        directed_cover: members.includes(l.winner) && members.some((m) => m !== l.winner && l.starters.has(m)),
        exact_field: l.set.size === members.length,
      }
    })
}

function buildGroup(def: GroupDef, idx: number): CartelGroup {
  const gid = `G${String(idx + 1).padStart(4, '0')}`
  const shared = sharedOf(def.members)
  const st = groupStats(def.members)
  const cover = shared.filter((s) => s.directed_cover).map((s) => s.tender_id)
  const firstProto = shared[0]?.protocol_url ?? ''
  const ev: string[] = [`Совместных лотов с допущенными ставками — ${shared.length}.`]
  if (st.directed.length) {
    const l = st.directed[0]
    const starter = def.members.find((m) => m !== l.winner && l.starters.has(m))
    ev.push(`У одного заказчика ${l.winner} выигрывал, а ${starter} подавал стартовую цену в ${st.directed.length} лотах.`)
  }
  if (def.score > 0 && st.exact.length && !def.ml) ev.push(`Только этот состав у одного заказчика — ${st.exact.length} лот(а).`)
  if (def.ml)
    ev.push(
      `В ${shared.length} совместных лотах есть ценовой разброс. Скор бустинга по ним ${def.ml.toFixed(3)}, вклад в балл группы ${def.score.toFixed(3)}.`,
    )
  const amountsOf = (tid: string) => (bidsByTender.get(tid) ?? []).map((b) => b.bid_amount)
  const cvs = shared.map((s) => cvOf(amountsOf(s.tender_id)) * 100)
  const prefix = def.members.length === 2 ? '2' : '3'
  const stat = (xs: number[]) => {
    const s = [...xs].sort((a, b) => a - b)
    return { min: s[0] ?? null, max: s[s.length - 1] ?? null, mean: s.length ? s.reduce((a, b) => a + b, 0) / s.length : null, median: s.length ? s[Math.floor(s.length / 2)] : null }
  }
  const cvStat = stat(cvs)
  const group: CartelGroup = {
    members: [...def.members].sort(),
    type: def.members.length === 2 ? 'pair' : 'triple',
    score: def.score,
    coalition_score: def.score,
    benchmark_score_all_lots: null,
    ml: null,
    components: def.components,
    n_shared_tenders: shared.length,
    n_informative: shared.filter((s) => cvOf(amountsOf(s.tender_id)) > 0).length,
    evidence: ev.map((e) => `${e} ${firstProto}`.trim()),
    cover_lots: cover,
    exact_buyer_count: def.score > 0 && !def.ml ? st.exact.length : 0,
    exact_winner_count: def.score > 0 && !def.ml ? st.exact.length : 0,
    screens: {
      [`min${prefix}cvbid`]: cvStat.min,
      [`max${prefix}cvbid`]: cvStat.max,
      [`mean${prefix}cvbid`]: cvStat.mean,
      [`median${prefix}cvbid`]: cvStat.median,
    },
    group_id: gid,
    shared_tenders: shared,
  }
  // в реальном cartel_groups.json `ml` — объект (score + top_shap), а не число
  if (def.ml)
    Object.assign(group, {
      ml: {
        score: def.ml,
        top_shap: [
          { feature: `mean${prefix}Kolmo_stat`, value: 33.89, contribution: 1.21, text: 'Среднее по совместным лотам — статистика Колмогорова по авторам' },
          { feature: `median${prefix}RD1`, value: 0, contribution: -0.77, text: 'Медиана по совместным лотам — разрыв к отклонению проигравших' },
          { feature: `median${prefix}cvbid`, value: 2.99, contribution: 0.73, text: 'Медиана по совместным лотам — коэффициент вариации' },
        ],
      },
    })
  return group
}

const positiveKeys = new Set(POSITIVE.map((g) => setKey(g.members)))
// пары и тройки с ≥3 совместными лотами, не попавшие в положительные, — балл 0
const combos = new Map<string, string[]>()
for (const l of lotRoles) {
  const ids = [...l.set].sort()
  for (let i = 0; i < ids.length; i++)
    for (let j = i + 1; j < ids.length; j++) {
      combos.set(setKey([ids[i], ids[j]]), [ids[i], ids[j]])
      for (let k = j + 1; k < ids.length; k++) combos.set(setKey([ids[i], ids[j], ids[k]]), [ids[i], ids[j], ids[k]])
    }
}
const zeroDefs: GroupDef[] = [...combos.entries()]
  .filter(([k]) => !positiveKeys.has(k))
  .map(([, members]) => ({ members, n: sharedOf(members).length }))
  .filter((x) => x.n >= 3)
  .sort((a, b) => b.n - a.n || setKey(a.members).localeCompare(setKey(b.members)))
  .slice(0, 40)
  .map(({ members }) => ({ members, score: 0, components: { directed_cover: 0, exact_buyer: 0, exact_winner: 0, ml: 0 } }))

export const groups: CartelGroup[] = [...POSITIVE, ...zeroDefs].map(buildGroup)
export const groupById = new Map(groups.map((g) => [g.group_id, g]))

// ---------- компании ----------

export const companies: Company[] = COMPANY_ROWS.map(([id, name, ck]) => {
  const mine = bidsByCompany.get(id) ?? []
  const scores = mine.map((b) => tenderById.get(b.tender_id)?.risk_score).filter((x): x is number => typeof x === 'number')
  const wins = mine.filter((b) => b.is_winner === 1).length
  const firstGroup = groups.find((g) => g.members.includes(id))
  const street = pick(STREETS_LAT)
  return {
    company_id: id,
    name,
    region: CUSTOMERS[ck].region,
    n_bids: mine.length,
    n_wins: wins,
    n_scored: scores.length,
    risk_score: scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null,
    win_rate: mine.length ? wins / mine.length : null,
    group_id: firstGroup?.group_id ?? null,
    registration_date: null,
    address: `${CUSTOMERS[ck].region}, ${street} mahallasi, ${1 + int(200)}-uy`,
    registry_verified: false,
    registry_as_of: null,
    registry_source_url: null,
    source_url: ((mine[0] as unknown as Record<string, unknown> | undefined)?.source_url as string | undefined) ?? null,
    location_source_url: `https://orginfo.uz/ru/organization/${hex(12)}/`,
    location_source_type: 'business_directory',
    location_source_as_of: '2025-08-17',
    location_checked_at: '2026-11-30',
    location_status: 'published_address',
    location_notes: 'Historical validity at award date is unknown.',
  }
}).sort((a, b) => (b.risk_score ?? -1) - (a.risk_score ?? -1) || a.company_id.localeCompare(b.company_id))
export const companyById = new Map(companies.map((c) => [c.company_id, c]))

/** Совместные лоты компаний (для рёбер графа /groups/graph). */
export function coBidding(ids: string[]): { a: string; b: string; n: number }[] {
  const set = new Set(ids)
  const pairs = new Map<string, { a: string; b: string; n: number }>()
  for (const l of lotRoles) {
    const inLot = [...l.set].filter((c) => set.has(c)).sort()
    for (let i = 0; i < inLot.length; i++)
      for (let j = i + 1; j < inLot.length; j++) {
        const k = `${inLot[i]}|${inLot[j]}`
        const e = pairs.get(k) ?? { a: inLot[i], b: inLot[j], n: 0 }
        e.n++
        pairs.set(k, e)
      }
  }
  return [...pairs.values()]
}

export const CUSTOMER_LIST = Object.values(CUSTOMERS)
