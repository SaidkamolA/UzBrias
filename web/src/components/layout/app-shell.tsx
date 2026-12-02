import { useEffect, useId, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import {
  Building2,
  FileText,
  Gauge,
  LayoutGrid,
  ListChecks,
  Menu,
  MessagesSquare,
  Moon,
  Network,
  Sun,
  Upload,
  X,
} from 'lucide-react'
import { useHealth } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { LANGS, useI18n, type DictKey } from '@/i18n'
import { useTheme } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { GlobalSearch } from './search'

type NavItem = { to: string; label: DictKey; icon: typeof Gauge; end?: boolean }

const NAV: { section: DictKey; items: NavItem[] }[] = [
  {
    section: 'nav.section_analysis',
    items: [
      { to: '/', label: 'nav.overview', icon: LayoutGrid, end: true },
      { to: '/tenders', label: 'nav.tenders', icon: FileText },
      { to: '/groups', label: 'nav.groups', icon: Network },
      { to: '/companies', label: 'nav.companies', icon: Building2 },
      { to: '/methodology', label: 'nav.methodology', icon: ListChecks },
    ],
  },
  {
    section: 'nav.section_tools',
    items: [
      { to: '/agent', label: 'nav.agent', icon: MessagesSquare },
      { to: '/score', label: 'nav.score', icon: Upload },
    ],
  },
]

function BrandMark({ className }: { className?: string }) {
  // знак: буква B, обе половины одинаковые — «разные» фирмы с одной заявкой; жёлтая точка — найденный сигнал
  const id = useId().replace(/:/g, '')
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <defs>
        <linearGradient id={`${id}b`} x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#0f1d4a" />
          <stop offset="1" stopColor="#2a2f8f" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill={`url(#${id}b)`} />
      <path d="M9 7h7.2a4.5 4.5 0 0 1 0 9H9Z" fill="#3a7bff" />
      <path d="M9 16h7.2a4.5 4.5 0 0 1 0 9H9Z" fill="#5ee0c8" />
      <rect x="9" y="7" width="3.4" height="18" rx="1" fill="#fff" />
      <circle cx="23.6" cy="16" r="1.7" fill="#ffc94d" />
    </svg>
  )
}

function Brand() {
  const { t } = useI18n()
  return (
    <Link to="/" className="group flex shrink-0 items-center gap-2.5 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/40">
      <BrandMark className="size-9 ring-1 ring-white/15 rounded-[9px] drop-shadow-[0_4px_10px_rgb(58_123_255/0.4)] transition-transform duration-300 group-hover:-rotate-6 group-hover:scale-105" />
      <span className="flex min-w-0 flex-col leading-none">
        <span className="flex items-baseline tracking-[-0.02em]" aria-label={t('app.name')}>
          <span className="text-[0.8125rem] font-medium opacity-60">Uz</span>
          <span className="bg-[linear-gradient(90deg,#5ee0c8,#3a7bff_60%,#8a6bff)] bg-clip-text text-[1.125rem] font-extrabold text-transparent">Brias</span>
        </span>
        <span className="mt-1 truncate text-[0.6875rem] text-muted-foreground">{t('app.org')}</span>
      </span>
    </Link>
  )
}

function isActive(pathname: string, to: string, end?: boolean) {
  return end ? pathname === to : pathname === to || pathname.startsWith(`${to}/`)
}

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n()
  const { pathname } = useLocation()
  return (
    <nav aria-label={t('nav.label')} className="flex flex-col gap-5">
      {NAV.map((g) => (
        <div key={g.section} className="flex flex-col gap-0.5">
          <span className="px-2.5 pb-1 text-[0.6875rem] font-medium tracking-wide text-faint uppercase">{t(g.section)}</span>
          {g.items.map((n) => {
            const active = isActive(pathname, n.to, n.end)
            return (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                onClick={onNavigate}
                className={cn(
                  'relative flex h-9 items-center gap-2.5 rounded-md px-2.5 text-sm font-medium transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
                  active
                    ? 'bg-accent text-accent-foreground before:absolute before:inset-y-2 before:-left-2.5 before:w-[3px] before:rounded-r-full before:bg-primary'
                    : 'text-muted-foreground hover:bg-muted hover:text-foreground [&:hover>svg]:translate-x-0.5',
                )}
              >
                <n.icon className={cn('size-4 shrink-0 transition-transform', active ? 'text-primary opacity-100' : 'opacity-70')} strokeWidth={active ? 2 : 1.75} />
                {t(n.label)}
              </NavLink>
            )
          })}
        </div>
      ))}
    </nav>
  )
}

