/** Мок-реализация эндпоинтов app/api.py (реальный формат) поверх данных из ./data. */
import Papa from 'papaparse'
import { ApiError, type CartelGroup, type Contribution, type RiskLevel, type ScoredTender, type TenderShort } from '@/api/types'
import {
  bidsByCompany,
  bidsByTender,
  coBidding,
  companies,
  companyById,
  explanations,
  groupById,
  groups,
  levelOf,
  nameOf,
  reasons,
  scored,
  tenderById,
  tenders,
  WEIGHTS,
} from './data'
import { metrics } from './metrics'

const delay = (ms = 120 + Math.random() * 260) => new Promise((r) => setTimeout(r, ms))
const INSUFFICIENT = 'insufficient_data'
const START_TOL = 0.01

const LIST_COLS = [
  'tender_id', 'lot_number', 'title', 'customer_name', 'customer_stir', 'procuring_entity', 'region', 'category',
  'announce_date', 'published_date', 'award_date', 'starting_price_uzs', 'estimated_price', 'winning_price_uzs',
  'n_bidders', 'winner_id', 'winner_stir', 'winning_bid', 'bid_coverage', 'cohort', 'coalition_group_id',
  'protocol_url', 'source_url', 'risk_score', 'risk_level',
] as const

const stripUrls = (s: string) => s.replace(/\s*https?:\/\/\S+/g, '').trim()
const bool = (v: string | null) => v === 'true' || v === '1'

function groupSummary(g: CartelGroup | undefined | null) {
  if (!g) return null
  return {
    group_id: g.group_id,
    type: g.type,
    members: g.members,
    score: g.score,
    n_shared_tenders: g.n_shared_tenders,
    cover_lots: g.cover_lots,
    components: g.components,
    evidence: g.evidence.map(stripUrls),
    member_names: g.members.map(nameOf),
  }
}

function groupOut(g: CartelGroup) {
  return {
    ...g,
    rank: groups.indexOf(g) + 1,
    member_names: g.members.map(nameOf),
    members_info: g.members.map((m) => ({ company_id: m, name: nameOf(m), region: companyById.get(m)?.region ?? null })),
    evidence_plain: g.evidence.map(stripUrls),
    shared_tenders: (g.shared_tenders ?? []).map((s) => {
      const t = tenderById.get(s.tender_id)!
      return {
        ...s,
        title: t.title,
        customer_name: t.customer_name,
        procuring_entity: t.procuring_entity,
        region: t.region,
        announce_date: t.announce_date,
        starting_price_uzs: t.starting_price_uzs,
        estimated_price: t.estimated_price,
        winning_bid: t.winning_bid,
        winner_id: t.winner_id,
        n_bidders: t.n_bidders,
        risk_score: t.risk_score,
        risk_level: t.risk_level,
        winner_name: t.winner_id ? nameOf(t.winner_id) : null,
      }
    }),
  }
}

function selectGroups(q: URLSearchParams) {
  const min = q.get('min_score')
  const includeZero = bool(q.get('include_zero'))
  const type = q.get('type')
  return groups.filter(
    (g) =>
      (min === null || (g.score ?? 0) >= Number(min)) &&
      (includeZero || (g.score ?? 0) > 0) &&
      (!type || g.type === type),
  )
}

