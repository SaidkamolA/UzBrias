import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiGet, apiSend } from './client'
import type {
  AgentStatus,
  CartelGroup,
  CheckDetail,
  Criteria,
  CriteriaInput,
  CompanyDetail,
  CompanyList,
  Facets,
  GroupGraph,
  Health,
  Methodology,
  Overview,
  TenderDetail,
  TenderExplain,
  TenderList,
  TenderQuery,
} from './types'

const enc = encodeURIComponent

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => apiGet<Health>('/health', undefined, signal),
    refetchInterval: 60_000,
    retry: false,
  })
}

export function useOverview() {
  return useQuery({ queryKey: ['overview'], queryFn: ({ signal }) => apiGet<Overview>('/overview', undefined, signal) })
}

export function useMethodology() {
  return useQuery({
    queryKey: ['methodology'],
    queryFn: ({ signal }) => apiGet<Methodology>('/methodology', undefined, signal),
    staleTime: 10 * 60_000,
  })
}

export function useTenders(q: TenderQuery) {
  return useQuery({
    queryKey: ['tenders', q],
    queryFn: ({ signal }) => apiGet<TenderList>('/tenders', { ...q }, signal),
    placeholderData: keepPreviousData,
  })
}

export function useFacets() {
  return useQuery({
    queryKey: ['facets'],
    queryFn: ({ signal }) => apiGet<Facets>('/tenders/facets', undefined, signal),
    staleTime: 10 * 60_000,
  })
}

export function useTender(id: string | undefined) {
  return useQuery({
    queryKey: ['tender', id],
    queryFn: ({ signal }) => apiGet<TenderDetail>(`/tenders/${enc(id!)}`, undefined, signal),
    enabled: !!id,
  })
}

/** Объяснение лота по шаблону (без языковой модели), запрашивается по кнопке. */
export function useTenderExplain(id: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ['tender-explain', id],
    queryFn: ({ signal }) => apiGet<TenderExplain>(`/tenders/${enc(id!)}/explain`, undefined, signal),
    enabled: !!id && enabled,
  })
}

export function useCheckDetail(id: string | undefined, checkId: string, enabled: boolean) {
  return useQuery({
    queryKey: ['tender-check', id, checkId],
    queryFn: ({ signal }) => apiGet<CheckDetail>(`/tenders/${enc(id!)}/checks/${enc(checkId)}`, undefined, signal),
    enabled: !!id && enabled,
    staleTime: Infinity,
  })
}

export function useCompanyList() {
  return useQuery({
    queryKey: ['companies'],
    queryFn: ({ signal }) => apiGet<CompanyList>('/companies', { limit: 10_000 }, signal),
  })
}

export function useCompany(id: string | undefined) {
  return useQuery({
    queryKey: ['company', id],
    queryFn: ({ signal }) => apiGet<CompanyDetail>(`/companies/${enc(id!)}`, { history_limit: 500 }, signal),
    enabled: !!id,
  })
}

export function useGroups() {
  return useQuery({
    queryKey: ['groups'],
    queryFn: ({ signal }) => apiGet<CartelGroup[]>('/groups', { limit: 1000 }, signal),
  })
}

export function useGroupGraph() {
  return useQuery({
    queryKey: ['groups-graph'],
    queryFn: ({ signal }) => apiGet<GroupGraph>('/groups/graph', { limit: 1000 }, signal),
  })
}

/** Состояние чата (GET /agent/status): режим, модель, доступность. Обновляется раз в 30 с. */
export function useAgentStatus() {
  return useQuery({
    queryKey: ['agent-status'],
    queryFn: ({ signal }) => apiGet<AgentStatus>('/agent/status', undefined, signal),
    refetchInterval: 30_000,
    retry: false,
  })
}

/** Критерии оценки: проверки, баллы, пороги (для всех лотов). */
export function useCriteria() {
  return useQuery({
    queryKey: ['criteria'],
    queryFn: ({ signal }) => apiGet<Criteria>('/criteria', undefined, signal),
    staleTime: 0,
  })
}

/**
 * Сохранить критерии (input) или вернуть по умолчанию (null) — сервер пересчитывает все лоты.
 * После ответа сбрасываются все запросы: баллы, очередь, методика и карточки уже другие.
 */
export function useSaveCriteria() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (input: CriteriaInput | null) =>
      input ? apiSend<Criteria>('PUT', '/criteria', input) : apiSend<Criteria>('DELETE', '/criteria'),
    onSuccess: (data) => {
      qc.setQueryData(['criteria'], data)
      return qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'criteria' })
    },
  })
}
