/** Контекст чата инспектора: типы, хуки и подписи. Провайдер — chat-store.tsx. */
import { createContext, useContext } from 'react'
import { matchPath, useLocation } from 'react-router'
import type { AgentDone, AgentToolCall } from '@/api/types'
import type { TFunc } from '@/i18n'

export interface Turn {
  role: 'user' | 'assistant'
  /** что видит пользователь */
  content: string
  /** что ушло в API (вопрос + контекст экрана) */
  sent?: string
  ctx?: ScreenCtx | null
  tools: AgentToolCall[]
  status: 'streaming' | 'done' | 'error'
  step?: string
  done?: AgentDone
  error?: string
  startedAt: number
}

/** Что открыто на экране: карточка лота или фирмы. */
export interface ScreenCtx {
  kind: 'lot' | 'company'
  id: string
}

export interface ChatValue {
  turns: Turn[]
  busy: boolean
  open: boolean
  setOpen: (v: boolean | ((v: boolean) => boolean)) => void
  /** Отправить вопрос; ctx — контекст экрана (добавляется к вопросу для модели). */
  send: (text: string, ctx?: ScreenCtx | null) => void
  /** Открыть панель и сразу задать вопрос (кнопка «Объяснить лот», палитра команд). */
  ask: (text: string, ctx?: ScreenCtx | null) => void
  stop: () => void
  reset: () => void
}

export const ChatContext = createContext<ChatValue | null>(null)

export function useChat() {
  const v = useContext(ChatContext)
  if (!v) throw new Error('useChat outside ChatProvider')
  return v
}

/** Контекст экрана по адресу: /tenders/:id → лот, /companies/:id → фирма. */
export function useScreenCtx(): ScreenCtx | null {
  const { pathname } = useLocation()
  const lot = matchPath('/tenders/:id', pathname)
  if (lot?.params.id) return { kind: 'lot', id: decodeURIComponent(lot.params.id) }
  const co = matchPath('/companies/:id', pathname)
  if (co?.params.id) return { kind: 'company', id: decodeURIComponent(co.params.id) }
  return null
}

export function ctxLabel(t: TFunc, ctx: ScreenCtx) {
  return t(ctx.kind === 'lot' ? 'chat.ctx_lot' : 'chat.ctx_company', { id: ctx.id })
}
