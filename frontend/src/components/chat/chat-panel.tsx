/**
 * Чат инспектора сбоку на любой странице (Ctrl+J). Знает, что открыто на экране: в карточке лота или фирмы
 * подсказки и вопросы привязаны к ней. Разговор общий со страницей /chat.
 */
import { useEffect } from 'react'
import { Link, useLocation } from 'react-router'
import { Maximize2, RotateCcw, X } from 'lucide-react'
import { useI18n } from '@/i18n'
import { useChat, useScreenCtx } from './chat-context'
import { BotAvatar, Composer, ModeBadge, Suggestions, Thread } from './chat-thread'

export const PANEL_W = 'md:w-[26rem] 2xl:w-[28rem]'

export function ChatPanel() {
  const { t } = useI18n()
  const { open, setOpen, turns, reset } = useChat()
  const ctx = useScreenCtx()
  const { pathname } = useLocation()
  const onChatPage = pathname === '/chat'

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && window.matchMedia('(max-width: 1279px)').matches) setOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, setOpen])

  if (!open || onChatPage) return null
  return (
    <aside
      aria-label={t('chat.title')}
      data-shell
      className={`no-print fixed inset-0 z-40 flex flex-col border-l bg-background md:inset-y-0 md:right-0 md:left-auto md:shadow-2xl xl:shadow-none ${PANEL_W} animate-in slide-in-from-right-4 duration-200`}
    >
      <header className="relative flex items-center gap-3 overflow-hidden bg-gradient-to-br from-side to-side-2 px-4 py-3.5 text-white">
        <span className="pointer-events-none absolute -top-10 -right-6 size-32 rounded-full bg-[#1a8cff]/40 blur-2xl" aria-hidden />
        <BotAvatar />
        <div className="relative min-w-0 flex-1">
          <p className="truncate text-[0.9375rem] font-semibold">{t('chat.eyebrow')}</p>
          <span className="[&_[role=status]]:text-white/70">
            <ModeBadge compact />
          </span>
        </div>
        {turns.length > 0 && (
          <button
            type="button"
            onClick={reset}
            className="relative inline-flex size-8 items-center justify-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white"
            aria-label={t('chat.new')}
            title={t('chat.new')}
          >
            <RotateCcw className="size-4" />
          </button>
        )}
        <Link
          to="/chat"
          className="relative inline-flex size-8 items-center justify-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white"
          aria-label={t('chat.expand')}
          title={t('chat.expand')}
        >
          <Maximize2 className="size-4" />
        </Link>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="relative inline-flex size-8 items-center justify-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white"
          aria-label={t('chat.close_panel')}
          title={`${t('chat.close_panel')} (Ctrl+J)`}
        >
          <X className="size-4" />
        </button>
      </header>
      <div className="flex-1 overflow-y-auto px-4 py-4">
        {turns.length === 0 ? (
          <>
            <div className="mb-4 rounded-2xl rounded-tl-md border bg-paper px-4 py-3 text-[0.9375rem] leading-snug shadow-sm">{t('chat.empty_panel')}</div>
            <div>
              <Suggestions ctx={ctx} variant="panel" />
            </div>
          </>
        ) : (
          <Thread variant="panel" />
        )}
      </div>
      <Composer ctx={ctx} variant="panel" autoFocus />
      <p className="px-4 pb-2 text-center text-[0.6875rem] leading-snug text-muted-foreground">{t('chat.footer')}</p>
    </aside>
  )
}
