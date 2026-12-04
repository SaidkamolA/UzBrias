/** Элементы чата, общие для боковой панели и страницы /chat. */
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import {
  ArrowRight,
  ArrowUp,
  BarChart3,
  Building2,
  ChevronRight,
  FileSearch,
  HelpCircle,
  Network,
  Sparkles,
  Square,
  X,
  type LucideIcon,
} from 'lucide-react'
import { useAgentStatus, useOverview } from '@/api/hooks'
import { HelpTip } from '@/components/app/kit'
import { useI18n, type DictKey } from '@/i18n'
import { normUz } from '@/lib/datatext'
import { A, Markdown } from '@/lib/markdown'
import { shortUrl } from '@/lib/url'
import { cn } from '@/lib/utils'
import { LogoMark } from '@/components/brand/logo'
import { ctxLabel, useChat, type ScreenCtx, type Turn } from './chat-context'

type Variant = 'page' | 'panel'

/* ------------------------------------------------------------------ режим */

export function ModeBadge({ compact }: { compact?: boolean }) {
  const { t } = useI18n()
  const s = useAgentStatus()
  let tone = 'var(--muted-foreground)'
  let text = t('chat.mode_checking')
  let live = false
  if (s.isError) {
    tone = 'var(--lvl-high)'
    text = t('chat.mode_no_server')
  } else if (s.data) {
    if (s.data.backend === 'templates') text = t('chat.mode_templates')
    else if (s.data.available) {
      tone = 'var(--lvl-low)'
      text = compact ? s.data.model : t('chat.mode_local', { model: s.data.model })
      live = true
    } else {
      tone = 'var(--lvl-high)'
      text = compact ? t('chat.mode_templates') : t('chat.mode_down')
    }
  }
  return (
    <span className="inline-flex items-center gap-2 text-[0.8125rem] text-muted-foreground" role="status" aria-live="polite">
      <span className="relative flex size-2" aria-hidden>
        {live && <span className="absolute inset-0 animate-ping rounded-full opacity-40" style={{ background: tone }} />}
        <span className="relative size-2 rounded-full" style={{ background: tone }} />
      </span>
      <span className="ident">{text}</span>
      {!compact && <HelpTip label={t('chat.mode_help_title')}>{t('chat.mode_help')}</HelpTip>}
    </span>
  )
}

/* ------------------------------------------------------------------ таймер */

function useSeconds(since: number) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(id)
  }, [])
  return Math.max(0, Math.floor((now - since) / 1000))
}

function Elapsed({ since }: { since: number }) {
  const { lang } = useI18n()
  const s = useSeconds(since)
  return (
    <span className="ident tabular-nums">
      {Math.floor(s / 60)}:{String(s % 60).padStart(2, '0')}
      <span className="sr-only"> {lang === 'uz' ? 's' : 'с'}</span>
    </span>
  )
}

const hhmm = (ms: number) => new Date(ms).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })

/* ------------------------------------------------------------------ ход работы */

function WorkLog({ turn }: { turn: Turn }) {
  const { t } = useI18n()
  return (
    <div className="my-1 rounded-xl bg-subtle px-3 py-2.5" role="status" aria-live="polite">
      <p className="eyebrow mb-1.5 flex items-center gap-2">
        {t('chat.working')} · <Elapsed since={turn.startedAt} />
      </p>
      <ol className="flex flex-col gap-1 text-sm">
        {turn.tools.map((c, i) => (
          <li key={i} className="flex gap-2 text-muted-foreground">
            <span className="ident text-lvl-low" aria-hidden>
              ✓
            </span>
            {c.summary}
          </li>
        ))}
        <li className="flex items-center gap-2">
          <span className="ident text-primary" aria-hidden>
            →
          </span>
          {turn.step ?? t('chat.thinking')}
          <span className="inline-block h-4 w-[3px] animate-pulse bg-primary" aria-hidden />
        </li>
      </ol>
    </div>
  )
}

/* ------------------------------------------------------------------ ответ */

function Sources({ urls, variant }: { urls: string[]; variant: Variant }) {
  const { t } = useI18n()
  if (!urls.length) return null
  return (
    <div className={cn(variant === 'page' && 'lg:border-l lg:border-rule lg:pl-4')}>
      <p className="eyebrow mb-1.5">{t('chat.sources')}</p>
      <ol className="flex flex-col gap-1 text-[0.8125rem]">
        {urls.slice(0, 12).map((u, i) => (
          <li key={u} className="flex gap-1.5">
            <span className="ident text-muted-foreground">[{i + 1}]</span>
            <A href={u}>
              <span className="ident">{shortUrl(u)}</span>
            </A>
          </li>
        ))}
      </ol>
    </div>
  )
}