function SyntheticBanner() {
  const { t } = useI18n()
  const health = useHealth()
  if (health.data?.source !== 'synthetic') return null
  return (
    <div role="note" className="border-b border-risk-medium/40 bg-risk-medium/10 px-4 py-2 text-center text-sm font-medium">
      {t('status.synthetic_banner')}
    </div>
  )
}

function ApiStatus({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  const health = useHealth()
  let tone = 'bg-faint'
  let label = t('status.checking')
  if (health.isError) {
    tone = 'bg-risk-high'
    label = t('status.offline')
  } else if (health.data?.status === 'ok') {
    tone = 'bg-risk-low'
    label = health.data.source === 'synth' || health.data.source === 'synthetic' ? t('status.ok_synth') : t('status.ok')
  } else if (health.data) {
    tone = 'bg-risk-medium'
    label = t('status.no_artifacts')
  }
  const dot = <span className={cn('size-2 shrink-0 rounded-full', tone)} />
  if (compact)
    return (
      <Tooltip>
        <TooltipTrigger asChild>
          <span role="status" aria-label={label} tabIndex={0} className="flex size-9 items-center justify-center rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/40">
            {dot}
          </span>
        </TooltipTrigger>
        <TooltipContent>{label}</TooltipContent>
      </Tooltip>
    )
  return (
    <div role="status" className="flex items-start gap-2 px-2.5 text-xs leading-snug text-muted-foreground">
      <span className="mt-1">{dot}</span>
      <span>{label}</span>
    </div>
  )
}

function LangSwitch() {
  const { t, lang, setLang } = useI18n()
  return (
    <div role="group" aria-label={t('lang.label')} className="flex h-8 items-center rounded-md border bg-muted p-0.5">
      {LANGS.map((l) => (
        <button
          key={l.code}
          type="button"
          onClick={() => setLang(l.code)}
          aria-pressed={lang === l.code}
          title={l.label}
          className={cn(
            'h-full rounded-[5px] px-2.5 text-xs font-semibold transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
            lang === l.code ? 'bg-card text-foreground shadow-[0_0_0_1px_var(--border)]' : 'text-muted-foreground hover:text-foreground',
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
      variant="outline"
      size="icon-sm"
      aria-label={t('theme.toggle')}
      title={resolved === 'dark' ? t('theme.light') : t('theme.dark')}
      onClick={() => setTheme(resolved === 'dark' ? 'light' : 'dark')}
    >
      {resolved === 'dark' ? <Sun /> : <Moon />}
    </Button>
  )
}

function Sidebar() {
  return (
    <aside className="side-dark sticky top-0 hidden h-svh w-60 shrink-0 flex-col border-r lg:flex">
      <div className="flex h-15 items-center border-b px-4">
        <Brand />
      </div>
      <div className="flex-1 overflow-y-auto px-2.5 py-4">
        <NavList />
      </div>
      <div className="flex flex-col gap-3 border-t px-2.5 py-3">
        <ApiStatus />
        <div className="flex items-center justify-between gap-2 px-1">
          <LangSwitch />
          <ThemeToggle />
        </div>
      </div>
    </aside>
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
    <div className="flex min-h-svh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground"
      >
        {t('nav.skip')}
      </a>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b bg-header backdrop-blur-md">
          <div className="flex h-15 items-center gap-2 px-4 md:px-8">
            <Button
              variant="outline"
              size="icon-sm"
              className="lg:hidden"
              aria-label={t('nav.menu')}
              aria-expanded={menu}
              onClick={() => setMenu((m) => !m)}
            >
              {menu ? <X /> : <Menu />}
            </Button>
            <div className="lg:hidden">
              <Brand />
            </div>
            <div className="ml-auto flex items-center gap-2">
              <GlobalSearch />
              <div className="flex items-center gap-2 lg:hidden">
                <ApiStatus compact />
                <ThemeToggle />
              </div>
            </div>
          </div>
          {menu && (
            <div className="border-t bg-card px-4 py-4 lg:hidden">
              <NavList onNavigate={() => setMenu(false)} />
              <div className="mt-4 flex items-center gap-3 border-t pt-4">
                <LangSwitch />
              </div>
            </div>
          )}
        </header>
        <main id="main" className="min-w-0 flex-1">
          <SyntheticBanner />
          <Outlet />
        </main>
      </div>
    </div>
  )
}
