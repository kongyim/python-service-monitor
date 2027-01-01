import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { mockApi, renderPage } from '@/test/helpers';
import { AnalyticsPage } from './analytics-page';
import { RangeFilter } from './range-filter';
vi.mock('./charts', () => ({
  TrendChart: () => <div>Trend chart</div>,
  ComparisonChart: () => <div>Comparison chart</div>,
}));
describe('analytics', () => {
  it('displays backend availability and percentile measurements', async () => {
    mockApi();
    renderPage(<AnalyticsPage />);
    expect(await screen.findByText('90.00%')).toBeVisible();
    expect(screen.getByText('23 ms')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Export CSV' })).toBeEnabled();
  });
  it('handles an empty dataset and disables export', async () => {
    mockApi({ '/analytics/metrics': [] });
    renderPage(<AnalyticsPage />);
    expect(await screen.findByText('No checks in this period')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Export CSV' })).toBeDisabled();
  });
  it('surfaces analytics errors', async () => {
    mockApi({
      '/analytics/metrics': Response.json(
        { detail: 'Analytics unavailable' },
        { status: 503 },
      ),
    });
    renderPage(<AnalyticsPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Analytics unavailable',
    );
  });
  it('rejects date ranges longer than the backend allows', async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    renderPage(
      <RangeFilter
        range={{
          start_at: '2026-01-01T00:00:00Z',
          end_at: '2027-01-01T00:00:00Z',
        }}
        onChange={onChange}
      />,
    );
    await user.click(screen.getByRole('button', { name: 'Apply filters' }));
    expect(screen.getByRole('alert')).toHaveTextContent('up to 90 days');
    expect(onChange).not.toHaveBeenCalled();
  });
  it('submits timezone-aware date filters', async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    renderPage(
      <RangeFilter
        range={{
          start_at: '2027-01-01T00:00:00Z',
          end_at: '2027-01-02T00:00:00Z',
        }}
        onChange={onChange}
      />,
    );
    await user.click(screen.getByRole('button', { name: 'Apply filters' }));
    expect(onChange).toHaveBeenCalledWith({
      start_at: '2027-01-01T00:00:00.000Z',
      end_at: '2027-01-02T00:00:00.000Z',
    });
  });
});
