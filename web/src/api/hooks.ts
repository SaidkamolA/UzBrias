import { useMutation, useQueries, useQuery } from '@tanstack/react-query'
import { apiGet, apiPostForm } from './client'
import type {
  CartelGroup,
  CompanyDetail,
  CompanyList,
  Coverage,
  GroupGraph,
  Health,
  Metrics,
  ScoreResult,
  TenderDetail,
  TenderList,
  TenderQuery,
} from './types'

/** Все оценённые лоты разом (120 на реальных данных), фильтры/сортировка — на клиенте. */
export const ALL_TENDERS_LIMIT = 10_000

export const qk = {
  health: ['health'] as const,
  metrics: ['metrics'] as const,
  tenders: (q: TenderQuery) => ['tenders', q] as const,
  tender: (id: string) => ['tender', id] as const,
  company: (id: string, limit: number) => ['company', id, limit] as const,
  groups: (p: GroupsQuery) => ['groups', p] as const,
  group: (id: string) => ['group', id] as const,
  graph: (p: GroupsQuery) => ['groups-graph', p] as const,
  coverage: ['coverage'] as const,
  companies: ['companies'] as const,
}

export interface GroupsQuery {
  include_zero?: boolean
  type?: 'pair' | 'triple'
}

export function useHealth() {
  return useQuery({
    queryKey: qk.health,
    queryFn: ({ signal }) => apiGet<Health>('/health', undefined, signal),
    refetchInterval: 30_000,
    retry: false,
  })
}

export function useMetrics() {
  return useQuery({
    queryKey: qk.metrics,
    queryFn: ({ signal }) => apiGet<Metrics>('/metrics', undefined, signal),
  })
}

export function useTenders(q: TenderQuery = { limit: ALL_TENDERS_LIMIT }) {
  return useQuery({
    queryKey: qk.tenders(q),
    queryFn: ({ signal }) => apiGet<TenderList>('/tenders', { ...q }, signal),
  })
}

export function useAllTenders() {
  return useTenders({ limit: ALL_TENDERS_LIMIT })
}

export function useTender(id: string | undefined) {
  return useQuery({
    queryKey: qk.tender(id ?? ''),
    queryFn: ({ signal }) => apiGet<TenderDetail>(`/tenders/${encodeURIComponent(id!)}`, undefined, signal),
    enabled: !!id,
  })
}

export function useCompany(id: string | undefined, historyLimit = 1000) {
  return useQuery({
    queryKey: qk.company(id ?? '', historyLimit),
    queryFn: ({ signal }) =>
      apiGet<CompanyDetail>(`/companies/${encodeURIComponent(id!)}`, { history_limit: historyLimit }, signal),
    enabled: !!id,
  })
}

/** Профили нескольких компаний (для рёбер графа и ротации побед). */
export function useCompanies(ids: string[], historyLimit = 5000) {
  return useQueries({
    queries: ids.map((id) => ({
      queryKey: qk.company(id, historyLimit),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        apiGet<CompanyDetail>(`/companies/${encodeURIComponent(id)}`, { history_limit: historyLimit }, signal),
      staleTime: 5 * 60_000,
    })),
    combine: (results) => ({
      data: results.map((r) => r.data).filter((d): d is CompanyDetail => !!d),
      isPending: results.some((r) => r.isPending),
      loaded: results.filter((r) => r.isSuccess).length,
      total: results.length,
    }),
  })
}

export function useGroups(p: GroupsQuery = {}) {
  return useQuery({
    queryKey: qk.groups(p),
    queryFn: ({ signal }) =>
      apiGet<CartelGroup[]>('/groups', { include_zero: p.include_zero ? 'true' : undefined, type: p.type, limit: 5000 }, signal),
  })
}

export function useGroup(id: string | undefined) {
  return useQuery({
    queryKey: qk.group(id ?? ''),
    queryFn: ({ signal }) => apiGet<CartelGroup>(`/groups/${encodeURIComponent(id!)}`, undefined, signal),
    enabled: !!id,
  })
}

export function useGroupGraph(p: GroupsQuery = {}) {
  return useQuery({
    queryKey: qk.graph(p),
    queryFn: ({ signal }) =>
      apiGet<GroupGraph>('/groups/graph', { include_zero: p.include_zero ? 'true' : undefined, type: p.type, limit: 5000 }, signal),
  })
}

export function useCoverage() {
  return useQuery({
    queryKey: qk.coverage,
    queryFn: ({ signal }) => apiGet<Coverage>('/coverage', undefined, signal),
  })
}

/** Все компании (их ~100): поиск и таблицы — на клиенте. */
export function useCompanyList() {
  return useQuery({
    queryKey: qk.companies,
    queryFn: ({ signal }) => apiGet<CompanyList>('/companies', { limit: 10_000 }, signal),
  })
}

export interface ScoreFiles {
  bids: File
  tenders?: File | null
  companies?: File | null
}

export function useScore() {
  return useMutation({
    mutationFn: ({ bids, tenders, companies }: ScoreFiles) => {
      const form = new FormData()
      form.append('file', bids)
      if (tenders) form.append('tenders_file', tenders)
      if (companies) form.append('companies_file', companies)
      return apiPostForm<ScoreResult>('/score', form)
    },
  })
}
