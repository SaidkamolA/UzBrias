import { BrainCircuit, Building2, DatabaseZap, FileText, LayoutGrid, LifeBuoy, ListChecks, MessageSquareText, Network, SlidersHorizontal, type LucideIcon } from 'lucide-react'
import type { DictKey } from '@/i18n'

/** Разделы сайта: боковая навигация и палитра команд. */
export const PAGES: { to: string; label: DictKey; icon: LucideIcon; group: 'analysis' | 'tools' }[] = [
  { to: '/', label: 'nav.overview', icon: LayoutGrid, group: 'analysis' },
  { to: '/tenders', label: 'nav.queue', icon: FileText, group: 'analysis' },
  { to: '/groups', label: 'nav.groups', icon: Network, group: 'analysis' },
  { to: '/companies', label: 'nav.companies', icon: Building2, group: 'analysis' },
  { to: '/how', label: 'nav.how', icon: ListChecks, group: 'analysis' },
  { to: '/criteria', label: 'nav.criteria', icon: SlidersHorizontal, group: 'analysis' },
  { to: '/chat', label: 'nav.chat', icon: MessageSquareText, group: 'tools' },
  { to: '/analyze', label: 'nav.analyze', icon: BrainCircuit, group: 'tools' },
  { to: '/data', label: 'nav.data', icon: DatabaseZap, group: 'tools' },
  { to: '/help', label: 'nav.help', icon: LifeBuoy, group: 'tools' },
]