function AnswerView({ turn, variant }: { turn: Turn; variant: Variant }) {
  const { t, lang } = useI18n()
  const d = turn.done
  const verify = d ? { unverified: d.unverified ?? [], okTitle: t('chat.fact_ok'), badTitle: t('chat.fact_bad') } : null
  const sources = d?.sources ?? []
  return (
    <article aria-busy={turn.status === 'streaming'}>
      <p className="mb-2 flex flex-wrap items-center gap-x-2 text-[0.75rem] text-muted-foreground">
        {variant === 'panel' && <BotAvatar size="sm" />}
        <span className="font-semibold text-foreground">{t('chat.answer')}</span>
        {d && (
          <>
            <span aria-hidden>·</span>
            <span>{d.mode === 'llm' ? (d.model ?? '—') : t('chat.mode_templates')}</span>
            <span aria-hidden>·</span>
            <span>
              {(d.elapsed_ms / 1000).toFixed(1).replace('.', ',')} {lang === 'uz' ? 's' : 'с'}
            </span>
          </>
        )}
      </p>
      <div className={cn(variant === 'page' && sources.length > 0 && 'lg:grid lg:grid-cols-[minmax(0,1fr)_15rem] lg:gap-8')}>
        <div className="min-w-0">
          {/* ход работы — пока текста нет; когда ответ печатается, блок убирается сразу, а не в конце (без прыжка) */}
          {turn.status === 'streaming' && !turn.content && <WorkLog turn={turn} />}
          {/* при потоке текст растёт по мере печати; проверка фактов (verify) — после события done */}
          {turn.content && <Markdown text={lang === 'uz' ? normUz(turn.content) : turn.content} verify={verify} />}
          {turn.status === 'error' && (
            <p className="border-l-2 border-stamp pl-3 text-sm" role="alert">
              {t('chat.error')}: {turn.error === 'interrupted' ? t('chat.stopped') : turn.error}
            </p>
          )}
          {d && d.unverified?.length > 0 && (
            <div className="mt-4 border border-dashed border-stamp/60 px-3 py-2 text-sm" role="note">
              <p className="font-semibold text-stamp">⚠ {t('chat.unverified_title')}</p>
              <p className="text-muted-foreground">{t('chat.unverified_body')}</p>
              <p className="ident mt-1">{d.unverified.join(' · ')}</p>
            </div>
          )}
          {d && variant === 'panel' && sources.length > 0 && (
            <div className="mt-4">
              <Sources urls={sources} variant={variant} />
            </div>
          )}
          {d && turn.tools.length > 0 && (
            <details className="group mt-3 text-sm">
              <summary className="eyebrow flex cursor-pointer list-none items-center gap-1 hover:text-foreground">
                <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" aria-hidden />
                {t('chat.log')} · {turn.tools.length}
              </summary>
              <ol className="mt-2 flex flex-col gap-1.5 border-l border-rule pl-3">
                {turn.tools.map((c, i) => (
                  <li key={i}>
                    <span className="ident text-primary">{c.name}</span>
                    <span className="ident text-muted-foreground">({Object.values(c.input ?? {}).map(String).join(', ')})</span>
                    <span className="block text-muted-foreground">{c.summary}</span>
                  </li>
                ))}
              </ol>
            </details>
          )}
        </div>
        {d && variant === 'page' && sources.length > 0 && (
          <aside className="mt-4 lg:mt-0">
            <Sources urls={sources} variant={variant} />
          </aside>
        )}
      </div>
    </article>
  )
}

/** Значок ассистента — знак логотипа на белой плашке. */
export function BotAvatar({ size = 'md' }: { size?: 'sm' | 'md' }) {
  return (
    <span
      className={cn(
        'flex shrink-0 items-center justify-center rounded-xl border border-[#0a3fd0]/15 bg-white shadow-md shadow-blue-900/10',
        size === 'sm' ? 'size-7 rounded-lg' : 'size-9',
      )}
      aria-hidden
    >
      <LogoMark className={size === 'sm' ? 'size-5' : 'size-6'} />
    </span>
  )
}

