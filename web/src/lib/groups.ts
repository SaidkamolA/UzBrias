import { useMemo } from 'react'
import { useGroups } from '@/api/hooks'
import type { CartelGroup } from '@/api/types'

export interface GroupIndex {
  groups: CartelGroup[]
  /** company_id → порядковый номер группы (он же слот категориальной шкалы) */
  indexOf: Map<string, number>
  groupOf: Map<string, CartelGroup>
  names: Map<string, string>
}

/** Группы в порядке убывания скора; цвет группы закреплён за её позицией в этом списке. */
export function useGroupIndex(): GroupIndex & { isPending: boolean; error: unknown; refetch: () => void } {
  const q = useGroups()
  const idx = useMemo(() => {
    const groups = [...(q.data ?? [])].sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
    const indexOf = new Map<string, number>()
    const groupOf = new Map<string, CartelGroup>()
    const names = new Map<string, string>()
    groups.forEach((g, i) => {
      g.members.forEach((m, j) => {
        indexOf.set(m, i)
        groupOf.set(m, g)
        const n = g.member_names?.[j]
        if (n) names.set(m, n)
      })
    })
    return { groups, indexOf, groupOf, names }
  }, [q.data])
  return { ...idx, isPending: q.isPending, error: q.error, refetch: q.refetch }
}

export function groupColor(i: number | undefined) {
  if (i === undefined || i < 0) return 'var(--chart-other)'
  return i < 8 ? `var(--chart-${i + 1})` : 'var(--chart-other)'
}
