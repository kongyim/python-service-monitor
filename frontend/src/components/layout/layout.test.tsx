import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Routes, Route } from 'react-router-dom';
import { describe, it, expect } from 'vitest';
import { renderPage } from '@/test/helpers';
import { Layout } from './layout';
describe('dashboard shell', () => {
  it('navigates, collapses the sidebar, and persists theme preference', async () => {
    document.documentElement.classList.remove('dark');
    const user = userEvent.setup();
    renderPage(
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<div>Overview content</div>} />
          <Route path="services" element={<div>Directory content</div>} />
        </Route>
      </Routes>,
    );
    await user.click(screen.getByRole('link', { name: 'Services' }));
    expect(screen.getByText('Directory content')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Collapse sidebar' }));
    expect(
      screen.getByRole('button', { name: 'Expand sidebar' }),
    ).toBeVisible();
    await user.click(
      screen.getByRole('button', { name: 'Switch to dark mode' }),
    );
    expect(document.documentElement).toHaveClass('dark');
    expect(localStorage.getItem('signal-theme')).toBe('dark');
    await user.click(
      screen.getByRole('button', { name: 'Switch to light mode' }),
    );
    expect(document.documentElement).not.toHaveClass('dark');
  });
});
