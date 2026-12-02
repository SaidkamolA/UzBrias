import type { CompanyDetail, HistoryRow } from '@/api/types'

export interface CoEdge {
  a: string
  b: string
  n: number
}

/** Пары компаний и число совместных тендеров — по историям участия (GET /companies/{id}). */
export function coBidding(details: CompanyDetail[], minShared = 1): CoEdge[] {
  const byTender = new Map<string, string[]>()
  for (const d of details) {
    const id = d.company.company_id
    const seen = new Set<string>()
    for (const h of d.history) {
      if (seen.has(h.tender_id)) continue
      seen.add(h.tender_id)
      const list = byTender.get(h.tender_id)
      if (list) list.push(id)
      else byTender.set(h.tender_id, [id])
    }
  }
  const pairs = new Map<string, CoEdge>()
  for (const ids of byTender.values()) {
    if (ids.length < 2) continue
    const s = [...ids].sort()
    for (let i = 0; i < s.length; i++)
      for (let j = i + 1; j < s.length; j++) {
        const key = `${s[i]}|${s[j]}`
        const e = pairs.get(key)
        if (e) e.n++
        else pairs.set(key, { a: s[i], b: s[j], n: 1 })
      }
  }
  return [...pairs.values()].filter((e) => e.n >= minShared)
}

/** Победы членов группы в тендерах, где участвовали минимум двое из группы. */
export function groupWins(details: CompanyDetail[], members: string[]): (HistoryRow & { name: string })[] {
  const set = new Set(members)
  const mine = details.filter((d) => set.has(d.company.company_id))
  const count = new Map<string, number>()
  for (const d of mine) {
    for (const t of new Set(d.history.map((h) => h.tender_id))) count.set(t, (count.get(t) ?? 0) + 1)
  }
  const out: (HistoryRow & { name: string })[] = []
  for (const d of mine) {
    for (const h of d.history) {
      if (h.is_winner === 1 && (count.get(h.tender_id) ?? 0) >= 2) {
        out.push({ ...h, name: d.company.name ?? d.company.company_id })
      }
    }
  }
  return out.sort((x, y) => String(x.announce_date).localeCompare(String(y.announce_date)))
}
