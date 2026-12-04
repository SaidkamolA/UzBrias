import { useEffect } from 'react'
import { useSearchParams } from 'react-router'
import { MessageSquareText, RotateCcw } from 'lucide-react'
import { Page, PageHeader } from '@/components/app/kit'
import { useChat } from '@/components/chat/chat-context'
import { BotAvatar, Composer, ModeBadge, Suggestions, Thread } from '@/components/chat/chat-thread'
import { useI18n } from '@/i18n'
import { btnSecondary } from '@/lib/ui'

/** Чат на всю страницу: тот же разговор, что в боковой панели (Ctrl+J). */
export default function ChatPage() {
  const { t } = useI18n()
  const { turns, send, reset } = useChat()
  const [params, setParams] = useSearchParams()

  // /chat?q=… — готовый вопрос (ссылки извне, скриншоты)
  const preset = params.get('q')
  useEffect(() => {
    if (!preset) return
    setParams({}, { replace: true })
    send(preset)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preset])

  return (
    <Page className="max-w-[1080px]">
      <PageHeader
        icon={MessageSquareText}
        eyebrow={t('chat.eyebrow')}
        title={t('chat.title')}
        lead={t('chat.lead')}
        actions={
          <>
            <span className="inline-flex h-9 items-center rounded-lg border border-white/20 bg-white/10 px-3 [&_[role=status]]:text-white/85 [&_button]:text-white/70">
              <ModeBadge />
            </span>
            {turns.length > 0 && (
              <button type="button" className={btnSecondary} onClick={reset}>
                <RotateCcw className="size-4" aria-hidden />
                {t('chat.new')}
              </button>
            )}
          </>
        }
      />

      {turns.length === 0 ? (
        <section aria-labelledby="ex-h">
          <div className="mb-4 flex items-center gap-3">
            <BotAvatar />
            <h2 id="ex-h" className="text-[1.0625rem] font-semibold">
              {t('chat.examples')}
            </h2>
          </div>
          <Suggestions ctx={null} variant="page" />
          <p className="mt-6 max-w-3xl text-sm text-muted-foreground">{t('chat.can')}</p>
        </section>
      ) : (
        <Thread variant="page" />
      )}

      <div className="sticky bottom-0 mt-8 bg-gradient-to-t from-background from-70% to-transparent pt-6 pb-4 max-sm:pt-3 max-sm:pb-[max(0.5rem,env(safe-area-inset-bottom))]">
        <Composer ctx={null} variant="page" autoFocus />
        <p className="mt-2 text-center text-xs text-muted-foreground max-sm:hidden">{t('chat.footer')}</p>
      </div>
    </Page>
  )
}
