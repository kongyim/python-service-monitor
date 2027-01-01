import { cloneElement, type ReactElement } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { TrendChart, ComparisonChart } from './charts';
import { metric } from '@/test/helpers';
// JSDOM has no layout. Keep Recharts components real except its size observer.
vi.mock('recharts', async (importOriginal) => {
  const original = await importOriginal<typeof import('recharts')>();
  return {
    ...original,
    ResponsiveContainer: ({
      children,
    }: {
      children: ReactElement<{ width: number; height: number }>;
    }) => <div>{cloneElement(children, { width: 600, height: 250 })}</div>,
  };
});
describe('analytics visualizations', () => {
  it('exposes exact daily measurements in an accessible table', async () => {
    const user = userEvent.setup();
    render(
      <TrendChart
        title="Availability"
        metric="availability"
        data={[{ ...metric, checked_at: '2027-01-01T00:00:00Z' }]}
      />,
    );
    await user.click(screen.getByText('View chart data'));
    expect(screen.getByRole('cell', { name: '90.00%' })).toBeVisible();
    expect(screen.getByRole('cell', { name: 'Payments' })).toBeVisible();
  });
  it('shows millisecond measurements without converting units', async () => {
    const user = userEvent.setup();
    render(
      <TrendChart
        title="Latency"
        metric="avg_response_time"
        data={[{ ...metric, checked_at: '2027-01-01T00:00:00Z' }]}
      />,
    );
    await user.click(screen.getByText('View chart data'));
    expect(screen.getByRole('cell', { name: '12 ms' })).toBeVisible();
  });
  it('has an explicit empty state', () => {
    render(<ComparisonChart data={[]} />);
    expect(screen.getByText('No monitoring data yet')).toBeVisible();
  });
  it('labels the comparison chart and its source table', () => {
    render(<ComparisonChart data={[metric]} />);
    expect(screen.getByRole('img', { name: /Average and P95/ })).toBeVisible();
  });
});
