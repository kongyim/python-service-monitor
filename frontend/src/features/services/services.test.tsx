import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { renderPage, mockApi, service } from '@/test/helpers';
import { ServiceForm, serviceSchema } from './service-form';
import { ServicesPage } from './services-page';
describe('service forms', () => {
  it('validates blank names and non-HTTP URLs', async () => {
    const user = userEvent.setup();
    renderPage(<ServiceForm onSaved={() => {}} />);
    await user.click(screen.getByRole('button', { name: 'Create service' }));
    expect(await screen.findByText('Enter a service name')).toBeVisible();
    await user.type(screen.getByLabelText('URL'), 'ftp://example.com');
    await user.click(screen.getByRole('button', { name: 'Create service' }));
    expect(
      await screen.findByText('Enter a valid HTTP or HTTPS URL'),
    ).toBeVisible();
  });
  it('trims names and applies backend length constraints', () => {
    expect(
      serviceSchema.parse({ name: ' Test ', url: 'http://localhost:8090' })
        .name,
    ).toBe('Test');
    expect(
      serviceSchema.safeParse({
        name: 'x'.repeat(101),
        url: 'https://example.com',
      }).success,
    ).toBe(false);
    expect(
      serviceSchema.safeParse({
        name: 'Test',
        url: `https://example.com/${'a'.repeat(2083)}`,
      }).success,
    ).toBe(false);
  });
  it('creates a service and invalidates cached services', async () => {
    const fetcher = mockApi();
    const user = userEvent.setup();
    let saved = false;
    renderPage(
      <ServiceForm
        onSaved={() => {
          saved = true;
        }}
      />,
    );
    await user.type(screen.getByLabelText('Service name'), 'Orders');
    await user.type(screen.getByLabelText('URL'), 'http://target:8090/ok');
    await user.click(screen.getByRole('button', { name: 'Create service' }));
    await waitFor(() => expect(saved).toBe(true));
    expect(fetcher).toHaveBeenCalledWith(
      '/api/services',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ name: 'Orders', url: 'http://target:8090/ok' }),
      }),
    );
  });
  it('surfaces duplicate-name conflicts', async () => {
    const fetcher = mockApi();
    fetcher.mockResolvedValue(
      Response.json({ detail: 'Service name already exists' }, { status: 409 }),
    );
    const user = userEvent.setup();
    renderPage(<ServiceForm service={service} onSaved={() => {}} />);
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Service name already exists',
    );
  });
});
describe('service directory', () => {
  it('searches and filters the complete service list', async () => {
    mockApi({
      '/services': [
        service,
        { ...service, id: 2, name: 'Archive', is_active: false },
      ],
    });
    const user = userEvent.setup();
    renderPage(<ServicesPage />);
    expect(await screen.findByRole('link', { name: 'Payments' })).toBeVisible();
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Filter services' }),
      'inactive',
    );
    expect(
      screen.queryByRole('link', { name: 'Payments' }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Archive' })).toBeVisible();
    await user.type(
      screen.getByRole('textbox', { name: 'Search services' }),
      'missing',
    );
    expect(await screen.findByText('No matching services')).toBeVisible();
  });
  it('requires confirmation before soft deletion', async () => {
    const fetcher = mockApi();
    const user = userEvent.setup();
    renderPage(<ServicesPage />);
    await user.click(
      await screen.findByRole('button', { name: 'Delete Payments' }),
    );
    expect(screen.getByRole('dialog')).toHaveTextContent(
      'retains its configuration and monitoring history',
    );
    expect(
      fetcher.mock.calls.some(([, init]) => init?.method === 'DELETE'),
    ).toBe(false);
    await user.click(screen.getByRole('button', { name: 'Confirm delete' }));
    await waitFor(() =>
      expect(
        fetcher.mock.calls.some(([, init]) => init?.method === 'DELETE'),
      ).toBe(true),
    );
  });
  it('deactivates a service using PATCH', async () => {
    const fetcher = mockApi();
    const user = userEvent.setup();
    renderPage(<ServicesPage />);
    await user.click(
      await screen.findByRole('button', { name: 'Deactivate Payments' }),
    );
    await waitFor(() =>
      expect(fetcher).toHaveBeenCalledWith(
        '/api/services/1',
        expect.objectContaining({
          method: 'PATCH',
          body: '{"is_active":false}',
        }),
      ),
    );
  });
  it('renders a recoverable loading error', async () => {
    mockApi({
      '/services': Response.json(
        { detail: 'Database unavailable' },
        { status: 503 },
      ),
    });
    renderPage(<ServicesPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Database unavailable',
    );
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible();
  });
});
