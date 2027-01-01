import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { toast } from 'sonner';
import { renderPage, mockApi } from '@/test/helpers';
import { MonitorButton } from './monitor-button';
vi.mock('sonner', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn() },
}));
describe('manual monitoring', () => {
  it('prevents duplicate requests while pending', async () => {
    let finish: (value: Response) => void = () => {};
    const fetcher = vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          finish = resolve;
        }),
    );
    vi.stubGlobal('fetch', fetcher);
    const user = userEvent.setup();
    renderPage(
      <>
        <MonitorButton />
        <MonitorButton />
      </>,
    );
    await user.click(
      screen.getAllByRole('button', { name: 'Run monitoring' })[0]!,
    );
    screen
      .getAllByRole('button', { name: 'Monitoring…' })
      .forEach((button) => expect(button).toBeDisabled());
    expect(fetcher).toHaveBeenCalledTimes(1);
    finish(Response.json({ run_id: 4, up: 1, down: 0 }));
    await waitFor(() =>
      expect(
        screen.getAllByRole('button', { name: 'Run monitoring' })[0],
      ).toBeEnabled(),
    );
    expect(toast.success).toHaveBeenCalled();
  });
  it('handles HTTP 409 as an expected busy state', async () => {
    const fetcher = mockApi();
    fetcher.mockResolvedValue(
      Response.json({ detail: 'Busy' }, { status: 409 }),
    );
    const user = userEvent.setup();
    renderPage(<MonitorButton />);
    await user.click(screen.getByRole('button'));
    await waitFor(() =>
      expect(toast.info).toHaveBeenCalledWith(
        expect.stringContaining('already running'),
      ),
    );
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button')).toBeEnabled();
  });
  it('handles backend shutdown without retrying a mutation', async () => {
    const fetcher = mockApi();
    fetcher.mockResolvedValue(
      Response.json({ detail: 'Monitoring is shutting down' }, { status: 503 }),
    );
    const user = userEvent.setup();
    renderPage(<MonitorButton />);
    await user.click(screen.getByRole('button'));
    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith('Monitoring is shutting down'),
    );
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
  it('invalidates dashboard data after success', async () => {
    mockApi();
    const user = userEvent.setup();
    const { client } = renderPage(<MonitorButton />);
    const invalidate = vi.spyOn(client, 'invalidateQueries');
    await user.click(screen.getByRole('button'));
    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: ['analytics'] }),
    );
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['checks'] });
  });
});
