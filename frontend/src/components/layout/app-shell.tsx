import { useEffect, useRef, useState, type RefObject } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { Menu, MessageSquareText, Search, X } from 'lucide-react'
import { USE_MOCKS } from '@/api/client'
import { useHealth } from '@/api/hooks'
import { ChatPanel } from '@/components/chat/chat-panel'
import { useChat } from '@/components/chat/chat-context'
import { ChatProvider } from '@/components/chat/chat-store'
import { fmtDateTime } from '@/lib/format'
import { LANGS, useI18n } from '@/i18n'
import { cn } from '@/lib/utils'
import { CommandPalette } from './command-palette'
import { LogoMark, LogoWord } from '@/components/brand/logo'
import { PAGES } from './pages'
import { Onboarding } from './onboarding'
import { ONBOARDED_KEY, OnboardingCtx } from './onboarding-context'

function Logo() {
  const { t } = useI18n()
  return (
    <Link to="/" className="flex min-w-0 items-center gap-3 px-2">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white shadow-lg shadow-black/30">
        <LogoMark className="size-7" />
      </span>
      <span className="flex min-w-0 flex-col leading-tight">
        <LogoWord tone="light" className="text-[1.2rem]" />
        <span className="truncate text-xs text-white/60">{t('app.org_short')}</span>
      </span>
    </Link>
  )
}

function LangSwitch() {
  const { t, lang, setLang } = useI18n()
  return (
    <div role="group" aria-label={t('lang.label')} className="flex h-9 gap-0.5 self-start rounded-xl border border-white/15 bg-white/5 p-0.5">
      {LANGS.map((l) => (
        <button
          key={l.code}
          type="button"
          lang={l.code === 'uz' ? 'uz-Latn' : 'ru'}
          onClick={() => setLang(l.code)}
          aria-pressed={lang === l.code}
          title={l.label}
          className={cn(
            'cursor-pointer rounded-[0.625rem] px-3 text-xs font-semibold tracking-wide transition-all duration-200 outline-none focus-visible:ring-2 focus-visible:ring-white/50',
            lang === l.code ? 'bg-gradient-to-r from-[#0a3fd0] to-[#1a8cff] text-white shadow-md shadow-blue-900/40' : 'text-white/60 hover:bg-white/10 hover:text-white',
          )}
        >
          {l.short}
        </button>
      ))}
    </div>
  )
}

function Kbd({ children }: { children: string }) {
  return <kbd className="ident rounded-md border border-current/25 px-1.5 text-[0.625rem] leading-5 opacity-70">{children}</kbd>
}

/** Тёмная боковая навигация: разделы по группам, внизу демо-пометка и язык. */
function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n()
  const health = useHealth()
  const synthetic = health.data?.source === 'synthetic' || health.data?.source === 'synth'
  const group = (g: 'analysis' | 'tools', title: string) => (
    <div className="mt-6 first:mt-0">
      <p className="px-3 pb-2 text-[0.6875rem] font-semibold tracking-[0.1em] text-white/45 uppercase">{title}</p>
      <ul className="flex flex-col gap-0.5">
        {PAGES.filter((p) => p.group === g).map((p) => (
          <li key={p.to}>
            <NavLink
              to={p.to}
              end={p.to === '/'}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(
                  'relative flex items-center gap-3 rounded-lg px-3 py-2 text-[0.9rem] transition-colors',
                  isActive
                    ? 'bg-white/10 font-semibold text-white before:absolute before:top-2 before:bottom-2 before:-left-3 before:w-[3px] before:rounded-r before:bg-[#38bdf8]'
                    : 'text-white/70 hover:bg-white/5 hover:text-white',
                )
              }
            >
              <p.icon className="size-[1.05rem] shrink-0" aria-hidden />
              {t(p.label)}
            </NavLink>
          </li>
        ))}
      </ul>
    </div>
  )
  return (
    <div className="flex h-full flex-col bg-gradient-to-b from-side to-side-2 px-3 py-4 text-white">
      <Logo />
      <nav aria-label={t('nav.label')} className="mt-8 flex-1 overflow-y-auto">
        {group('analysis', t('nav.group_analysis'))}
        {group('tools', t('nav.group_tools'))}
      </nav>
      <div className="flex flex-col gap-3 border-t border-white/10 px-2 pt-4">
        {(USE_MOCKS || synthetic) && (
          <p data-demo-banner className="text-xs leading-snug text-white/60">
            {USE_MOCKS ? t('banner.mocks') : t('banner.synthetic')}
          </p>
        )}
        <LangSwitch />
      </div>
    </div>
  )
}

function Footer() {
  const { t } = useI18n()
  const health = useHealth()
  return (
    <footer className="no-print mt-12">
      <div className="mx-auto flex max-w-[1320px] flex-col gap-1 px-4 py-5 text-[0.8125rem] text-muted-foreground md:flex-row md:justify-between md:px-8">
        <p>{t('footer.about')}</p>
        <p className="num text-xs">
          {health.data?.generated_at
            ? t('footer.updated', { date: fmtDateTime(health.data.generated_at, t) })
            : health.isError
              ? t('state.offline_title')
              : ''}
          {' · '}
          <a href="/api/docs" className="underline">
            {t('footer.api')}
          </a>
        </p>
      </div>
    </footer>
  )
}

/**
 * Подписи столбцов для ячеек таблиц (data-label): на узком экране строки .data-table показываются
 * карточками «подпись — значение» (index.css). Следит за изменениями страницы, поэтому работает для всех таблиц.
 */
