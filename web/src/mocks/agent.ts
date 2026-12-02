/**
 * Фейковый поток агента инспектора (POST /agent/chat/stream) для режима VITE_USE_MOCKS=1.
 * Повторяет порядок событий реального SSE: tool_call → text (фрагменты) → done.
 * Сообщение со словом «503» или «nokey» имитирует отсутствие ANTHROPIC_API_KEY.
 */
import { ApiError, type AgentEvent, type AgentMessage, type AgentToolCall } from '@/api/types'
import { bidsByTender, groupById, nameOf, tenderById } from './data'

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException('Aborted', 'AbortError'))
    const id = setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(id)
        reject(new DOMException('Aborted', 'AbortError'))
      },
      { once: true },
    )
  })

const isUz = (s: string) => /[‘ʻ’]|o‘|g‘|\b(kim|qaysi|qanday|lot(da|ida|lar)?|ko‘rsat|kompaniya|buyurtmachi|g‘olib)\b/i.test(s)
const fmt = (n: number | null | undefined) => (n == null ? '—' : new Intl.NumberFormat('ru-RU').format(n))
const pct = (x: number) => `${(x * 100).toFixed(1).replace('.', ',')}%`

interface Scenario {
  calls: AgentToolCall[]
  answer: string
  sources: string[]
}

function lotScenario(id: string, uz: boolean): Scenario {
  const t = tenderById.get(id)
  if (!t) {
    return {
      calls: [{ name: 'get_lot', input: { tender_id: id }, summary: `лот ${id} не найден` }],
      answer: uz ? `${id} loti ma’lumotlarda topilmadi.` : `Лот ${id} в данных не найден.`,
      sources: [],
    }
  }
  const bids = [...(bidsByTender.get(id) ?? [])].sort((a, b) => a.bid_amount - b.bid_amount)
  const start = Number(t.starting_price_uzs ?? 0)
  const lines = bids.map((b) => {
    const name = nameOf(b.bidder_id)
    const atStart = Math.abs(b.bid_amount - start) <= 0.01
    const tag = b.is_winner
      ? uz ? '**g‘olib**' : '**победитель**'
      : atStart ? (uz ? 'boshlang‘ich narxda' : 'ровно стартовая цена') : uz ? 'zaxira' : 'резерв'
    return `- ${name} (${uz ? 'STIR' : 'ИНН'} ${b.bidder_id}) — ${fmt(b.bid_amount)} ${uz ? 'so‘m' : 'сум'}, ${tag}${start ? `, ${uz ? 'chegirma' : 'скидка'} ${pct(1 - b.bid_amount / start)}` : ''}`
  })
  const winner = bids.find((b) => b.is_winner)
  const sources = [t.protocol_url, t.source_url].filter((x): x is string => !!x)
  const answer = uz
    ? `**${id}** loti — ${t.customer_name}, ${t.region}. Boshlang‘ich narx ${fmt(start)} so‘m.\n\nIshtirokchilar (${bids.length}):\n${lines.join('\n')}\n\nG‘olib — ${winner ? nameOf(winner.bidder_id) : '—'}. 5% chegirma — qonuniy chegara (46-son qaror), o‘zi signal emas; e’tibor bering: yutqazgan taklif aynan boshlang‘ich narxda.\n\nManba: [bayonnoma (PDF)](${t.protocol_url}).`
    : `Лот **${id}** — заказчик ${t.customer_name}, ${t.region}. Стартовая цена ${fmt(start)} сум.\n\nУчастники (${bids.length}):\n${lines.join('\n')}\n\nПобедитель — ${winner ? nameOf(winner.bidder_id) : '—'}. Скидка 5% — законный предел (постановление № 46), сама по себе не сигнал; настораживает другое: проигравшая заявка подана ровно по стартовой цене.\n\nИсточник: [протокол (PDF)](${t.protocol_url}).`
  return {
    calls: [{ name: 'get_lot', input: { tender_id: id }, summary: `${bids.length} заявки, победитель ${winner ? nameOf(winner.bidder_id) : '—'}` }],
    answer,
    sources,
  }
}

