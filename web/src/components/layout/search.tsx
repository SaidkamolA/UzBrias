import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { Building2, FileText, Network, Search } from 'lucide-react'
import { useCompanyList, useGroups } from '@/api/hooks'
import { useUzScores } from '@/api/use-uzscore'
import { UzPair } from '@/components/app/uzscore'
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import { useI18n } from '@/i18n'

const norm = (s: string | null | undefined) => (s ?? '').toLowerCase()

/** Глобальный поиск (⌘K / Ctrl+K): лоты по ID/названию/заказчику, компании по ИНН/названию, группы по ID. */
export function GlobalSearch() {
  const { t, dt } = useI18n()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const uz = useUzScores()
  const companies = useCompanyList()
  const groups = useGroups()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setOpen((o) => !o)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const query = q.trim().toLowerCase()
  const tenderHits = useMemo(() => {
    const items = uz.data?.lots ?? []
    if (!query) {
      const sc = uz.data?.scores
      return [...items].sort((a, b) => (sc?.get(b.tender_id)?.total ?? 0) - (sc?.get(a.tender_id)?.total ?? 0)).slice(0, 5)
    }
    return items
      .filter(
        (x) =>
          norm(x.tender_id).includes(query) ||
          norm(x.lot_number).includes(query) ||
          norm(x.title).includes(query) ||
          norm(x.customer_name ?? x.procuring_entity).includes(query),
      )
      .slice(0, 7)
  }, [uz.data, query])

  const companyHits = useMemo(() => {
    const items = companies.data?.items ?? []
    if (!query) return items.slice(0, 4)
    return items.filter((c) => norm(c.company_id).includes(query) || norm(c.name).includes(query)).slice(0, 7)
  }, [companies.data, query])

  const groupHits = useMemo(() => {
    const items = groups.data ?? []
    if (!query) return items.slice(0, 3)
    return items
      .filter((g) => norm(g.group_id).includes(query) || (g.member_names ?? []).some((n) => norm(n).includes(query)))
      .slice(0, 5)
  }, [groups.data, query])

  const raw = q.trim().toUpperCase()
  const lotId = /^MC-\d+$/.test(raw) ? raw : /^\d{6}$/.test(raw) ? `MC-${raw}` : null
  const stir = /^\d{9}$/.test(raw) ? raw : null

  const go = (path: string) => {
    setOpen(false)
    setQ('')
    navigate(path)
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={t('search.placeholder')}
        className="flex h-9 items-center gap-2 rounded-md border bg-card px-2.5 text-sm text-muted-foreground transition-colors outline-none hover:border-bar-strong hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/40 lg:w-56 lg:px-3.5"
      >
        <Search className="size-4 shrink-0" />
        <span className="hidden truncate lg:inline">{t('search.short')}</span>
        <kbd className="ml-auto hidden rounded border bg-tile px-1.5 py-0.5 text-[0.6875rem] font-medium text-muted-foreground lg:inline">
          ⌘K
        </kbd>
      </button>
      <CommandDialog open={open} onOpenChange={setOpen} title={t('search.placeholder')} description={t('search.hint')}>
        <Command shouldFilter={false}>
          <CommandInput value={q} onValueChange={setQ} placeholder={t('search.placeholder')} />
          <CommandList>
            <CommandEmpty>{t('search.empty')}</CommandEmpty>
            {(lotId || stir) && (
              <CommandGroup>
                <CommandItem value={`direct-${raw}`} onSelect={() => go(lotId ? `/tenders/${lotId}` : `/companies/${stir}`)}>
                  {lotId ? <FileText /> : <Building2 />}
                  {lotId ? t('search.open_tender', { id: lotId }) : t('search.open_company', { id: stir! })}
                </CommandItem>
              </CommandGroup>
            )}
            {tenderHits.length > 0 && (
              <CommandGroup heading={t('search.tenders')}>
                {tenderHits.map((x) => (
                  <CommandItem key={x.tender_id} value={`t-${x.tender_id}`} onSelect={() => go(`/tenders/${x.tender_id}`)}>
                    <FileText />
                    <span className="shrink-0 font-medium">{x.tender_id}</span>
                    <span className="truncate text-muted-foreground">{dt(x.title ?? x.customer_name)}</span>
                    {uz.data?.scores.get(x.tender_id) && <UzPair score={uz.data.scores.get(x.tender_id)} className="ml-auto" />}
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
            {groupHits.length > 0 && (
              <CommandGroup heading={t('search.groups')}>
                {groupHits.map((g) => (
                  <CommandItem key={g.group_id} value={`g-${g.group_id}`} onSelect={() => go(`/groups?g=${g.group_id}`)}>
                    <Network />
                    <span className="shrink-0 font-medium">{g.group_id}</span>
                    <span className="truncate text-muted-foreground">{(g.member_names ?? g.members).join(' · ')}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
            {companyHits.length > 0 && (
              <CommandGroup heading={t('search.companies')}>
                {companyHits.map((c) => (
                  <CommandItem key={c.company_id} value={`c-${c.company_id}`} onSelect={() => go(`/companies/${c.company_id}`)}>
                    <Building2 />
                    <span className="truncate font-medium">{c.name ?? c.company_id}</span>
                    <span className="tabular ml-auto shrink-0 text-muted-foreground">{c.company_id}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
          </CommandList>
        </Command>
      </CommandDialog>
    </>
  )
}
