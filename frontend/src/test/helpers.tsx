import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { render } from '@testing-library/react';
import { vi } from 'vitest';
import type { ReactNode } from 'react';
import type { Service, Metric, Run, Check } from '@/api/queries';
export const service: Service = {
  id: 1,
  name: 'Payments',
  url: 'http://target:8090/ok',
  is_active: true,
  created_at: '2027-01-01T10:00:00Z',
  updated_at: '2027-01-01T10:00:00Z',
};
export const run: Run = {
  id: 1,
  started_at: '2027-01-01T10:00:00Z',
  completed_at: '2027-01-01T10:00:01Z',
  total: 1,
  up: 1,
  down: 0,
};
export const check: Check = {
  id: 1,
  service_id: 1,
  service_name: 'Payments',
  service_url: service.url,
  status: 'UP',
  status_code: 200,
  response_time: 12,
  error: null,
  is_healthy: true,
  checked_at: '2027-01-01T10:00:01Z',
};
export const metric: Metric = {
  service_id: 1,
  service_name: 'Payments',
  total_checks: 10,
  up: 9,
  down: 1,
  availability: 90,
  avg_response_time: 12,
  min_response_time: 4,
  max_response_time: 25,
  p50_response_time: 10,
  p95_response_time: 23,
  p99_response_time: 24,
};
export function renderPage(ui: ReactNode, path = '/') {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
      </QueryClientProvider>,
    ),
  };
}
export function mockApi(overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    '/services': [service],
    '/checks': { items: [run], total: 1, offset: 0, limit: 20 },
    '/checks/1': { ...run, results: [check] },
    '/analytics/metrics': [metric],
    '/analytics/trends': [],
    '/services/1': service,
    '/services/1/checks': { items: [check], total: 1, offset: 0, limit: 20 },
    '/health/live': { status: 'alive' },
    '/health/ready': { status: 'ready' },
    ...overrides,
  };
  const fetcher = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), 'http://local').pathname.replace(
        /^\/api/,
        '',
      );
      if (init?.method === 'DELETE') return new Response(null, { status: 204 });
      if (init?.method === 'POST' && path === '/checks')
        return Response.json({
          ...run,
          run_id: 1,
          execution_time: 1,
          results: [],
        });
      if (init?.method === 'PATCH' || init?.method === 'POST')
        return Response.json({
          ...service,
          ...(JSON.parse(String(init.body)) as object),
        });
      const value = routes[path];
      if (value instanceof Response) return value.clone();
      if (value === undefined)
        throw new Error(`Unexpected API request: ${path}`);
      return Response.json(value);
    },
  );
  vi.stubGlobal('fetch', fetcher);
  return fetcher;
}