function pairScenario(uz: boolean): Scenario {
  const g = groupById.get('G0001')!
  const shared = g.shared_tenders ?? []
  const directed = shared.filter((s) => s.directed_cover)
  const [a, b] = g.members
  const list = directed
    .map((s) => {
      const t = tenderById.get(s.tender_id)!
      return `- [${s.tender_id}](${s.protocol_url}) — ${fmt(Number(t.starting_price_uzs))} → ${fmt(Number(t.winning_bid))} ${uz ? 'so‘m' : 'сум'}`
    })
    .join('\n')
  const answer = uz
    ? `${nameOf(a)} va ${nameOf(b)} **${shared.length}** ta lotda birga qatnashgan. Ulardan **${directed.length}** tasida faqat shu ikki kompaniya bo‘lgan: biri boshlang‘ich narxni bergan, ikkinchisi 5% arzonroq taklif bilan yutgan:\n\n${list}\n\nBu ayblov emas — hujjatli tekshiruv uchun navbat.`
    : `${nameOf(a)} и ${nameOf(b)} вместе участвовали в **${shared.length}** лотах. В **${directed.length}** из них были только эти две компании: одна подавала стартовую цену, другая выигрывала на 5% ниже:\n\n${list}\n\nЭто не обвинение, а повод для документальной проверки.`
  return {
    calls: [
      {
        name: 'find_lots_with_companies',
        input: { company_stirs: [a, b] },
        summary: `${shared.length} совместных лотов, ${directed.length} — только эта пара`,
      },
    ],
    answer,
    sources: directed.map((s) => s.protocol_url).filter((x): x is string => !!x),
  }
}

function topPairsScenario(uz: boolean): Scenario {
  const t = tenderById.get('MC-293439')!
  const cands = ['G0001', 'G0002', 'G0006'].map((id) => groupById.get(id)!).filter(Boolean)
  const rows = cands.map(
    (g, i) => `${i + 1}. ${g.members.map(nameOf).join(' + ')} — ${g.n_shared_tenders} ${uz ? 'ta lot' : 'лот(ов)'}, ${uz ? 'ball' : 'балл'} ${(g.score ?? 0).toFixed(3)}`,
  )
  const answer = uz
    ? `${t.customer_name} buyurtmachisida eng ko‘p uchraydigan juftliklar:\n\n${rows.join('\n')}\n\nFaqat to‘liq takliflar arxivi bor lotlar hisobga olingan.`
    : `Самые частые пары у заказчика ${t.customer_name}:\n\n${rows.join('\n')}\n\nУчтены только лоты, по которым опубликован полный комплект заявок.`
  return {
    calls: [
      { name: 'top_pairs', input: { customer_stir: String(t.customer_stir), limit: 3 }, summary: `${rows.length} пары по числу совместных лотов` },
    ],
    answer,
    sources: [String(t.source_url)],
  }
}

function fallback(uz: boolean): Scenario {
  return {
    calls: [{ name: 'get_risk', input: { limit: 5 }, summary: '5 лотов уровня high, группа G0001 первая' }],
    answer: uz
      ? 'Demo rejimida men lot raqami (masalan, MC-293439), kompaniyalar juftligi yoki buyurtmachi bo‘yicha savollarga javob beraman. Tekshiruv navbatining boshida G0001 guruhi turibdi.'
      : 'В демо-режиме я отвечаю на вопросы о лоте (например, MC-293439), о паре компаний или о заказчике. Сейчас в начале очереди проверки — группа G0001 и её 5 лотов уровня high.',
    sources: [],
  }
}

function pick(q: string): Scenario {
  const uz = isUz(q)
  const lot = q.match(/MC-\d+/i)?.[0]?.toUpperCase()
  if (/пар|pair|juftlik|заказчик|buyurtmachi/i.test(q) && !lot) return topPairsScenario(uz)
  if (/ещё|еще|встречал|boshqa|yana|qayerda/i.test(q)) return pairScenario(uz)
  if (lot) return lotScenario(lot, uz)
  return fallback(uz)
}

export async function mockAgentStream(
  messages: AgentMessage[],
  onEvent: (e: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const last = [...messages].reverse().find((m) => m.role === 'user')?.content ?? ''
  await sleep(250, signal)
  if (/\b503\b|nokey/i.test(last)) {
    throw new ApiError(
      503,
      'Не задан ANTHROPIC_API_KEY. Экспортируйте ключ в окружение перед запуском: export ANTHROPIC_API_KEY=... (ключ не хранится в репозитории).',
    )
  }
  const sc = pick(last)
  for (const c of sc.calls) {
    await sleep(500, signal)
    onEvent({ type: 'tool_call', ...c })
  }
  const tokens = sc.answer.match(/\S+\s*|\s+/g) ?? [sc.answer]
  for (let i = 0; i < tokens.length; i += 3) {
    await sleep(20 + Math.random() * 20, signal)
    onEvent({ type: 'text', text: tokens.slice(i, i + 3).join('') })
  }
  onEvent({
    type: 'done',
    answer: sc.answer,
    tool_calls: sc.calls,
    sources: sc.sources,
    model: 'mock',
    usage: { input_tokens: 0, output_tokens: 0 },
  })
}
