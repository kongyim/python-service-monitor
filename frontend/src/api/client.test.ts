import { describe, it, expect, vi } from 'vitest';
import { request, search, ApiError } from './client';
describe('API client', () => {
  it('uses the relative API base and forwards JSON headers', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ id: 1 }));
    vi.stubGlobal('fetch', fetcher);
    expect(await request('/services', { method: 'POST', body: '{}' })).toEqual({
      id: 1,
    });
    expect(fetcher).toHaveBeenCalledWith(
      '/api/services',
      expect.objectContaining({
        headers: { 'Content-Type': 'application/json' },
      }),
    );
  });
  it('accepts an empty delete response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(null, { status: 204 })),
    );
    expect(await request('/services/1', { method: 'DELETE' })).toBeUndefined();
  });
  it.each([409, 503, 404])(
    'preserves HTTP %s and server detail',
    async (status) => {
      vi.stubGlobal(
        'fetch',
        vi
          .fn()
          .mockResolvedValue(
            Response.json({ detail: 'Unavailable' }, { status }),
          ),
      );
      await expect(request('/checks')).rejects.toMatchObject({
        status,
        message: 'Unavailable',
      });
    },
  );
  it('formats backend validation errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          Response.json(
            { detail: [{ msg: 'Name required' }, { msg: 'Invalid URL' }] },
            { status: 422 },
          ),
        ),
    );
    await expect(request('/services')).rejects.toThrow(
      'Name required; Invalid URL',
    );
  });
  it('handles non-JSON errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('Bad gateway', { status: 502 })),
    );
    await expect(request('/services')).rejects.toThrow('Request failed (502)');
  });
  it('reports network failures', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new TypeError('Failed to fetch')),
    );
    await expect(request('/services')).rejects.toMatchObject({ status: 0 });
  });
  it('propagates cancellation to fetch', async () => {
    const controller = new AbortController();
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) =>
            init.signal?.addEventListener('abort', () =>
              reject(init.signal?.reason),
            ),
          ),
      ),
    );
    const pending = request('/services', { signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' });
  });
  it('times out and explains that monitoring may continue', async () => {
    vi.useFakeTimers();
    try {
      vi.stubGlobal(
        'fetch',
        vi.fn(
          (_url: string, init: RequestInit) =>
            new Promise((_resolve, reject) =>
              init.signal?.addEventListener('abort', () =>
                reject(init.signal?.reason),
              ),
            ),
        ),
      );
      const pending = expect(request('/checks', {}, 20)).rejects.toMatchObject({
        status: 408,
      });
      await vi.advanceTimersByTimeAsync(21);
      await pending;
    } finally {
      vi.useRealTimers();
    }
  });
  it('encodes filters and skips absent values', () => {
    expect(
      search({ name: 'a b', offset: 0, missing: undefined, empty: '' }),
    ).toBe('?name=a+b&offset=0');
  });
  it('exposes an identifiable error type', () => {
    expect(new ApiError(409, 'busy')).toBeInstanceOf(Error);
  });
});