function useTableLabels(root: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = root.current
    if (!el) return
    const label = () => {
      el.querySelectorAll<HTMLTableElement>('table.data-table').forEach((table) => {
        const heads = [...table.querySelectorAll(':scope > thead > tr > th')].map((th) => (th.textContent ?? '').replace(/[▲▼↕]/g, '').trim())
        table.querySelectorAll(':scope > tbody > tr').forEach((tr) => {
          ;[...tr.children].forEach((td, i) => {
            const v = i === 0 && heads[0] !== '#' ? '' : (heads[i] ?? '')
            if (td.getAttribute('data-label') !== v) td.setAttribute('data-label', v)
          })
        })
      })
    }
    label()
    const mo = new MutationObserver(label)
    mo.observe(el, { childList: true, subtree: true })
    return () => mo.disconnect()
  }, [root])
}

function Shell() {
  const { t } = useI18n()
  const chat = useChat()
  const [menu, setMenu] = useState(false)
  const [palette, setPalette] = useState(false)
  const [onboarding, setOnboarding] = useState(() => {
    try {
      return localStorage.getItem(ONBOARDED_KEY) !== '1'
    } catch {
      return false
    }
  })
  const { pathname } = useLocation()
  const [prevPath, setPrevPath] = useState(pathname)
  if (prevPath !== pathname) {
    setPrevPath(pathname)
    setMenu(false)
  }
  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [pathname])

  // выезжающее меню закрывается по Escape
  useEffect(() => {
    if (!menu) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMenu(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [menu])

  // Ctrl+K — палитра команд, Ctrl+J — чат сбоку
  const { setOpen } = chat
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return
      const k = e.key.toLowerCase()
      if (k === 'k' || k === 'л') {
        e.preventDefault()
        setPalette((v) => !v)
      } else if (k === 'j' || k === 'о') {
        e.preventDefault()
        setOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setOpen])

  // чат закрепляется справа только на широком экране (≥1280), иначе панель поверх страницы
  const docked = chat.open && pathname !== '/chat'
  const mainRef = useRef<HTMLElement>(null)
  useTableLabels(mainRef)

  return (
    <OnboardingCtx.Provider value={() => setOnboarding(true)}>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground"
      >
        {t('nav.skip')}
      </a>
      {/* боковая навигация: на широком экране закреплена, на узком — выезжает */}
      <aside data-shell className="no-print fixed inset-y-0 left-0 z-30 hidden w-60 lg:block">
        <Sidebar />
      </aside>
      {menu && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label={t('nav.label')}>
          <button type="button" className="absolute inset-0 bg-black/50" aria-label={t('chat.close_panel')} onClick={() => setMenu(false)} />
          <div className="absolute inset-y-0 left-0 w-72 animate-in slide-in-from-left-4 duration-200">
            <Sidebar onNavigate={() => setMenu(false)} />
          </div>
        </div>
      )}

      <div className={cn('flex min-h-svh flex-col transition-[padding] duration-200 lg:pl-60', docked && 'xl:pr-[26rem] 2xl:pr-[28rem]')}>
        <header data-shell className="no-print sticky top-0 z-20 border-b bg-background/80 backdrop-blur">
          <div className="mx-auto flex max-w-[1320px] items-center gap-2 px-4 py-3 md:px-8">
            <button
              type="button"
              className="inline-flex size-9 items-center justify-center rounded-lg border border-input bg-paper lg:hidden"
              aria-label={t('nav.menu')}
              aria-expanded={menu}
              onClick={() => setMenu((m) => !m)}
            >
              {menu ? <X className="size-4" /> : <Menu className="size-4" />}
            </button>
            <p className="hidden truncate text-sm text-muted-foreground md:block">{t('banner.disclaimer')}</p>
            <div className="ml-auto flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPalette(true)}
                className="flex h-9 items-center gap-2 rounded-lg border border-input bg-paper px-3 text-left text-sm text-muted-foreground shadow-sm hover:border-primary/40 sm:w-64"
                aria-label={t('cmd.open')}
              >
                <Search className="size-4" aria-hidden />
                <span className="hidden flex-1 truncate sm:inline">{t('cmd.trigger')}</span>
                <span className="hidden sm:inline">
                  <Kbd>Ctrl K</Kbd>
                </span>
              </button>
              <button
                type="button"
                onClick={() => chat.setOpen((v) => !v)}
                aria-pressed={chat.open}
                className={cn(
                  'inline-flex h-9 items-center gap-2 rounded-lg px-3 text-sm font-medium shadow-sm',
                  chat.open
                    ? 'border border-primary/40 bg-accent text-accent-foreground'
                    : 'bg-gradient-to-r from-[#0a3fd0] to-[#1a8cff] text-white hover:brightness-110',
                )}
                title={`${t('chat.open_panel')} (Ctrl+J)`}
              >
                <MessageSquareText className="size-4" aria-hidden />
                <span className="hidden sm:inline">{t('chat.ask')}</span>
                {chat.busy && <span className="size-1.5 animate-pulse rounded-full bg-current" aria-hidden />}
              </button>
            </div>
          </div>
        </header>
        <main ref={mainRef} id="main" tabIndex={-1} className="@container min-w-0 flex-1 outline-none">
          <Outlet />
        </main>
        <Footer />
      </div>
      <ChatPanel />
      <CommandPalette open={palette} onOpenChange={setPalette} />
      <Onboarding open={onboarding} onOpenChange={setOnboarding} />
    </OnboardingCtx.Provider>
  )
}

export function AppShell() {
  return (
    <ChatProvider>
      <Shell />
    </ChatProvider>
  )
}
