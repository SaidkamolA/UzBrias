/** Мок-реализация эндпоинтов app/api.py поверх синтетики из ./data. */
import Papa from 'papaparse'
import { ApiError, type ScoredTender, type TenderShort } from '@/api/types'
import {
  bidsByCompany,
  bidsByTender,
  companies,
  companyById,
  explanations,
  groups,
  metrics,
  reasons,
  screenTender,
  tenders,
} from './data'

const delay = (ms = 120 + Math.random() * 260) => new Promise((r) => setTimeout(r, ms))
const nameOf = (id: string) => companyById.get(id)?.name ?? id
const tenderById = new Map(tenders.map((t) => [t.tender_id, t]))
const LIST_COLS = [
  'tender_id',
  'procuring_entity',
  'region',
  'category',
  'announce_date',
  'estimated_price',
  'n_bidders',
  'winner_id',
  'winning_bid',
  'risk_score',
  'risk_level',
] as const

export async function mockGet(url: string): Promise<unknown> {
  await delay()
  const u = new URL(url, 'http://mock')
  const q = u.searchParams
  const parts = u.pathname.split('/').filter(Boolean).map(decodeURIComponent)

  if (parts[0] === 'health') {
    return { status: 'ok', artifacts: 'mocks', n_tenders: tenders.length, n_companies: companies.length, n_groups: groups.length }
  }
  if (parts[0] === 'metrics') return metrics
  if (parts[0] === 'groups') {
    const min = q.get('min_score')
    return groups
      .filter((g) => min === null || (g.score ?? 0) >= Number(min))
      .map((g) => ({ ...g, member_names: g.members.map(nameOf) }))
  }
  if (parts[0] === 'tenders' && parts.length === 1) {
    let df = tenders
    const level = q.get('risk_level')
    const region = q.get('region')
    const category = q.get('category')
    const min = q.get('min_score')
    if (level) df = df.filter((t) => t.risk_level === level)
    if (region) df = df.filter((t) => t.region === region)
    if (category) df = df.filter((t) => t.category === category)
    if (min) df = df.filter((t) => t.risk_score >= Number(min))
    const offset = Number(q.get('offset') ?? 0)
    const limit = Number(q.get('limit') ?? 100)
    const items: TenderShort[] = df.slice(offset, offset + limit).map((t) => ({
      ...(Object.fromEntries(LIST_COLS.map((c) => [c, t[c]])) as unknown as TenderShort),
      top_reasons: reasons[t.tender_id] ?? [],
    }))
    return { total: df.length, items }
  }
  if (parts[0] === 'tenders' && parts[1]) {
    const t = tenderById.get(parts[1])
    if (!t) throw new ApiError(404, `Тендер ${parts[1]} не найден`)
    const b = [...(bidsByTender.get(t.tender_id) ?? [])]
      .sort((x, y) => x.bid_amount - y.bid_amount)
      .map((x) => ({ ...x, bidder_name: nameOf(x.bidder_id) }))
    return {
      tender: t,
      risk_score: t.risk_score,
      risk_level: t.risk_level,
      top_reasons: reasons[t.tender_id] ?? [],
      explanation: explanations[t.tender_id] ?? [],
      bids: b,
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
          region: t.region,
          category: t.category,
          procuring_entity: t.procuring_entity,
          estimated_price: t.estimated_price,
          risk_score: t.risk_score,
          risk_level: t.risk_level,
        }
      })
      .sort((a, b) => String(a.announce_date).localeCompare(String(b.announce_date)))
    const g = c.group_id ? groups.find((x) => x.group_id === c.group_id) ?? null : null
    return { company: c, group: g, history: history.slice(-limit) }
  }
  throw new ApiError(404, 'Not Found')
}

export async function mockPostForm(path: string, form: FormData): Promise<unknown> {
  await delay(600)
  if (path !== '/score') throw new ApiError(404, 'Not Found')
  const file = form.get('file')
  if (!(file instanceof File)) throw new ApiError(422, "Нужен файл ставок в поле 'file'")
  const parsed = Papa.parse<Record<string, string>>(await file.text(), { header: true, skipEmptyLines: true })
  const cols = parsed.meta.fields ?? []
  const required = ['bid_amount', 'bidder_id', 'tender_id']
  if (!required.every((c) => cols.includes(c))) {
    throw new ApiError(422, `В ставках нужны колонки: ${required.join(', ')}`)
  }
  const byTender = new Map<string, Record<string, string>[]>()
  for (const r of parsed.data) {
    ;(byTender.get(r.tender_id) ?? byTender.set(r.tender_id, []).get(r.tender_id)!).push(r)
  }
  const items: ScoredTender[] = []
  for (const [tid, rows] of byTender) {
    const amounts = rows.map((r) => Number(r.bid_amount)).filter((x) => Number.isFinite(x) && x > 0)
    if (!amounts.length) continue
    const times = rows.map((r) => (r.submit_time ? Date.parse(r.submit_time) / 6e4 : 0))
    const s = screenTender(amounts, times, null, 0, 0.1, 0.2)
    items.push({
      tender_id: tid,
      ...Object.fromEntries(Object.entries(s.features).map(([k, v]) => [k, Number(v.toFixed(4))])),
      risk_score: Number(s.score.toFixed(4)),
      risk_level: s.score >= 0.7 ? 'high' : s.score >= 0.4 ? 'medium' : 'low',
      top_reasons: s.reasons,
      explanation: s.explanation,
    })
  }
  items.sort((a, b) => b.risk_score - a.risk_score)
  const by_level: Record<string, number> = {}
  items.forEach((i) => (by_level[i.risk_level] = (by_level[i.risk_level] ?? 0) + 1))
  return { n_tenders: items.length, by_level, items }
}
