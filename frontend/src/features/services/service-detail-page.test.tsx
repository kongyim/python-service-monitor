import { screen } from '@testing-library/react';
import { Routes, Route } from 'react-router-dom';
import { describe, it, expect, vi } from 'vitest';
import { mockApi, renderPage } from '@/test/helpers';
import { ServiceDetailPage } from './service-detail-page';
vi.mock('@/features/analytics/charts', () => ({
  TrendChart: () => <div>Trend chart</div>,
}));
const detail = (
  <Routes>
    <Route path="/services/:id" element={<ServiceDetailPage />} />
  </Routes>
);
describe('service details', () => {
  it('shows configuration, latest results and backend percentiles', async () => {
    mockApi();
    renderPage(detail, '/services/1');
    expect(
      await screen.findByRole('heading', { name: 'Payments' }),
    ).toBeVisible();
    expect(await screen.findByText('23 ms')).toBeVisible();
    expect(screen.getByText('90.00%')).toBeVisible();
    expect(
      screen.getByRole('heading', { name: 'Historical checks & errors' }),
    ).toBeVisible();
  });
  it('rejects invalid IDs before requesting the API', async () => {
    const fetcher = mockApi();
    renderPage(detail, '/services/nope');
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Invalid service ID',
    );
    expect(fetcher).not.toHaveBeenCalled();
  });
  it('surfaces missing services', async () => {
    mockApi({
      '/services/1': Response.json(
        { detail: 'Service not found' },
        { status: 404 },
      ),
    });
    renderPage(detail, '/services/1');
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Service not found',
    );
  });
});
