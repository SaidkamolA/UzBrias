import { ApiError, type AgentEvent } from './types'

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? '/api'
/** Демо-режим без бэкенда: VITE_USE_MOCKS=1. По умолчанию — реальный API. */
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === '1'
/** Без этого заголовка бесплатный ngrok отдаёт HTML-страницу предупреждения вместо ответа API. */
const NGROK = { 'ngrok-skip-browser-warning': '1' }

type Query = Record<string, string | number | boolean | undefined | null>

export function buildPath(path: string, query?: Query): string {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v !== undefined && v !== null && v !== '') params.set(k, String(v))
  }
  const qs = params.toString()
  return qs ? `${path}?${qs}` : path
}

/** Полный адрес ресурса API (для ссылок на скачивание). */
export function apiUrl(path: string, query?: Query): string {
  return `${BASE}${buildPath(path, query)}`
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
  if (USE_MOCKS) {
    const { mockGet } = await import('@/mocks')
    return mockGet(path, query) as T
  }
  let res: Response
  try {
    res = await fetch(apiUrl(path, query), { signal, headers: { ...NGROK, Accept: 'application/json' } })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'network')
  }
  if (!res.ok) throw await parseError(res)
  return res.json() as Promise<T>
}

/** Запрос с телом (PUT / DELETE) — правка критериев. */
export async function apiSend<T>(method: 'PUT' | 'DELETE' | 'POST', path: string, body?: unknown): Promise<T> {
  if (USE_MOCKS) {
    const { mockSend } = await import('@/mocks')
    return mockSend(method, path, body) as T
  }
  let res: Response
  try {
    res = await fetch(apiUrl(path), {
      method,
      headers: { ...NGROK, Accept: 'application/json', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'network')
  }
  if (!res.ok) throw await parseError(res)
  return res.json() as Promise<T>
}

/** Скачивание текстового ресурса API (CSV, Markdown) под заданным именем файла. */
export async function apiDownload(path: string, query: Query | undefined, filename: string): Promise<void> {
  let blob: Blob
  if (USE_MOCKS) {
    const { mockText } = await import('@/mocks')
    const { body, type } = mockText(path, query)
    blob = new Blob([body], { type })
  } else {
    const res = await fetch(apiUrl(path, query), { headers: NGROK })
    if (!res.ok) throw await parseError(res)
    blob = await res.blob()
  }
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** Отправка файла (multipart, поле file). Возвращает JSON ответа. */
export async function apiUpload<T>(path: string, file: File, query?: Query): Promise<T> {
  const form = new FormData()
  form.append('file', file, file.name)
  let res: Response
  try {
    res = await fetch(apiUrl(path, query), { method: 'POST', body: form, headers: NGROK })
  } catch {
    throw new ApiError(0, 'network')
  }
  if (!res.ok) throw await parseError(res)
  return res.json() as Promise<T>
}

/**
 * Чат инспектора: POST /agent/chat/stream (SSE: status / tool_call / text / done / error).
 * Ошибка HTTP до начала потока бросается как ApiError.
 */
export async function streamAgent(
  messages: { role: 'user' | 'assistant'; content: string }[],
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
      headers: { ...NGROK, 'Content-Type': 'application/json', Accept: 'text/event-stream' },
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
