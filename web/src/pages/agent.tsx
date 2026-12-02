import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ArrowUp, ArrowUpRight, ChevronRight, KeyRound, RotateCcw, Square, Wrench } from 'lucide-react'
import { streamAgent } from '@/api/client'
import { ApiError, type AgentMessage, type AgentToolCall } from '@/api/types'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { errorMessage } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { useI18n, type DictKey } from '@/i18n'
import { Markdown, shortUrl } from '@/lib/markdown'
import { cn } from '@/lib/utils'

interface Turn {
  role: 'user' | 'assistant'
  content: string
  tools: AgentToolCall[]
  sources: string[]
  status: 'streaming' | 'done' | 'error'
  error?: string
}

const QUICK: DictKey[] = ['agent.q1', 'agent.q2', 'agent.q3']

export default function AgentPage() {
  const { t } = useI18n()
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [noKey, setNoKey] = useState<string | null>(null)
  const ctrl = useRef<AbortController | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const busy = turns.some((x) => x.status === 'streaming')

  useEffect(() => {
    const el = scroller.current
    if (el) el.scrollTo({ top: el.scrollHeight })
  }, [turns])
  useEffect(() => () => ctrl.current?.abort(), [])

  const patchLast = (f: (x: Turn) => Turn) =>
    setTurns((ts) => {
      const copy = ts.slice()
      copy[copy.length - 1] = f(copy[copy.length - 1])
      return copy
    })

  const send = async (text: string) => {
    const q = text.trim()
    if (!q || busy) return
    setInput('')
    setNoKey(null)
    const history: AgentMessage[] = [
      ...turns.filter((x) => x.status === 'done' && x.content.trim()).map((x) => ({ role: x.role, content: x.content })),
      { role: 'user', content: q },
    ]
    setTurns((ts) => [
      ...ts,
      { role: 'user', content: q, tools: [], sources: [], status: 'done' },
      { role: 'assistant', content: '', tools: [], sources: [], status: 'streaming' },
    ])
    const ac = new AbortController()
    ctrl.current = ac
    try {
      await streamAgent(
        history,
        (e) => {
          if (e.type === 'text') patchLast((x) => ({ ...x, content: x.content + e.text }))
          else if (e.type === 'tool_call') patchLast((x) => ({ ...x, tools: [...x.tools, { name: e.name, input: e.input, summary: e.summary }] }))
          else if (e.type === 'done')
            patchLast((x) => ({ ...x, content: x.content.trim() ? x.content : e.answer, sources: e.sources ?? [], status: 'done' }))
          else if (e.type === 'error') patchLast((x) => ({ ...x, status: 'error', error: e.detail }))
        },
        ac.signal,
      )
      patchLast((x) => (x.status === 'streaming' ? { ...x, status: 'done' } : x))
    } catch (err) {
      if ((err as Error).name === 'AbortError') {
        patchLast((x) => ({ ...x, status: 'done' }))
      } else if (err instanceof ApiError && err.status === 503) {
        setNoKey(err.message)
        setTurns((ts) => ts.slice(0, -2))
        setInput(q)
      } else {
        patchLast((x) => ({ ...x, status: 'error', error: errorMessage(err, t) }))
      }
    } finally {
      ctrl.current = null
    }
  }

  const reset = () => {
    ctrl.current?.abort()
    setTurns([])
    setNoKey(null)
  }

  return (
    <Page>
      <PageHeader
        title={t('agent.title')}
        tail={t('agent.tail')}
        actions={
          turns.length > 0 && (
            <Button variant="secondary" className="h-10 bg-card px-4 hover:bg-tile" onClick={reset}>
              <RotateCcw /> {t('agent.new')}
            </Button>
          )
        }
      />

      <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
        <div className="flex min-h-[620px] flex-col overflow-hidden rounded-lg border bg-card xl:col-span-2 xl:h-[calc(100svh-15rem)]">
          <div ref={scroller} className="flex-1 overflow-y-auto px-4 py-6 md:px-8" aria-live="polite">
            {noKey ? (
              <NoKey detail={noKey} />
            ) : turns.length === 0 ? (
              <Empty onPick={send} />
            ) : (
              <div className="mx-auto flex max-w-3xl flex-col gap-7">
                {turns.map((x, i) => (x.role === 'user' ? <UserBubble key={i} text={x.content} /> : <Answer key={i} turn={x} />))}
              </div>
            )}
          </div>

          <div className="border-t px-3 pt-3 pb-3 md:px-6 md:pb-5">
            {turns.length > 0 && !busy && (
              <div className="mx-auto mb-3 flex max-w-3xl gap-2 overflow-x-auto pb-1">
                {QUICK.map((k) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => send(t(k))}
                    className="shrink-0 rounded-md border bg-card px-3 py-1.5 text-[0.8125rem] text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground"
                  >
                    {t(k)}
                  </button>
                ))}
              </div>
            )}
            <form
              className="mx-auto flex max-w-3xl items-end gap-2 rounded-[1.5rem] bg-tile p-2 pl-5 focus-within:ring-3 focus-within:ring-ring/30"
              onSubmit={(e) => {
                e.preventDefault()
                send(input)
              }}
            >
              <label htmlFor="agent-input" className="sr-only">
                {t('agent.placeholder')}
              </label>
              <textarea
                id="agent-input"
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault()
                    send(input)
                  }
                }}
                placeholder={t('agent.placeholder')}
                className="field-sizing-content max-h-40 min-h-10 flex-1 resize-none bg-transparent py-2.5 text-[0.9375rem] outline-none placeholder:text-muted-foreground"
              />
              {busy ? (
                <Button type="button" size="icon-lg" className="bg-foreground text-background hover:bg-foreground/85" onClick={() => ctrl.current?.abort()} aria-label={t('agent.stop')}>
                  <Square className="size-3.5 fill-current" />
                </Button>
              ) : (
                <Button type="submit" size="icon-lg" disabled={!input.trim()} aria-label={t('agent.send')}>
                  <ArrowUp className="size-5" />
                </Button>
              )}
            </form>
          </div>
        </div>

        <div className="flex flex-col gap-4 md:gap-5">
          <Panel title={t('agent.about')}>
            <ul className="flex flex-col gap-3">
              {(['agent.about_1', 'agent.about_2', 'agent.about_3'] as const).map((k, i) => (
                <li key={k} className="flex gap-3 text-[0.875rem] leading-relaxed">
                  <span className="tabular flex size-6 shrink-0 items-center justify-center rounded-full bg-tile text-xs font-semibold text-muted-foreground">{i + 1}</span>
                  {t(k)}
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title={t('agent.suggest_title')}>
            <div className="flex flex-col gap-2">
              {QUICK.map((k) => (
                <button
                  key={k}
                  type="button"
                  disabled={busy}
                  onClick={() => send(t(k))}
                  className="group flex items-center gap-3 rounded-lg bg-tile px-4 py-3.5 text-left text-[0.875rem] transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50"
                >
                  <span className="flex-1">{t(k)}</span>
                  <ArrowUpRight className="size-4 shrink-0 opacity-50 group-hover:opacity-100" />
                </button>
              ))}
            </div>
          </Panel>
        </div>
      </section>
    </Page>
  )
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-[1.25rem] rounded-br-md bg-foreground px-4 py-2.5 text-[0.9375rem] leading-relaxed whitespace-pre-wrap text-background">{text}</div>
    </div>
  )
}