function coverage() {
  const levels: Record<string, number> = {}
  tenders.forEach((t) => (levels[t.risk_level] = (levels[t.risk_level] ?? 0) + 1))
  const nAll = tenders.length
  const nComplete = scored.length
  const nBids = [...bidsByTender.values()].reduce((a, b) => a + b.length, 0)
  const dates = (xs: typeof tenders) => {
    const d = xs.map((t) => String(t.published_date).slice(0, 10)).sort()
    return [d[0], d[d.length - 1]] as [string, string]
  }
  const disc5 = scored.filter((t) => Math.abs(Number(t.discount) - 0.05) < 1e-6).length
  const byType: Record<string, number> = {}
  groups.forEach((g) => (byType[String(g.type)] = (byType[String(g.type)] ?? 0) + 1))
  const pairs = new Set<string>()
  for (const list of bidsByTender.values()) {
    const ids = [...new Set(list.map((b) => b.bidder_id))].sort()
    for (let i = 0; i < ids.length; i++) for (let j = i + 1; j < ids.length; j++) pairs.add(`${ids[i]}|${ids[j]}`)
  }
  return {
    source: 'Shaffof Qurilish (tender.mc.uz), Uzbek_BRIAS_Data — демо-моки',
    n_catalog: nAll,
    n_catalog_2026: nAll,
    n_reference_2024: 0,
    n_complete_bids: nComplete,
    complete_share: nComplete / nAll,
    n_complete_any_cohort: nComplete,
    n_no_result_snapshot: nAll - nComplete,
    n_scored: nComplete,
    n_insufficient_data: levels[INSUFFICIENT] ?? 0,
    risk_levels: levels,
    n_bids: nBids,
    n_bids_complete_2026: nBids,
    n_companies: companies.length,
    n_companies_registry_verified: 0,
    n_company_pairs: pairs.size,
    n_groups: groups.length,
    n_groups_positive: groups.filter((g) => (g.score ?? 0) > 0).length,
    groups_by_type: byType,
    discount_lots: nComplete,
    discount_5pct: disc5,
    discount_at_legal_limit: nComplete,
    single_bidder_lots: tenders.filter((t) => t.n_bidders === 1).length,
    lots_with_bidder_count: nAll,
    published_range_catalog: dates(tenders),
    published_range_complete: dates(scored),
    starting_price_sum_2026_uzs: tenders.reduce((a, t) => a + Number(t.starting_price_uzs ?? 0), 0),
    legal_discount_note:
      'Скидка ≈5% — законный предел скидки (постановление № 46, прил. 2, п. 9: 5/10/15/20% в зависимости от стартовой стоимости). Одинаковая цена на пределе сама по себе не является сигналом сговора.',
    legal_discount_url: 'https://lex.uz/ru/docs/-5844036',
    labels_available: false,
    note: `Меток сговора по Узбекистану нет: балл задаёт очередь проверки, а не вероятность. Полные заявки опубликованы только для ${nComplete} дорожных лотов из ${nAll}.`,
    coverage_doc: 'Uzbek_BRIAS_Data/evidence/coverage.md',
    coverage_table: [
      { metric: 'Получено строк из каталога', value: String(nAll + 3) },
      { metric: 'Исключено по статусу или отсутствию указанного победителя', value: '3' },
      { metric: 'Сохранено строк в tenders и features', value: String(nAll) },
      { metric: 'Лоты 2026 с полными заявками', value: `${nComplete} (${((nComplete / nAll) * 100).toFixed(1)}% от каталога)` },
      { metric: 'Заявки в полной подвыборке 2026', value: String(nBids) },
      { metric: 'Заявки и компании в выданных CSV', value: `${nBids} / ${companies.length}` },
    ],
  }
}

