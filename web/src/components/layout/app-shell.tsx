import { Fragment } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import {
  Building2,
  Check,
  FileSearch,
  FileUp,
  Gauge,
  LayoutDashboard,
  Monitor,
  Moon,
  Network,
  Sun,
} from 'lucide-react'
import { useHealth } from '@/api/hooks'
import { USE_MOCKS } from '@/api/client'
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '@/components/ui/breadcrumb'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Separator } from '@/components/ui/separator'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from '@/components/ui/sidebar'
import { LANGS, useI18n, type DictKey } from '@/i18n'
import { useTheme, type Theme } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { GlobalSearch } from './search'

const NAV: { group: DictKey; items: { to: string; label: DictKey; icon: typeof Gauge; end?: boolean }[] }[] = [
  {
    group: 'nav.analytics',
    items: [
      { to: '/', label: 'nav.overview', icon: LayoutDashboard, end: true },
      { to: '/tenders', label: 'nav.tenders', icon: FileSearch },
      { to: '/groups', label: 'nav.groups', icon: Network },
      { to: '/companies', label: 'nav.companies', icon: Building2 },
    ],
  },
  {
    group: 'nav.tools',
    items: [
      { to: '/score', label: 'nav.score', icon: FileUp },
      { to: '/model', label: 'nav.model', icon: Gauge },
    ],
  },
]

function Brand() {
  const { t } = useI18n()
  return (
    <Link to="/" className="flex items-center gap-2.5 rounded-md px-1.5 py-1 outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring">
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="6" className="fill-sidebar-primary" />
        <rect x="7" y="17" width="4" height="8" rx="1" className="fill-sidebar-primary-foreground" />
        <rect x="14" y="12" width="4" height="13" rx="1" className="fill-sidebar-primary-foreground" />
        <rect x="21" y="7" width="4" height="18" rx="1" fill="var(--risk-medium)" />
      </svg>
      <div className="flex min-w-0 flex-col leading-tight group-data-[collapsible=icon]:hidden">
        <span className="text-[0.9375rem] font-semibold tracking-tight">{t('app.name')}</span>
        <span className="truncate text-xs text-muted-foreground">{t('app.org')}</span>
      </div>
    </Link>
  )
}

function ApiStatus() {
  const { t } = useI18n()
  const health = useHealth()
  let tone = 'bg-muted-foreground'
  let label = t('status.checking')
  if (USE_MOCKS) {
    tone = 'bg-risk-medium'
    label = t('status.mocks')
  } else if (health.isError) {
    tone = 'bg-risk-high'
    label = t('status.offline')
  } else if (health.data?.status === 'ok') {
    tone = 'bg-risk-low'
    label = t('status.ok')
  } else if (health.data) {
    tone = 'bg-risk-medium'
    label = t('status.no_artifacts')
  }
  return (
    <div className="flex items-center gap-2 px-2 py-1.5 text-xs text-muted-foreground group-data-[collapsible=icon]:justify-center" title={label}>
      <span className={cn('size-2 shrink-0 rounded-full', tone)} />
      <span className="truncate group-data-[collapsible=icon]:hidden">{label}</span>
    </div>
  )
}

function NavItem({ to, label, icon: Icon, end }: (typeof NAV)[number]['items'][number]) {
  const { t } = useI18n()
  const { setOpenMobile } = useSidebar()
  const { pathname } = useLocation()
  const active = end ? pathname === to : pathname === to || pathname.startsWith(`${to}/`)
  return (
    <SidebarMenuItem>
      <SidebarMenuButton asChild isActive={active} tooltip={t(label)}>
        <NavLink to={to} end={end} onClick={() => setOpenMobile(false)}>
          <Icon />
          <span>{t(label)}</span>
        </NavLink>
      </SidebarMenuButton>
    </SidebarMenuItem>
  )
}

function AppSidebar() {
  const { t } = useI18n()
  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="h-14 justify-center border-b">
        <Brand />
      </SidebarHeader>
      <SidebarContent>
        {NAV.map((g) => (
          <SidebarGroup key={g.group}>
            <SidebarGroupLabel>{t(g.group)}</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                {g.items.map((i) => (
                  <NavItem key={i.to} {...i} />
                ))}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        ))}
      </SidebarContent>
      <SidebarFooter className="border-t">
        <ApiStatus />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}

const SECTION: Record<string, DictKey> = {
  tenders: 'nav.tenders',
  groups: 'nav.groups',
  companies: 'nav.companies',
  score: 'nav.score',
  model: 'nav.model',
}

function Crumbs() {
  const { t } = useI18n()
  const parts = useLocation().pathname.split('/').filter(Boolean)
  const crumbs: { label: string; to?: string }[] = [{ label: t('nav.overview'), to: '/' }]
  if (parts[0] && SECTION[parts[0]]) crumbs.push({ label: t(SECTION[parts[0]]), to: `/${parts[0]}` })
  if (parts[1]) crumbs.push({ label: decodeURIComponent(parts[1]) })
  crumbs[crumbs.length - 1].to = undefined
  return (
    <Breadcrumb className="hidden min-w-0 md:block">
      <BreadcrumbList className="flex-nowrap">
        {crumbs.map((c, i) => (
          <Fragment key={i}>
            {i > 0 && <BreadcrumbSeparator />}
            <BreadcrumbItem className="min-w-0">
              {c.to ? (
                <BreadcrumbLink asChild>
                  <Link to={c.to}>{c.label}</Link>
                </BreadcrumbLink>
              ) : (
                <BreadcrumbPage className="truncate">{c.label}</BreadcrumbPage>
              )}
            </BreadcrumbItem>
          </Fragment>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  )
}

function ThemeMenu() {
  const { t } = useI18n()
  const { theme, resolved, setTheme } = useTheme()
  const opts: { v: Theme; label: DictKey; icon: typeof Sun }[] = [
    { v: 'light', label: 'theme.light', icon: Sun },
    { v: 'dark', label: 'theme.dark', icon: Moon },
    { v: 'system', label: 'theme.system', icon: Monitor },
  ]
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={t('theme.toggle')}>
          {resolved === 'dark' ? <Moon /> : <Sun />}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {opts.map((o) => (
          <DropdownMenuItem key={o.v} onSelect={() => setTheme(o.v)}>
            <o.icon />
            {t(o.label)}
            {theme === o.v && <Check className="ml-auto" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function LangMenu() {
  const { t, lang, setLang } = useI18n()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" className="h-8 px-2 font-medium" aria-label={t('lang.label')}>
          {lang === 'ru' ? 'RU' : 'UZ'}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuLabel>{t('lang.label')}</DropdownMenuLabel>
        {LANGS.map((l) => (
          <DropdownMenuItem key={l.code} onSelect={() => setLang(l.code)}>
            {l.label}
            {lang === l.code && <Check className="ml-auto" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function AppShell() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-w-0">
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b bg-background/95 px-3 backdrop-blur supports-[backdrop-filter]:bg-background/80 md:px-4">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-1 data-[orientation=vertical]:h-4" />
          <Crumbs />
          <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-1.5 md:flex-none">
            <GlobalSearch />
            <LangMenu />
            <ThemeMenu />
          </div>
        </header>
        <Outlet />
      </SidebarInset>
    </SidebarProvider>
  )
}