function Answer({ turn }: { turn: Turn }) {
  const { t } = useI18n()
  const waiting = turn.status === 'streaming' && !turn.content
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-primary text-[0.6875rem] font-bold text-primary-foreground" aria-hidden>
        UB
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <span className="sr-only">{t('agent.bot')}</span>
        {turn.tools.length > 0 && (
          <div className="flex flex-col gap-1.5">
            {turn.tools.map((c, i) => (
              <ToolChip key={i} call={c} />
            ))}
          </div>
        )}
        {waiting && (
          <span className="flex items-center gap-2 text-sm text-muted-foreground">
            <span className="flex gap-1">
              {[0, 1, 2].map((d) => (
                <span key={d} className="size-1.5 animate-bounce rounded-full bg-primary" style={{ animationDelay: `${d * 120}ms` }} />
              ))}
            </span>
            {t('agent.thinking')}
          </span>
        )}
        {turn.content && (
          <div className={cn(turn.status === 'streaming' && '[&>div>*:last-child]:after:ml-0.5 [&>div>*:last-child]:after:inline-block [&>div>*:last-child]:after:h-4 [&>div>*:last-child]:after:w-1.5 [&>div>*:last-child]:after:animate-pulse [&>div>*:last-child]:after:bg-primary [&>div>*:last-child]:after:align-middle [&>div>*:last-child]:after:content-[""]')}>
            <Markdown text={turn.content} />
          </div>
        )}
        {turn.status === 'error' && (
          <div className="rounded-lg bg-risk-high-soft px-4 py-3 text-[0.8125rem] text-risk-high">
            <span className="font-semibold">{t('agent.error')}: </span>
            {turn.error}
          </div>
        )}
        {turn.sources.length > 0 && (
          <div className="flex flex-col gap-2 pt-1">
            <span className="text-xs text-muted-foreground">{t('agent.sources')}</span>
            <div className="flex flex-wrap gap-1.5">
              {turn.sources.map((u) => (
                <a
                  key={u}
                  href={u}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex max-w-full items-center gap-1 rounded-md border bg-card px-2 py-1 text-xs font-medium text-foreground transition-colors hover:border-primary/50 hover:text-primary"
                >
                  <span className="truncate">{sourceLabel(u)}</span>
                  <ArrowUpRight className="size-3 shrink-0" />
                </a>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

/** «MC-293439 · протокол» вместо длинной ссылки. */
function sourceLabel(u: string) {
  const id = /storage\/(\d+)\/protocol/.exec(u)?.[1] ?? /tender\/(\d+)\/view/.exec(u)?.[1]
  if (id) return `MC-${id} · ${/protocol/.test(u) ? 'PDF' : 'tender.mc.uz'}`
  return shortUrl(u)
}

function ToolChip({ call }: { call: AgentToolCall }) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const args = Object.values(call.input ?? {})
    .map((v) => (Array.isArray(v) ? v.join(', ') : String(v)))
    .join(' · ')
  return (
    <div className="rounded-lg bg-tile text-[0.8125rem]">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full items-center gap-2 px-3 py-2 text-left">
        <Wrench className="size-3.5 shrink-0 text-muted-foreground" />
        <span className="font-mono text-xs font-medium">{call.name}</span>
        {args && <span className="truncate text-xs text-muted-foreground">{args}</span>}
        <ChevronRight className={cn('ml-auto size-3.5 shrink-0 text-muted-foreground transition-transform', open && 'rotate-90')} />
      </button>
      {open && (
        <div className="flex flex-col gap-2 border-t border-card px-3 py-2.5">
          {call.summary && <p className="leading-relaxed">{call.summary}</p>}
          <div>
            <span className="text-xs text-muted-foreground">{t('agent.tool_input')}</span>
            <pre className="mt-1 overflow-x-auto rounded-md bg-card p-2 text-xs">{JSON.stringify(call.input, null, 2)}</pre>
          </div>
        </div>
      )}
    </div>
  )
}

function Empty({ onPick }: { onPick: (q: string) => void }) {
  const { t } = useI18n()
  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col justify-center gap-6 py-6">
      <div className="flex flex-col gap-2">
        <h2 className="text-xl leading-tight font-semibold">{t('agent.empty_title')}</h2>
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {QUICK.map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => onPick(t(k))}
            className={cn(
              'group flex min-h-28 flex-col justify-between gap-4 rounded-lg border bg-card p-4 text-left transition-colors hover:border-primary/50 focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none',
            )}
          >
            <span className="text-[0.9375rem] leading-snug font-medium">{t(k)}</span>
            <span
              className={cn(
                'flex size-7 items-center justify-center self-end rounded-md text-muted-foreground transition-colors group-hover:bg-accent group-hover:text-primary',
              )}
            >
              <ArrowUpRight className="size-4" />
            </span>
          </button>
        ))}
      </div>
    </div>
  )
}

function NoKey({ detail }: { detail: string }) {
  const { t } = useI18n()
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-5 py-8">
      <span className="flex size-10 items-center justify-center rounded-md bg-risk-medium-soft text-risk-medium">
        <KeyRound className="size-5" />
      </span>
      <div className="flex flex-col gap-2">
        <h2 className="text-xl leading-tight font-semibold">{t('agent.nokey_title')}</h2>
        <p className="text-[0.9375rem] leading-relaxed text-muted-foreground">{t('agent.nokey_body')}</p>
      </div>
      <div className="flex flex-col gap-2">
        <span className="text-xs font-medium text-muted-foreground">{t('agent.nokey_how')}</span>
        <pre className="overflow-x-auto rounded-lg bg-tile p-4 text-[0.8125rem] leading-relaxed">
          {'ollama serve           # или LM Studio → Developer → Start server\nollama pull qwen3:8b\n# адрес модели: BIDRIG_LLM_URL в .env (по умолчанию http://localhost:11434/v1)'}
        </pre>
        <p className="text-xs text-muted-foreground">{detail}</p>
      </div>
      <div className="flex flex-col gap-2">
        <span className="text-xs font-medium text-muted-foreground">{t('agent.nokey_meanwhile')}</span>
        <div className="flex flex-wrap gap-2">
          {[
            { to: '/tenders/SYN-001335', label: 'SYN-001335' },
            { to: '/groups?g=P0001', label: 'P0001' },
            { to: '/companies/917665995', label: 'SHAMOL ARXITEKT MAX MCHJ' },
          ].map((l) => (
            <Link key={l.to} to={l.to} className="inline-flex items-center gap-1.5 rounded-md border bg-card px-3 py-2 text-sm font-medium hover:border-primary/50 hover:text-primary">
              {l.label} <ArrowUpRight className="size-3.5" />
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}
