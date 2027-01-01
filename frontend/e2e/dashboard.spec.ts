import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

test.beforeAll(async ({ request }) => {
  const marker = await request.get('/e2e-stack.json');
  expect(await marker.json()).toEqual({
    stack: 'service-monitor-e2e',
    disposable: true,
  });
});

test('complete service lifecycle with real API, database and local monitoring targets', async ({
  page,
  request,
}) => {
  const name = `E2E checkout ${Date.now().toString(36).slice(-4)}`;
  let id: number | undefined;
  try {
    await page.goto('/');
    await expect(
      page.getByRole('heading', { name: 'Monitoring overview' }),
    ).toBeVisible();
    await page
      .getByRole('navigation')
      .getByRole('link', { name: 'Services', exact: true })
      .click();
    await page.getByRole('button', { name: 'Add service' }).click();
    await page.getByLabel('Service name').fill(name);
    await page.getByLabel('URL', { exact: true }).fill('http://target:8090/ok');
    await page
      .getByRole('button', { name: 'Create service', exact: true })
      .click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    const services = (await (
      await request.get('/api/services?active_only=false')
    ).json()) as { id: number; name: string }[];
    id = services.find((service) => service.name === name)?.id;
    expect(id).toBeDefined();
    const row = page
      .getByRole('row')
      .filter({ has: page.getByRole('link', { name, exact: true }) });
    await row
      .getByRole('button', { name: `Edit ${name}`, exact: true })
      .click();
    await page.getByLabel('Service name').fill(`${name} updated`);
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    const updated = page.getByRole('row').filter({
      has: page.getByRole('link', { name: `${name} updated`, exact: true }),
    });
    await updated
      .getByRole('button', { name: `Deactivate ${name} updated`, exact: true })
      .click();
    await expect(updated.getByText('Inactive', { exact: true })).toBeVisible();
    await updated
      .getByRole('button', { name: `Activate ${name} updated`, exact: true })
      .click();
    await expect(updated.getByText('Active', { exact: true })).toBeVisible();
    await page
      .getByRole('navigation')
      .getByRole('link', { name: 'Overview' })
      .click();
    await page.getByRole('button', { name: 'Run monitoring' }).click();
    await expect(page.getByText(/Run #\d+ complete/)).toBeVisible({
      timeout: 20_000,
    });
    await page
      .getByRole('navigation')
      .getByRole('link', { name: 'Monitoring history' })
      .click();
    await expect(
      page.getByRole('button', { name: /View run #/ }).first(),
    ).toBeVisible();
    await page
      .getByRole('button', { name: /View run #/ })
      .first()
      .click();
    await expect(
      page.getByRole('dialog').getByText(`${name} updated`, { exact: true }),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Close dialog' }).click();
    await page
      .getByRole('navigation')
      .getByRole('link', { name: 'Analytics' })
      .click();
    await expect(
      page.getByRole('cell', { name: `${name} updated`, exact: true }),
    ).toBeVisible();
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export CSV' }).click();
    expect((await download).suggestedFilename()).toBe('service_metrics.csv');
    await page.goto(`/services/${id}`);
    await expect(
      page.getByRole('heading', { name: `${name} updated`, exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Historical checks & errors' }),
    ).toBeVisible();
    await page.goto('/services');
    await updated
      .getByRole('button', { name: `Delete ${name} updated`, exact: true })
      .click();
    await page.getByRole('button', { name: 'Confirm delete' }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(updated.getByText('Inactive', { exact: true })).toBeVisible();
    await page
      .getByRole('navigation')
      .getByRole('link', { name: 'System status' })
      .click();
    await expect(page.getByText('Ready', { exact: true })).toHaveCount(2);
  } finally {
    // The API soft-deletes. Only this test's service is deactivated; the whole
    // dedicated tmpfs database disappears when the test stack is stopped.
    if (id) await request.delete(`/api/services/${id}`);
  }
});

test('captures the actual dashboard and verifies dark and mobile layouts', async ({
  page,
  request,
}) => {
  const ids: number[] = [];
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  try {
    for (const [name, path] of [
      ['Gateway API', 'ok'],
      ['Payments API', 'slow'],
      ['Inventory worker', 'ok'],
      ['Search endpoint', 'down'],
    ]) {
      const response = await request.post('/api/services', {
        data: {
          name: `${name} · ${Date.now().toString(36).slice(-4)}`,
          url: `http://target:8090/${path}`,
        },
      });
      expect(response.ok()).toBeTruthy();
      ids.push(((await response.json()) as { id: number }).id);
    }
    const response = await request.post('/api/checks', {
      data: { max_concurrency: 5 },
    });
    expect(response.ok()).toBeTruthy();
    await page.setViewportSize({ width: 1440, height: 1100 });
    await page.goto('/');
    await expect(
      page.getByRole('heading', { name: 'Monitoring overview' }),
    ).toBeVisible();
    await expect(
      page.getByText('1 service down in the latest run'),
    ).toBeVisible();
    await expect(page.getByText(/Gateway API/).first()).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await mkdir('../docs/screenshots', { recursive: true });
    await page.screenshot({
      path: '../docs/screenshots/dashboard-light.png',
      fullPage: true,
    });
    await page.getByRole('button', { name: 'Switch to dark mode' }).click();
    await expect(page.locator('html')).toHaveClass('dark');
    await page.screenshot({
      path: '../docs/screenshots/dashboard-dark.png',
      fullPage: true,
    });
    await page.reload();
    await expect(page.locator('html')).toHaveClass('dark');
    await page.getByRole('button', { name: 'Switch to light mode' }).click();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(
      page.getByRole('button', { name: 'Open navigation' }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: '../docs/screenshots/dashboard-mobile.png',
      fullPage: true,
    });
    await page.getByRole('button', { name: 'Open navigation' }).click();
    await page
      .getByRole('navigation')
      .getByRole('link', { name: 'Services', exact: true })
      .click();
    await expect(
      page.getByRole('heading', { name: 'Services', exact: true }),
    ).toBeVisible();
    await page.setViewportSize({ width: 820, height: 1180 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.setViewportSize({ width: 1440, height: 1100 });
    await page.getByRole('button', { name: 'Collapse sidebar' }).click();
    await expect(
      page.getByRole('button', { name: 'Expand sidebar' }),
    ).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    for (const id of ids) await request.delete(`/api/services/${id}`);
  }
});