export async function mockGet(url: string): Promise<unknown> {
  await delay()
  const u = new URL(url, 'http://mock')
  const q = u.searchParams
  const parts = u.pathname.split('/').filter(Boolean).map(decodeURIComponent)

  if (parts[0] === 'health') {
    return {
      status: 'ok',
      artifacts: 'mocks',
      n_tenders: tenders.length,
      n_companies: companies.length,
      n_groups: groups.length,
      source: 'real',
      n_scored: scored.length,
    }
  }
  if (parts[0] === 'metrics') return metrics
  if (parts[0] === 'coverage') return coverage()

  if (parts[0] === 'groups' && parts[1] === 'graph') {
    const limit = Number(q.get('limit') ?? 200)
    const sel = selectGroups(q).slice(0, limit)
    const memberGroups = new Map<string, string[]>()
    sel.forEach((g) => g.members.forEach((m) => memberGroups.set(m, [...(memberGroups.get(m) ?? []), g.group_id])))
    const pairGroups = new Map<string, string[]>()
    sel.forEach((g) => {
      const ms = [...g.members].sort()
      for (let i = 0; i < ms.length; i++)
        for (let j = i + 1; j < ms.length; j++) {
          const k = `${ms[i]}|${ms[j]}`
          pairGroups.set(k, [...(pairGroups.get(k) ?? []), g.group_id])
        }
    })
    return {
      groups: sel.map((g) => ({
        group_id: g.group_id,
        rank: groups.indexOf(g) + 1,
        type: g.type,
        score: g.score,
        members: g.members,
        n_shared_tenders: g.n_shared_tenders,
      })),
      nodes: [...memberGroups.entries()].map(([id, gids]) => {
        const c = companyById.get(id)
        return {
          id,
          name: nameOf(id),
          region: c?.region ?? null,
          risk_score: c?.risk_score ?? null,
          n_bids: c?.n_bids ?? null,
          n_wins: c?.n_wins ?? null,
          groups: gids,
          top_group: gids[0],
        }
      }),
      edges: coBidding([...memberGroups.keys()]).map((e) => ({
        source: e.a,
        target: e.b,
        weight: e.n,
        groups: pairGroups.get(`${e.a}|${e.b}`) ?? [],
      })),
    }
  }
  if (parts[0] === 'groups' && parts[1]) {
    const g = groupById.get(parts[1])
    if (!g) throw new ApiError(404, `Группа ${parts[1]} не найдена`)
    return groupOut(g)
  }
  if (parts[0] === 'groups') {
    const offset = Number(q.get('offset') ?? 0)
    const limit = Number(q.get('limit') ?? 200)
    return selectGroups(q).slice(offset, offset + limit).map(groupOut)
  }

  if (parts[0] === 'tenders' && parts.length === 1) {
    let df = tenders
    let hidden = 0
    const level = q.get('risk_level')
    const region = q.get('region')
    const category = q.get('category')
    const min = q.get('min_score')
    const text = q.get('q')
    if (level) df = df.filter((t) => t.risk_level === level)
    else if (!bool(q.get('include_insufficient'))) {
      hidden = df.filter((t) => t.risk_level === INSUFFICIENT).length
      df = df.filter((t) => t.risk_level !== INSUFFICIENT)
    }
    if (region) df = df.filter((t) => t.region === region)
    if (category) df = df.filter((t) => t.category === category)
    if (min) df = df.filter((t) => (t.risk_score ?? -1) >= Number(min))
    if (text) {
      const s = text.toLowerCase()
      df = df.filter((t) =>
        [t.tender_id, t.lot_number, t.title, t.customer_name].some((v) => String(v ?? '').toLowerCase().includes(s)),
      )
    }
    const offset = Number(q.get('offset') ?? 0)
    const limit = Number(q.get('limit') ?? 100)
    const items: TenderShort[] = df.slice(offset, offset + limit).map((t) => ({
      ...(Object.fromEntries(LIST_COLS.map((c) => [c, t[c] ?? null])) as unknown as TenderShort),
      winner_name: t.winner_id ? nameOf(t.winner_id) : null,
      top_reasons: reasons[t.tender_id] ?? [],
    }))
    return { total: df.length, items, hidden_insufficient: hidden }
  }

  if (parts[0] === 'tenders' && parts[1]) {
    const t = tenderById.get(parts[1])
    if (!t) throw new ApiError(404, `Лот ${parts[1]} не найден`)
    const start = t.starting_price_uzs ?? null
    const b = [...(bidsByTender.get(t.tender_id) ?? [])]
      .sort((x, y) => x.bid_amount - y.bid_amount)
      .map((x) => ({
        ...x,
        bidder_name: nameOf(x.bidder_id),
        ...(start
          ? { is_start_price: Math.abs(x.bid_amount - start) <= START_TOL, discount_from_start: 1 - x.bid_amount / start }
          : {}),
      }))
    const expl = explanations[t.tender_id] ?? []
    const gid = t.coalition_group_id
    return {
      tender: t,
      risk_score: t.risk_score,
      risk_level: t.risk_level,
      top_reasons: reasons[t.tender_id] ?? [],
      reasons: (reasons[t.tender_id] ?? []).map((text) => ({ text, url: t.protocol_url ?? t.source_url ?? null })),
      explanation: expl,
      bids: b,
      title: t.title,
      customer_name: t.customer_name,
      starting_price_uzs: start,
      protocol_url: t.protocol_url ?? null,
      source_url: t.source_url ?? null,
      winner_name: t.winner_id ? nameOf(t.winner_id) : null,
      group: gid ? groupSummary(groupById.get(gid)) : null,
      insufficient_data: t.risk_level === INSUFFICIENT,
    }
  }

  if (parts[0] === 'companies' && parts.length === 1) {
    const text = (q.get('q') ?? '').toLowerCase()
    const df = text
      ? companies.filter((c) => c.company_id.includes(text) || String(c.name ?? '').toLowerCase().includes(text))
      : companies
    const offset = Number(q.get('offset') ?? 0)
    const limit = Number(q.get('limit') ?? 500)
    const nPos = new Map<string, number>()
    groups.filter((g) => (g.score ?? 0) > 0).forEach((g) => g.members.forEach((m) => nPos.set(m, (nPos.get(m) ?? 0) + 1)))
    return {
      total: df.length,
      items: df.slice(offset, offset + limit).map((c) => ({
        company_id: c.company_id,
        name: c.name,
        region: c.region,
        risk_score: c.risk_score,
        n_bids: c.n_bids,
        n_wins: c.n_wins,
        n_scored: c.n_scored,
        win_rate: c.win_rate,
        group_id: c.group_id,
        n_groups_positive: nPos.get(c.company_id) ?? 0,
      })),
    }
  }

  if (parts[0] === 'companies' && parts[1]) {
    const c = companyById.get(parts[1])
    if (!c) throw new ApiError(404, `Компания ${parts[1]} не найдена`)
    const limit = Number(q.get('history_limit') ?? 200)
    const history = (bidsByCompany.get(c.company_id) ?? [])
      .map((b) => {
        const t = tenderById.get(b.tender_id)!
        return {
          ...b,
          announce_date: t.announce_date,
          title: t.title,
          region: t.region,
          category: t.category,
          procuring_entity: t.procuring_entity,
          estimated_price: t.estimated_price,
          risk_score: t.risk_score,
          risk_level: t.risk_level,
        }
      })
      .sort((a, b) => String(a.announce_date).localeCompare(String(b.announce_date)))
    const g = c.group_id ? groupById.get(c.group_id) ?? null : null
    return {
      company: c,
      group: g,
      groups: groups.filter((x) => (x.score ?? 0) > 0 && x.members.includes(c.company_id)).map(groupSummary),
      history: limit ? history.slice(-limit) : [],
    }
  }
  throw new ApiError(404, 'Not Found')
}

