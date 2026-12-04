/**
 * Один разговор с чатом инспектора на весь сайт: его видят и боковая панель, и страница /chat.
 * Разговор переживает переходы между страницами и перезагрузку вкладки (sessionStorage).
 */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { streamAgent } from '@/api/client'
import type { AgentMessage } from '@/api/types'
import { ChatContext, type ChatValue, type ScreenCtx, type Turn } from './chat-context'
import { useI18n } from '@/i18n'

const STORE_KEY = 'uzbrias.chat'
const OPEN_KEY = 'uzbrias.chat.open'

function load(): Turn[] {
  try {
    const raw = sessionStorage.getItem(STORE_KEY)
    const v = raw ? (JSON.parse(raw) as Turn[]) : []
    // недописанный ответ после перезагрузки не продолжится — показываем как остановленный
    return v.map((x) => (x.status === 'streaming' ? { ...x, status: 'error', error: 'interrupted' } : x))
  } catch {
    return []
  }
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  const [turns, setTurns] = useState<Turn[]>(load)
  const [open, setOpenState] = useState<boolean>(() => {
    try {
      return localStorage.getItem(OPEN_KEY) === '1'
    } catch {
      return false
    }
  })
  const ctrl = useRef<AbortController | null>(null)
  const busy = turns.some((x) => x.status === 'streaming')

  const setOpen = useCallback((v: boolean | ((v: boolean) => boolean)) => {
    setOpenState((prev) => {
      const next = typeof v === 'function' ? v(prev) : v
      try {
        localStorage.setItem(OPEN_KEY, next ? '1' : '0')
      } catch {
        /* приватный режим */
      }
      return next
    })
  }, [])

  useEffect(() => {
    try {
      sessionStorage.setItem(STORE_KEY, JSON.stringify(turns.slice(-40)))
    } catch {
      /* переполнение или приватный режим — разговор просто не сохранится */
    }
  }, [turns])
  useEffect(() => () => ctrl.current?.abort(), [])

  const patchLast = (f: (x: Turn) => Turn) =>
    setTurns((ts) => {
      const copy = ts.slice()
      copy[copy.length - 1] = f(copy[copy.length - 1])
      return copy
    })

  const turnsRef = useRef(turns)
  turnsRef.current = turns

  const send = useCallback(
    async (text: string, ctx?: ScreenCtx | null) => {
      const q = text.trim()
      if (!q || turnsRef.current.some((x) => x.status === 'streaming')) return
      const useCtx = ctx && !q.toUpperCase().includes(ctx.id.toUpperCase()) ? ctx : null
      const label = useCtx ? t(useCtx.kind === 'lot' ? 'chat.ctx_lot' : 'chat.ctx_company', { id: useCtx.id }) : ''
      const sent = useCtx ? `${q}\n${t('chat.ctx_note', { ctx: label })}` : q
      const history: AgentMessage[] = [
        ...turnsRef.current
          .filter((x) => x.status === 'done' && x.content.trim())
          .map((x) => ({ role: x.role, content: x.sent ?? x.content })),
        { role: 'user', content: sent },
      ]
      const now = Date.now()
      setTurns((ts) => [
        ...ts,
        { role: 'user', content: q, sent, ctx: useCtx, tools: [], status: 'done', startedAt: now },
        { role: 'assistant', content: '', tools: [], status: 'streaming', startedAt: now },
      ])
      const ac = new AbortController()
      ctrl.current = ac
      try {
        await streamAgent(
          history,
          (e) => {
            if (e.type === 'status') patchLast((x) => ({ ...x, step: e.text }))
            else if (e.type === 'text') patchLast((x) => ({ ...x, content: e.text }))
            else if (e.type === 'delta') patchLast((x) => ({ ...x, content: x.content + e.text }))
            else if (e.type === 'tool_call')
              patchLast((x) => ({ ...x, tools: [...x.tools, { name: e.name, input: e.input, summary: e.summary }] }))
            else if (e.type === 'done') patchLast((x) => ({ ...x, content: e.answer, tools: e.tool_calls, done: e, status: 'done' }))
            else if (e.type === 'error') patchLast((x) => ({ ...x, status: 'error', error: e.detail }))
          },
          ac.signal,
        )
        patchLast((x) => (x.status === 'streaming' ? { ...x, status: 'done' } : x))
      } catch (err) {
        if ((err as Error).name === 'AbortError')
          patchLast((x) => ({ ...x, status: 'done', content: x.content || t('chat.stopped') }))
        else
          patchLast((x) => ({
            ...x,
            status: 'error',
            error: (err as Error).message === 'network' ? t('state.offline_title') : (err as Error).message,
          }))
      } finally {
        ctrl.current = null
      }
    },
    [t],
  )

  const value = useMemo<ChatValue>(
    () => ({
      turns,
      busy,
      open,
      setOpen,
      send: (q, ctx) => void send(q, ctx),
      ask: (q, ctx) => {
        setOpen(true)
        void send(q, ctx)
      },
      stop: () => ctrl.current?.abort(),
      reset: () => {
        ctrl.current?.abort()
        setTurns([])
      },
    }),
    [turns, busy, open, setOpen, send],
  )
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>
}
