import { queryOptions } from '@tanstack/react-query';
import { request, search } from './client';
import type { components } from './schema';
type Schemas = components['schemas'];
export type Service = Schemas['ServiceResponse'];
export type ServiceInput = Schemas['ServiceCreate'];
export type ServiceUpdate = Schemas['ServiceUpdate'];
export type Check = Schemas['HistoricalCheckResultResponse'];
export type Run = Schemas['CheckRunResponse'];
export type Metric = Schemas['AnalyticsMetricsResponse'];
export type Trend = Schemas['AnalyticsTrendResponse'];
export type Range = { start_at: string; end_at: string; service_id?: number };
export type Page<T> = {
  items: T[];
  total: number;
  offset: number;
  limit: number;
};
export const keys = {
  services: ['services'] as const,
  checks: ['checks'] as const,
  analytics: ['analytics'] as const,
};
export const queries = {
  services: () =>
    queryOptions({
      queryKey: keys.services,
      queryFn: ({ signal }) =>
        request<Service[]>('/services?active_only=false', { signal }),
    }),
  service: (id: number) =>
    queryOptions({
      queryKey: [...keys.services, id],
      queryFn: ({ signal }) => request<Service>(`/services/${id}`, { signal }),
    }),
  runs: (offset = 0, limit = 20) =>
    queryOptions({
      queryKey: [...keys.checks, { offset, limit }],
      queryFn: ({ signal }) =>
        request<Page<Run>>(`/checks${search({ offset, limit })}`, { signal }),
      refetchInterval: 60_000,
    }),
  run: (id?: number) =>
    queryOptions({
      queryKey: [...keys.checks, 'run', id],
      queryFn: ({ signal }) =>
        request<Schemas['CheckRunDetailResponse']>(`/checks/${id}`, { signal }),
      enabled: id !== undefined,
    }),
  history: (id: number, offset = 0, range?: Range) =>
    queryOptions({
      queryKey: [...keys.checks, 'service', id, offset, range],
      queryFn: ({ signal }) =>
        request<Page<Check>>(
          `/services/${id}/checks${search({ offset, limit: 20, start_at: range?.start_at, end_at: range?.end_at })}`,
          { signal },
        ),
    }),
  metrics: (range: Range) =>
    queryOptions({
      queryKey: [...keys.analytics, 'metrics', range],
      queryFn: ({ signal }) =>
        request<Metric[]>(`/analytics/metrics${search(range)}`, { signal }),
    }),
  trends: (range: Range) =>
    queryOptions({
      queryKey: [...keys.analytics, 'trends', range],
      queryFn: ({ signal }) =>
        request<Trend[]>(
          `/analytics/trends${search({ ...range, frequency: 'D' })}`,
          { signal },
        ),
    }),
  health: (kind: 'live' | 'ready') =>
    queryOptions({
      queryKey: ['health', kind],
      queryFn: ({ signal }) =>
        request<Record<string, string>>(`/health/${kind}`, { signal }),
      refetchInterval: 60_000,
      retry: false,
    }),
};
export const api = {
  createService: (data: ServiceInput) =>
    request<Service>('/services', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  updateService: (id: number, data: ServiceUpdate) =>
    request<Service>(`/services/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),
  deleteService: (id: number) =>
    request<void>(`/services/${id}`, { method: 'DELETE' }),
  monitor: () =>
    request<Schemas['CheckResponse']>(
      '/checks',
      { method: 'POST', body: JSON.stringify({ max_concurrency: 5 }) },
      300_000,
    ),
};