/** POST /score: та же прозрачная формула, что и в данных (без истории — только роли в самом лоте). */
export async function mockPostForm(path: string, form: FormData): Promise<unknown> {
  await delay(600)
  if (path !== '/score') throw new ApiError(404, 'Not Found')
  const file = form.get('file')
  if (!(file instanceof File)) throw new ApiError(422, "Нужен файл заявок в поле 'file'")
  const parsed = Papa.parse<Record<string, string>>(await file.text(), { header: true, skipEmptyLines: true })
  const cols = parsed.meta.fields ?? []
  const idCol = cols.includes('bidder_id') ? 'bidder_id' : cols.includes('company_stir') ? 'company_stir' : null
  const amtCol = cols.includes('bid_amount') ? 'bid_amount' : cols.includes('bid_price_uzs') ? 'bid_price_uzs' : null
  if (!cols.includes('tender_id') || !idCol || !amtCol) {
    throw new ApiError(422, 'В заявках нужны колонки: tender_id, bidder_id, bid_amount (или tender_id, company_stir, bid_price_uzs)')
  }
  // стартовая цена — из файла лотов, из известных лотов или максимальная ставка
  const startOf = new Map<string, number>()
  const tf = form.get('tenders_file')
  if (tf instanceof File) {
    const tp = Papa.parse<Record<string, string>>(await tf.text(), { header: true, skipEmptyLines: true })
    for (const r of tp.data) {
      const v = Number(r.starting_price_uzs ?? r.estimated_price)
      if (r.tender_id && Number.isFinite(v) && v > 0) startOf.set(r.tender_id, v)
    }
  }
  const byTender = new Map<string, Record<string, string>[]>()
  for (const r of parsed.data) {
    ;(byTender.get(r.tender_id) ?? byTender.set(r.tender_id, []).get(r.tender_id)!).push(r)
  }
  const positive = groups.filter((g) => (g.score ?? 0) > 0)
  const items: ScoredTender[] = []
  for (const [tid, rows] of byTender) {
    const bids = rows
      .map((r) => ({
        id: String(r[idCol]),
        amount: Number(r[amtCol]),
        winner: bool(String(r.is_winner ?? '').toLowerCase()),
        disq: bool(String(r.is_disqualified ?? '').toLowerCase()),
      }))
      .filter((b) => Number.isFinite(b.amount) && b.amount > 0)
    if (!bids.length) continue
    const start =
      startOf.get(tid) ?? (tenderById.get(tid)?.starting_price_uzs as number | undefined) ?? Math.max(...bids.map((b) => b.amount))
    const winner = bids.find((b) => b.winner) ?? [...bids].sort((a, b) => a.amount - b.amount)[0]
    const others = bids.filter((b) => b !== winner && !b.disq)
    const reserve = [...others].sort((a, b) => a.amount - b.amount)[0]
    const ids = new Set(bids.map((b) => b.id))
    const group = positive.find((g) => g.members.every((m) => ids.has(m)))
    const cover = others.some((b) => Math.abs(b.amount - start) <= START_TOL) && winner.amount < start ? 1 : 0
    const rel = reserve ? reserve.amount / winner.amount - 1 : 0
    const contrib: Record<string, number> = {
      coalition_score: WEIGHTS.coalition_score * (group?.score ?? 0),
      cover_at_start: WEIGHTS.cover_at_start * cover,
      rel_distance_vs_history: rel > 0 ? WEIGHTS.rel_distance_vs_history * Math.min(rel / 0.05, 1) : 0,
    }
    const texts: Record<string, string> = {
      coalition_score: `Участники входят в группу ${group?.group_id ?? ''} с баллом ${(group?.score ?? 0).toFixed(3)}.`,
      cover_at_start: 'Допущенная проигравшая заявка равна стартовой цене при более дешёвой победной.',
      rel_distance_vs_history: `Разрыв между резервом и победителем — ${(rel * 100).toFixed(2)} п. п.`,
    }
    const explanation: Contribution[] = Object.entries(contrib)
      .filter(([, v]) => v > 0)
      .sort((a, b) => b[1] - a[1])
      .map(([f, v]) => ({
        feature: f,
        value: f === 'coalition_score' ? group?.score ?? 0 : f === 'cover_at_start' ? cover : rel,
        contribution: v,
        text: texts[f],
        text_plain: texts[f],
      }))
    const score = Object.values(contrib).reduce((a, b) => a + b, 0)
    const level: RiskLevel = levelOf(score)
    items.push({
      tender_id: tid,
      n_bidders: bids.length,
      starting_price_uzs: start,
      winner_id: winner.id,
      winning_bid: winner.amount,
      coalition_group_id: group?.group_id ?? null,
      cover_at_start: cover,
      rel_distance: rel,
      risk_score: Number(score.toFixed(4)),
      risk_level: level,
      top_reasons: explanation.map((e) => e.text_plain!),
      explanation,
    })
  }
  items.sort((a, b) => (b.risk_score ?? -1) - (a.risk_score ?? -1))
  const by_level: Record<string, number> = {}
  items.forEach((i) => (by_level[i.risk_level] = (by_level[i.risk_level] ?? 0) + 1))
  return { n_tenders: items.length, by_level, items }
}

