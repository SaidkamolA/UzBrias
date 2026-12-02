import { ApiError, type AgentEvent, type AgentMessage } from './types'

/** Моки включаются через VITE_USE_MOCKS=1 — тогда сеть не используется вовсе. */
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === '1'
const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? '/api'

type Query = Record<string, string | number | boolean | undefined | null>

export function buildPath(path: string, query?: Query): string {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v !== undefined && v !== null && v !== '') params.set(k, String(v))
  }
  const qs = params.toString()
  return qs ? `${path}?${qs}` : path
}

async function parseError(res: Response): Promise<ApiError> {
  let message = res.statusText || `HTTP ${res.status}`
  try {
    const body = await res.json()
    if (typeof body?.detail === 'string') message = body.detail
    else if (Array.isArray(body?.detail)) message = body.detail.map((d: { msg?: string }) => d.msg).join('; ')
  } catch {
    /* тело не JSON */
  }
  return new ApiError(res.status, message)
}

export async function apiGet<T>(path: string, query?: Query, signal?: AbortSignal): Promise<T> {
  const url = buildPath(path, query)
  if (USE_MOCKS) {
    const { mockGet } = await import('@/mocks/router')
    return mockGet(url) as Promise<T>
  }
  let res: Response
  try {
    res = await fetch(`${BASE}${url}`, { signal, headers: { Accept: 'application/json' } })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'network')
  }
  if (!res.ok) throw await parseError(res)
  return res.json() as Promise<T>
}

export async function apiPostForm<T>(path: string, form: FormData): Promise<T> {
  if (USE_MOCKS) {
    const { mockPostForm } = await import('@/mocks/router')
    return mockPostForm(path, form) as Promise<T>
  }
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { method: 'POST', body: form })
  } catch {
    throw new ApiError(0, 'network')
  }
  if (!res.ok) throw await parseError(res)
  return res.json() as Promise<T>
}

/**
 * Потоковый чат агента: POST /agent/chat/stream (SSE, события text / tool_call / done / error).
 * Ошибка HTTP до начала потока (503 без ключа, 422) бросается как ApiError.
 */
export async function streamAgent(
  messages: AgentMessage[],
  onEvent: (e: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  if (USE_MOCKS) {
    const { mockAgentStream } = await import('@/mocks/agent')
    return mockAgentStream(messages, onEvent, signal)
  }
  let res: Response
  try {
    res = await fetch(`${BASE}/agent/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ messages }),
      signal,
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'network')
  }
  if (!res.ok || !res.body) throw await parseError(res)
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += value
    let sep: number
    while ((sep = buf.search(/\r?\n\r?\n/)) >= 0) {
      const chunk = buf.slice(0, sep)
      buf = buf.slice(sep).replace(/^\r?\n\r?\n/, '')
      let kind = 'message'
      const data: string[] = []
      for (const line of chunk.split(/\r?\n/)) {
        if (line.startsWith('event:')) kind = line.slice(6).trim()
        else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
      }
      if (!data.length) continue
      try {
        onEvent({ type: kind, ...JSON.parse(data.join('\n')) } as AgentEvent)
      } catch {
        /* битый фрагмент — пропускаем */
      }
    }
  }
}
