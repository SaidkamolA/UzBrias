import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { Building2, FileText, Search } from 'lucide-react'
import { useAllTenders } from '@/api/hooks'
import { RiskBadge } from '@/components/app/risk'
import { Button } from '@/components/ui/button'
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
import { useGroupIndex } from '@/lib/groups'

/** Глобальный поиск (⌘K / Ctrl+K): тендеры по ID/заказчику, компании по ID/названию. */
export function GlobalSearch() {
  const { t } = useI18n()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const tenders = useAllTenders()
  const { names } = useGroupIndex()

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
    if (!query) return (tenders.data?.items ?? []).slice(0, 5)
    return (tenders.data?.items ?? [])
      .filter(
        (x) =>
          x.tender_id.toLowerCase().includes(query) ||
          (x.procuring_entity ?? '').toLowerCase().includes(query),
      )
      .slice(0, 7)
  }, [tenders.data, query])

  const companyHits = useMemo(() => {
    const ids = new Map<string, string>(names)
    for (const x of tenders.data?.items ?? []) if (x.winner_id && !ids.has(x.winner_id)) ids.set(x.winner_id, x.winner_id)
    const all = [...ids.entries()]
    if (!query) return all.slice(0, 5)
    return all.filter(([id, name]) => id.toLowerCase().includes(query) || name.toLowerCase().includes(query)).slice(0, 7)
  }, [names, tenders.data, query])

  const raw = q.trim().toUpperCase()
  const looksTender = /^T\d+$/.test(raw)
  const looksCompany = /^C\d+$/.test(raw)

  const go = (path: string) => {
    setOpen(false)
    setQ('')
    navigate(path)
  }

  return (
    <>
      <Button
        variant="outline"
        className="h-8 w-full min-w-0 max-w-72 shrink justify-start gap-2 px-2.5 font-normal text-muted-foreground md:w-72"
        onClick={() => setOpen(true)}
      >
        <Search className="size-4" />
        <span className="truncate">{t('search.placeholder')}</span>
        <kbd className="ml-auto hidden rounded-sm border bg-muted px-1.5 text-[0.6875rem] sm:inline">⌘K</kbd>
      </Button>
      <CommandDialog open={open} onOpenChange={setOpen} title={t('search.placeholder')} description={t('search.hint')}>
        <Command shouldFilter={false}>
          <CommandInput value={q} onValueChange={setQ} placeholder={t('search.hint')} />
          <CommandList>
            <CommandEmpty>{t('search.empty')}</CommandEmpty>
            {(looksTender || looksCompany) && (
              <CommandGroup>
                <CommandItem
                  value={`direct-${raw}`}
                  onSelect={() => go(looksTender ? `/tenders/${raw}` : `/companies/${raw}`)}
                >
                  {looksTender ? <FileText /> : <Building2 />}
                  {looksTender ? t('search.open_tender', { id: raw }) : t('search.open_company', { id: raw })}
                </CommandItem>
              </CommandGroup>
            )}
            {tenderHits.length > 0 && (
              <CommandGroup heading={t('search.tenders')}>
                {tenderHits.map((x) => (
                  <CommandItem key={x.tender_id} value={`t-${x.tender_id}`} onSelect={() => go(`/tenders/${x.tender_id}`)}>
                    <FileText />
                    <span className="font-medium">{x.tender_id}</span>
                    <span className="truncate text-muted-foreground">{x.procuring_entity}</span>
                    <RiskBadge level={x.risk_level} className="ml-auto" />
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
            {companyHits.length > 0 && (
              <CommandGroup heading={t('search.companies')}>
                {companyHits.map(([id, name]) => (
                  <CommandItem key={id} value={`c-${id}`} onSelect={() => go(`/companies/${id}`)}>
                    <Building2 />
                    <span className="font-medium">{id}</span>
                    {name !== id && <span className="truncate text-muted-foreground">{name}</span>}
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
