import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect } from 'vitest';
import { mockApi, renderPage } from '@/test/helpers';
import { SystemPage } from './system-page';
describe('system health', () => {
  it('shows successful API probes and unsupported coordinator state', async () => {
    mockApi();
    renderPage(<SystemPage />);
    expect(await screen.findAllByText('Ready')).toHaveLength(2);
    expect(screen.getByText(/Runtime state is not exposed/)).toBeVisible();
  });
  it('shows database unavailability independently of liveness', async () => {
    mockApi({
      '/health/ready': Response.json(
        { detail: 'Database unavailable' },
        { status: 503 },
      ),
    });
    const user = userEvent.setup();
    renderPage(<SystemPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Database unavailable',
    );
    expect(screen.getByText('Ready')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Refresh status' }));
    expect(await screen.findByText('Unavailable')).toBeVisible();
  });
});
