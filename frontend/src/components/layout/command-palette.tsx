/**
 * Палитра команд (Ctrl+K): номер лота → карточка, ИНН → фирма, любой текст → поиск в очереди или вопрос чату,
 * плюс переход по разделам. Одна строка вместо поиска в шапке.
 */
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Command } from 'cmdk'
import { ArrowRight, Building2, FileText, MessageSquareText, Search } from 'lucide-react'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { useChat, useScreenCtx } from '@/components/chat/chat-context'
import { useI18n } from '@/i18n'
import { PAGES } from './pages'

/** «519», «syn 519», «SYN-000519» → SYN-000519; «MC-293439» как есть. */
function lotId(q: string): string | null {
  const m = /^(syn|mc)?[\s-]*(\d{1,6})$/i.exec(q.trim())
  if (!m) return null
  const prefix = (m[1] ?? 'SYN').toUpperCase()
  return prefix === 'SYN' ? `SYN-${m[2].padStart(6, '0')}` : `MC-${m[2]}`
}

const itemCls =
  'flex cursor-pointer items-center gap-3 px-3 py-2 text-[0.9375rem] data-[selected=true]:bg-mark/50 [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-muted-foreground'
const groupCls =
  '[&_[cmdk-group-heading]]:font-mono [&_[cmdk-group-heading]]:text-[0.6875rem] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-[0.09em] [&_[cmdk-group-heading]]:text-muted-foreground [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:pb-1'

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const { t } = useI18n()
  const navigate = useNavigate()
  const { ask } = useChat()
  const screen = useScreenCtx()
  const [q, setQ] = useState('')
  const v = q.trim()
  const lot = lotId(v)
  const inn = /^\d{9}$/.test(v) ? v : null
  const pages = PAGES.filter((p) => !v || t(p.label).toLowerCase().includes(v.toLowerCase()))

  const run = (f: () => void) => {
    f()
    setQ('')
    onOpenChange(false)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="top-[18%] translate-y-0 gap-0 overflow-hidden rounded-[3px] border-foreground/20 bg-paper p-0 sm:max-w-xl" showCloseButton={false}>
        <DialogTitle className="sr-only">{t('cmd.open')}</DialogTitle>
        <DialogDescription className="sr-only">{t('cmd.placeholder')}</DialogDescription>
        <Command shouldFilter={false} loop className="flex flex-col">
          <div className="flex items-center gap-2 border-b px-3">
            <Search className="size-4 text-muted-foreground" aria-hidden />
            <Command.Input
              value={q}
              onValueChange={setQ}
              placeholder={t('cmd.placeholder')}
              className="h-12 flex-1 bg-transparent text-base outline-none placeholder:text-muted-foreground"
            />
            <kbd className="ident rounded-[2px] border px-1.5 text-[0.6875rem] text-muted-foreground">Esc</kbd>
          </div>
          <Command.List className="max-h-[min(60vh,26rem)] overflow-y-auto pb-2">
            <Command.Empty className="px-3 py-6 text-sm text-muted-foreground">{t('cmd.empty')}</Command.Empty>
            {v && (
              <Command.Group heading={t('cmd.actions')} className={groupCls}>
                {lot && (
                  <Command.Item value={`lot-${lot}`} className={itemCls} onSelect={() => run(() => navigate(`/tenders/${lot}`))}>
                    <FileText aria-hidden />
                    <span className="flex-1">{t('cmd.go_lot', { id: lot })}</span>
                    <ArrowRight aria-hidden />
                  </Command.Item>
                )}
                {inn && (
                  <Command.Item value={`inn-${inn}`} className={itemCls} onSelect={() => run(() => navigate(`/companies/${inn}`))}>
                    <Building2 aria-hidden />
                    <span className="flex-1">{t('cmd.go_company', { id: inn })}</span>
                    <ArrowRight aria-hidden />
                  </Command.Item>
                )}
                <Command.Item value="ask" className={itemCls} onSelect={() => run(() => ask(v, screen))}>
                  <MessageSquareText aria-hidden />
                  <span className="flex-1 truncate">{t('cmd.ask', { q: v })}</span>
                  <kbd className="ident text-[0.6875rem] text-muted-foreground">Ctrl+J</kbd>
                </Command.Item>
                <Command.Item
                  value="search"
                  className={itemCls}
                  onSelect={() => run(() => navigate(`/tenders?q=${encodeURIComponent(v)}`))}
                >
                  <Search aria-hidden />
                  <span className="flex-1 truncate">{t('cmd.search', { q: v })}</span>
                </Command.Item>
              </Command.Group>
            )}
            {pages.length > 0 && (
              <Command.Group heading={t('cmd.pages')} className={groupCls}>
                {pages.map((p) => (
                  <Command.Item key={p.to} value={`page-${p.to}`} className={itemCls} onSelect={() => run(() => navigate(p.to))}>
                    <span className="ident w-4 text-xs text-muted-foreground">§</span>
                    <span className="flex-1">{t(p.label)}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}
          </Command.List>
        </Command>
      </DialogContent>
    </Dialog>
  )
}
