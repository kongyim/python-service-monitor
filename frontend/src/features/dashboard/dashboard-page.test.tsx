import { screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { renderPage, mockApi, metric } from '@/test/helpers';
import { DashboardPage } from './dashboard-page';
vi.mock('@/features/analytics/charts', () => ({
  TrendChart: ({ title }: { title: string }) => <div>{title} chart</div>,
}));
describe('overview', () => {
  it('renders real query results and check-weighted availability', async () => {
    mockApi({
      '/analytics/metrics': [
        metric,
        {
          ...metric,
          service_id: 2,
          total_checks: 90,
          up: 90,
          down: 0,
          availability: 100,
        },
      ],
    });
    renderPage(<DashboardPage />);
    expect(await screen.findByText('99.00%')).toBeVisible();
    expect(
      screen.getByRole('heading', { name: 'Monitoring overview' }),
    ).toBeVisible();
    expect(
      await screen.findByText('All checked services operational'),
    ).toBeVisible();
    expect(screen.getAllByText('Payments').length).toBeGreaterThan(0);
  });
  it('does not invent availability when there are no observations', async () => {
    mockApi({
      '/analytics/metrics': [],
      '/checks': { items: [], total: 0, offset: 0, limit: 1 },
      '/services': [],
    });
    renderPage(<DashboardPage />);
    expect(
      await screen.findByText('Your service directory is empty'),
    ).toBeVisible();
    expect(screen.queryByText('100.00%')).not.toBeInTheDocument();
    expect(screen.getByText('Ready for your first check')).toBeVisible();
  });
  it('shows a skeleton while queries are loading', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise(() => {})),
    );
    renderPage(<DashboardPage />);
    expect(
      screen.getAllByRole('status', { name: 'Loading' }).length,
    ).toBeGreaterThan(0);
  });
  it('shows a recoverable API error', async () => {
    mockApi({
      '/services': Response.json(
        { detail: 'Database unavailable' },
        { status: 503 },
      ),
    });
    renderPage(<DashboardPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Database unavailable',
    );
  });
});
