/**
 * Демо-чат для режима без сервера (VITE_USE_MOCKS=1): события того же вида, что у POST /agent/chat/stream.
 * Ответы выдуманы и честно помечены как демо; модель не вызывается.
 */
import type { AgentEvent, AgentStatus } from '@/api/types'

export const mockAgentStatus: AgentStatus = {
  mode: 'local',
  backend: 'local',
  model: 'qwen3:8b',
  base_url: 'http://100.64.0.10:11434/v1',
  available: true,
  latency_ms: 42,
  offline: true,
  grounding: true,
  classifier_loaded: true,
}

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      clearTimeout(t)
      reject(new DOMException('aborted', 'AbortError'))
    })
  })

export async function mockAgentStream(
  messages: { role: string; content: string }[],
  onEvent: (e: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const q = messages[messages.length - 1]?.content ?? ''
  const uz = !/[а-яё]/i.test(q)
  const lot = /\b[A-Z]{1,4}-\d+\b/i.exec(q)?.[0]?.toUpperCase() ?? 'DEMO-0001'
  const t0 = Date.now()
  onEvent({ type: 'status', text: uz ? 'Savol ustida óylayapman…' : 'Думаю над вопросом…' })
  await sleep(500, signal)
  onEvent({ type: 'status', text: uz ? `${lot} lotini qidiryapman…` : `Ищу лот ${lot}…` })
  await sleep(600, signal)
  const call = { name: 'get_risk', input: { tender_id: lot }, summary: `${lot}: демо-ответ` }
  onEvent({ type: 'tool_call', ...call })
  onEvent({ type: 'status', text: uz ? 'Javob yozyapman…' : 'Пишу ответ…' })
  await sleep(700, signal)
  const answer = uz
    ? `**Demo rejimi.** Bu javob namunaviy: haqiqiy model çaqirilmadi.\n\n- ${lot} lotining kartoçkasi: [${lot}](/tenders/${lot})\n\nBu tekşiruv uçun asos, til biriktiriş isboti emas.`
    : `**Демо-режим.** Это образец ответа: настоящая модель не вызывалась.\n\n- Карточка лота: [${lot}](/tenders/${lot})\n\nЭто повод для проверки, а не доказательство сговора.`
  onEvent({ type: 'text', text: answer })
  onEvent({
    type: 'done',
    answer,
    tool_calls: [call],
    sources: [`/tenders/${lot}`],
    model: 'qwen3:8b',
    mode: 'llm',
    unverified: [],
    elapsed_ms: Date.now() - t0,
  })
}