export function Thread({ variant }: { variant: Variant }) {
  const { t } = useI18n()
  const { turns } = useChat()
  const bottom = useRef<HTMLDivElement>(null)
  // прокрутка за ответом: только если пользователь внизу; пока модель печатает — мгновенно и не чаще кадра,
  // иначе плавные прокрутки на каждый кусок текста перебивают друг друга и страница дёргается
  const stick = useRef(true)
  const frame = useRef(0)
  const count = useRef(turns.length)
  useEffect(() => {
    const el = bottom.current
    if (!el) return
    const box = el.closest<HTMLElement>('.overflow-y-auto')
    const target: HTMLElement | Window = box ?? window
    // сколько конца ответа не видно (с учётом отступа под поле ввода)
    const gap = () =>
      el.getBoundingClientRect().bottom +
      (parseFloat(getComputedStyle(el).scrollMarginBottom) || 0) -
      (box ? box.getBoundingClientRect().bottom : window.innerHeight)
    // отцепляется только действием пользователя (колесо, палец, клавиши) — не нашей же прокруткой
    const onUser = (e: Event) => {
      if (e instanceof WheelEvent && e.deltaY > 0) return
      if (e instanceof KeyboardEvent && !['ArrowUp', 'PageUp', 'Home'].includes(e.key)) return
      stick.current = false
    }
    // вернулся вниз сам — снова следуем за ответом
    const onScroll = () => {
      if (gap() < 40) stick.current = true
    }
    const opts = { passive: true }
    target.addEventListener('scroll', onScroll, opts)
    target.addEventListener('wheel', onUser, opts)
    target.addEventListener('touchmove', onUser, opts)
    window.addEventListener('keydown', onUser)
    return () => {
      target.removeEventListener('scroll', onScroll)
      target.removeEventListener('wheel', onUser)
      target.removeEventListener('touchmove', onUser)
      window.removeEventListener('keydown', onUser)
    }
  }, [])
  useEffect(() => {
    const added = turns.length !== count.current
    count.current = turns.length
    if (added) stick.current = true // новый вопрос — всегда к нему
    if (!stick.current) return
    cancelAnimationFrame(frame.current)
    frame.current = requestAnimationFrame(() =>
      bottom.current?.scrollIntoView({ block: 'end', behavior: added ? 'smooth' : 'auto' }),
    )
  }, [turns])
  useEffect(() => () => cancelAnimationFrame(frame.current), [])
  const pairs: [Turn, Turn | undefined][] = []
  for (let i = 0; i < turns.length; i++) if (turns[i].role === 'user') pairs.push([turns[i], turns[i + 1]?.role === 'assistant' ? turns[i + 1] : undefined])
  const page = variant === 'page'
  return (
    <div className="flex flex-col gap-6" aria-live="polite">
      {pairs.map(([q, a], i) => (
        <section key={i} className="flex flex-col gap-3">
          {/* вопрос — пузырь справа */}
          <div className="flex flex-col items-end gap-1">
            <p className="flex flex-wrap items-center justify-end gap-x-1.5 text-[0.75rem] text-muted-foreground">
              <span className="ident">№{String(i + 1).padStart(2, '0')}</span>
              <span aria-hidden>·</span>
              <span className="ident">{hhmm(q.startedAt)}</span>
              {q.ctx && (
                <span className="ml-1 rounded-full bg-accent px-2 py-0.5 text-accent-foreground">{ctxLabel(t, q.ctx)}</span>
              )}
            </p>
            <p
              className={cn(
                'max-w-[85%] rounded-2xl rounded-tr-md bg-gradient-to-br from-[#0a3fd0] to-[#1a8cff] px-4 py-2.5 leading-snug text-white shadow-md shadow-blue-500/20',
                page ? 'text-[1.0625rem]' : 'text-[0.9375rem]',
              )}
            >
              <span className="sr-only">{t('chat.you')}: </span>
              {q.content}
            </p>
          </div>
          {/* ответ — карточка с аватаром */}
          {a && (
            <div className="flex gap-2.5">
              {page && <BotAvatar />}
              <div className={cn('min-w-0 flex-1 rounded-2xl rounded-tl-md border bg-paper shadow-sm', page ? 'px-5 py-4' : 'px-4 py-3')}>
                <AnswerView turn={a} variant={variant} />
              </div>
            </div>
          )}
        </section>
      ))}
      {/* на странице снизу закреплено поле ввода: конец ответа должен оставаться над ним */}
      <div ref={bottom} className={cn(page && 'scroll-mb-48')} />
    </div>
  )
}

/* ------------------------------------------------------------------ подсказки */

const EXAMPLES: DictKey[] = ['chat.ex1', 'chat.ex2', 'chat.ex3', 'chat.ex4', 'chat.ex5', 'chat.ex6']
const SUG_ICONS: LucideIcon[] = [Sparkles, FileSearch, Building2, Network, BarChart3, HelpCircle]

