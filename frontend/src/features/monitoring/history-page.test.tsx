import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect } from 'vitest';
import { mockApi, renderPage, run } from '@/test/helpers';
import { HistoryPage } from './history-page';
describe('monitoring history', () => {
  it('opens persisted run details and displays HTTP results', async () => {
    mockApi();
    const user = userEvent.setup();
    renderPage(<HistoryPage />);
    await user.click(
      await screen.findByRole('button', { name: 'View run #1' }),
    );
    expect(await screen.findByRole('dialog')).toHaveTextContent(
      'Monitoring run #1',
    );
    expect(await screen.findByText('200')).toBeVisible();
    expect(screen.getByText('1.00 s')).toBeVisible();
  });
  it('requests the next server-side page', async () => {
    const fetcher = mockApi({
      '/checks': { items: [run], total: 30, offset: 0, limit: 20 },
    });
    const user = userEvent.setup();
    renderPage(<HistoryPage />);
    await user.click(await screen.findByRole('button', { name: 'Next' }));
    expect(fetcher).toHaveBeenCalledWith(
      '/api/checks?offset=20&limit=20',
      expect.anything(),
    );
  });
  it('distinguishes empty history from failed requests', async () => {
    mockApi({ '/checks': { items: [], total: 0, offset: 0, limit: 20 } });
    renderPage(<HistoryPage />);
    expect(await screen.findByText('No completed runs')).toBeVisible();
    expect(screen.getByText(/Runs appear after completion/)).toBeVisible();
  });
});
