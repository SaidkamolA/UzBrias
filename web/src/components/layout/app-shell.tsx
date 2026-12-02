import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import {
  Building2,
  FileText,
  Gauge,
  LayoutGrid,
  Menu,
  MessagesSquare,
  Moon,
  Network,
  Sun,
  Upload,
  X,
} from 'lucide-react'
import { useHealth } from '@/api/hooks'
import { USE_MOCKS } from '@/api/client'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { LANGS, useI18n, type DictKey } from '@/i18n'
import { useTheme } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { GlobalSearch } from './search'

const NAV: { to: string; label: DictKey; icon: typeof Gauge; end?: boolean }[] = [
  { to: '/', label: 'nav.overview', icon: LayoutGrid, end: true },
  { to: '/tenders', label: 'nav.tenders', icon: FileText },
  { to: '/groups', label: 'nav.groups', icon: Network },
  { to: '/companies', label: 'nav.companies', icon: Building2 },
  { to: '/agent', label: 'nav.agent', icon: MessagesSquare },
  { to: '/model', label: 'nav.model', icon: Gauge },
  { to: '/score', label: 'nav.score', icon: Upload },
]

function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="10" className="fill-primary" />
      {/* три заявки: две на одном уровне, одна — ниже: «ставка на старте» и победитель */}
      <rect x="8" y="9" width="4" height="14" rx="2" fill="#fff" />
      <rect x="14" y="9" width="4" height="14" rx="2" fill="#fff" fillOpacity="0.55" />
      <rect x="20" y="13" width="4" height="10" rx="2" fill="#fff" />
    </svg>
  )
}

function Brand() {
  const { t } = useI18n()
  return (
    <Link
      to="/"
      className="flex shrink-0 items-center gap-2.5 rounded-full pr-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/40"
    >
      <BrandMark className="size-9" />
      <span className="flex flex-col leading-none">
        <span className="text-[1.0625rem] font-semibold tracking-[-0.02em]">{t('app.name')}</span>
        <span className="mt-0.5 hidden text-[0.6875rem] text-muted-foreground sm:block">{t('app.org')}</span>
      </span>
    </Link>
  )
}

function isActive(pathname: string, to: string, end?: boolean) {
  return end ? pathname === to : pathname === to || pathname.startsWith(`${to}/`)
}

function NavPills() {
  const { t } = useI18n()
  const { pathname } = useLocation()
  return (
    <nav aria-label={t('nav.label')} className="hidden items-center gap-0.5 rounded-full bg-tile p-1 xl:flex">
      {NAV.map((n) => {
        const active = isActive(pathname, n.to, n.end)
        return (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            className={cn(
              'flex h-9 items-center rounded-full px-4 text-[0.875rem] font-medium whitespace-nowrap transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
              active ? 'bg-foreground text-background' : 'text-muted-foreground hover:bg-card hover:text-foreground',
            )}
          >
            {t(n.label)}
          </NavLink>
        )
      })}
    </nav>
  )
}

/** Мобильное меню: выпадающая панель под шапкой со всеми разделами. */
function MobileNav({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n()
  const { pathname } = useLocation()
  if (!open) return null
  return (
    <div className="mx-auto mt-2 max-w-[1440px] rounded-2xl bg-card p-2 shadow-[0_12px_32px_-12px_rgb(15_20_30/0.18)] xl:hidden">
      <nav aria-label={t('nav.label')} className="grid grid-cols-1 gap-0.5 sm:grid-cols-2">
        {NAV.map((n) => {
          const active = isActive(pathname, n.to, n.end)
          return (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              onClick={onClose}
              className={cn(
                'flex h-11 items-center gap-3 rounded-xl px-3 text-[0.9375rem] font-medium',
                active ? 'bg-foreground text-background' : 'text-foreground hover:bg-tile',
              )}
            >
              <n.icon className="size-4.5 opacity-80" />
              {t(n.label)}
            </NavLink>
          )
        })}
      </nav>
    </div>
  )
}

function ApiStatus() {
  const { t } = useI18n()
  const health = useHealth()
  let tone = 'bg-faint'
  let label = t('status.checking')
  if (USE_MOCKS) {
    tone = 'bg-risk-medium'
    label = t('status.mocks')
  } else if (health.isError) {
    tone = 'bg-risk-high'
    label = t('status.offline')
  } else if (health.data?.status === 'ok') {
    tone = 'bg-risk-low'
    label = health.data.source === 'synth' ? t('status.ok_synth') : t('status.ok')
  } else if (health.data) {
    tone = 'bg-risk-medium'
    label = t('status.no_artifacts')
  }
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          role="status"
          aria-label={label}
          tabIndex={0}
          className="hidden h-9 items-center gap-2 rounded-full bg-tile px-3 text-xs font-medium text-muted-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/40 sm:flex"
        >
          <span className={cn('relative size-2 rounded-full', tone)}>
            {tone === 'bg-risk-low' && <span className="absolute inset-0 animate-ping rounded-full bg-risk-low opacity-40" />}
          </span>
          <span className="hidden 2xl:inline">API</span>
        </span>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

function LangSwitch() {
  const { t, lang, setLang } = useI18n()
  return (
    <div role="group" aria-label={t('lang.label')} className="flex h-9 items-center rounded-full bg-tile p-1">
      {LANGS.map((l) => (
        <button
          key={l.code}
          type="button"
          onClick={() => setLang(l.code)}
          aria-pressed={lang === l.code}
          title={l.label}
          className={cn(
            'h-7 rounded-full px-2.5 text-xs font-semibold tracking-wide transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
            lang === l.code ? 'bg-card text-foreground shadow-[0_1px_2px_rgb(0_0_0/0.08)]' : 'text-muted-foreground hover:text-foreground',
          )}
        >
          {l.code.toUpperCase()}
        </button>
      ))}
    </div>
  )
}

function ThemeToggle() {
  const { t } = useI18n()
  const { resolved, setTheme } = useTheme()
  return (
    <Button
      variant="ghost"
      size="icon"
      className="bg-tile hover:bg-bar"
      aria-label={t('theme.toggle')}
      title={resolved === 'dark' ? t('theme.light') : t('theme.dark')}
      onClick={() => setTheme(resolved === 'dark' ? 'light' : 'dark')}
    >
      {resolved === 'dark' ? <Sun /> : <Moon />}
    </Button>
  )
}

export function AppShell() {
  const { t } = useI18n()
  const [menu, setMenu] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => {
    setMenu(false)
    window.scrollTo({ top: 0 })
  }, [pathname])

  return (
    <div className="min-h-svh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground"
      >
        {t('nav.skip')}
      </a>
      <header className="sticky top-0 z-30 bg-header px-3 pt-3 pb-2 backdrop-blur-md md:px-6">
        <div className="mx-auto flex h-16 max-w-[1440px] items-center gap-3 rounded-2xl bg-card pr-3 pl-3.5 md:pr-3.5">
          <Brand />
          <div className="flex flex-1 justify-center">
            <NavPills />
          </div>
          <div className="flex items-center gap-1.5">
            <GlobalSearch />
            <LangSwitch />
            <ThemeToggle />
            <ApiStatus />
            <Button
              variant="ghost"
              size="icon"
              className="bg-tile hover:bg-bar xl:hidden"
              aria-label={t('nav.menu')}
              aria-expanded={menu}
              onClick={() => setMenu((m) => !m)}
            >
              {menu ? <X /> : <Menu />}
            </Button>
          </div>
        </div>
        <MobileNav open={menu} onClose={() => setMenu(false)} />
      </header>
      <main id="main">
        <Outlet />
      </main>
    </div>
  )
}