export function Suggestions({ ctx, variant }: { ctx: ScreenCtx | null; variant: Variant }) {
  const { t } = useI18n()
  const { send } = useChat()
  const ov = useOverview()
  const top = ov.data?.top?.[0]
  const vars = {
    lot: top?.tender_id ?? 'SYN-000001',
    inn: top?.winner_id ?? top?.winner_stir ?? '—',
    cust: /«([^»]+)»/.exec(top?.customer_name ?? '')?.[1] ?? top?.customer_name ?? '—',
  }
  const items: { text: string; ctx: ScreenCtx | null }[] = ctx
    ? (ctx.kind === 'lot'
        ? (['chat.sug_lot1', 'chat.sug_lot2', 'chat.sug_lot3'] as DictKey[])
        : (['chat.sug_co1', 'chat.sug_co2'] as DictKey[])
      ).map((k) => ({ text: t(k, { id: ctx.id }), ctx }))
    : EXAMPLES.map((k) => ({ text: t(k, vars), ctx: null }))
  return (
    <ol className={cn('grid gap-2.5', variant === 'page' && 'sm:grid-cols-2 sm:gap-3')}>
      {items.map((it, i) => {
        const Icon = SUG_ICONS[i % SUG_ICONS.length]
        return (
          <li key={it.text}>
            <button
              type="button"
              onClick={() => send(it.text, it.ctx)}
              className="group flex h-full w-full items-start gap-3 rounded-xl border bg-paper p-3 text-left text-[0.9375rem] leading-snug shadow-xs transition hover:-translate-y-px hover:border-primary/40 hover:shadow-md"
            >
              <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground transition-colors group-hover:bg-gradient-to-br group-hover:from-[#0a3fd0] group-hover:to-[#14b8ff] group-hover:text-white">
                <Icon className="size-4" aria-hidden />
              </span>
              <span className="flex-1 pt-1">{it.text}</span>
              <ArrowRight className="mt-1.5 size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" aria-hidden />
            </button>
          </li>
        )
      })}
    </ol>
  )
}

/* ------------------------------------------------------------------ поле ввода */

export function Composer({ ctx, variant, autoFocus }: { ctx: ScreenCtx | null; variant: Variant; autoFocus?: boolean }) {
  const { t } = useI18n()
  const { busy, send, stop } = useChat()
  const [input, setInput] = useState('')
  const [ctxOff, setCtxOff] = useState<string | null>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const activeCtx = ctx && ctxOff !== `${ctx.kind}:${ctx.id}` ? ctx : null
  useEffect(() => {
    // на телефоне не открываем клавиатуру сами
    if (autoFocus && !window.matchMedia('(pointer: coarse)').matches) area.current?.focus()
  }, [autoFocus])

  const go = () => {
    if (!input.trim() || busy) return
    send(input, activeCtx)
    setInput('')
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    go()
  }
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      go()
    }
  }
  return (
    <form
      onSubmit={submit}
      className={cn(
        'rounded-2xl border bg-paper shadow-lg shadow-blue-950/5 transition focus-within:border-primary/50 focus-within:ring-3 focus-within:ring-primary/15',
        variant === 'panel' && 'mx-3 mb-2',
      )}
    >
      {activeCtx && (
        <div className="flex items-center gap-2 px-3 pt-2.5 text-[0.8125rem]">
          <span className="text-muted-foreground">{t('chat.ctx')}</span>
          <span className="ident rounded-full bg-accent px-2 py-0.5 text-accent-foreground">{ctxLabel(t, activeCtx)}</span>
          <button
            type="button"
            onClick={() => setCtxOff(`${activeCtx.kind}:${activeCtx.id}`)}
            className="ml-auto inline-flex size-6 items-center justify-center text-muted-foreground hover:text-foreground"
            aria-label={t('chat.ctx_clear')}
            title={t('chat.ctx_clear')}
          >
            <X className="size-3.5" />
          </button>
        </div>
      )}
      <label htmlFor={`chat-input-${variant}`} className="sr-only">
        {t('chat.placeholder')}
      </label>
      <textarea
        id={`chat-input-${variant}`}
        ref={area}
        rows={variant === 'page' ? 3 : 2}
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={onKey}
        placeholder={t('chat.placeholder')}
        className="block w-full resize-none bg-transparent px-4 pt-3 text-[0.9375rem] outline-none max-sm:h-[3.25rem] placeholder:text-muted-foreground/80"
        maxLength={4000}
      />
      <div className="flex items-center gap-2 px-3 pb-2">
        <span className="ident hidden text-[0.6875rem] text-muted-foreground sm:inline">{t('chat.enter_hint')}</span>
        {busy ? (
          <button
            type="button"
            onClick={stop}
            className="ml-auto inline-flex h-9 items-center gap-1.5 rounded-xl border border-input px-3 text-sm hover:bg-subtle"
          >
            <Square className="size-3.5 fill-current" aria-hidden />
            {t('chat.stop')}
          </button>
        ) : (
          <button
            type="submit"
            disabled={!input.trim()}
            className="ml-auto inline-flex h-9 items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#0a3fd0] to-[#1a8cff] px-3.5 text-sm font-medium text-white shadow-md shadow-blue-500/25 hover:brightness-110 disabled:opacity-40 disabled:shadow-none"
          >
            {t('chat.send')}
            <ArrowUp className="size-3.5" aria-hidden />
          </button>
        )}
      </div>
    </form>
  )
}
