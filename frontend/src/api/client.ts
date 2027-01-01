export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(
  /\/$/,
  '',
);
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}
function errorDetail(body: unknown): string | undefined {
  if (typeof body !== 'object' || body === null || !('detail' in body))
    return undefined;
  const detail = body.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail))
    return detail
      .map((item: unknown) => {
        if (
          typeof item === 'object' &&
          item !== null &&
          'msg' in item &&
          typeof item.msg === 'string'
        )
          return item.msg;
        return 'Invalid input';
      })
      .join('; ');
}
async function send<T>(
  path: string,
  options: RequestInit = {},
  timeout = 30_000,
  decode: (response: Response) => Promise<T>,
): Promise<T> {
  const controller = new AbortController();
  const abort = () => controller.abort(options.signal?.reason);
  if (options.signal?.aborted) abort();
  options.signal?.addEventListener('abort', abort, { once: true });
  const timer = setTimeout(
    () =>
      controller.abort(new DOMException('Request timed out', 'TimeoutError')),
    timeout,
  );
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: controller.signal,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...options.headers,
      },
    });
    if (!response.ok) {
      const body: unknown = await response.json().catch(() => null);
      throw new ApiError(
        response.status,
        errorDetail(body) || `Request failed (${response.status})`,
      );
    }
    if (response.status === 204) return undefined as T;
    return await decode(response);
  } catch (error) {
    if (error instanceof ApiError || options.signal?.aborted) throw error;
    if (controller.signal.aborted)
      throw new ApiError(
        408,
        'Request timed out. A submitted monitoring run may still be running; check history before retrying.',
      );
    throw new ApiError(
      0,
      'Cannot reach the API. Check your connection and try again.',
    );
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener('abort', abort);
  }
}
export function request<T>(
  path: string,
  options: RequestInit = {},
  timeout = 30_000,
): Promise<T> {
  return send(
    path,
    options,
    timeout,
    (response) => response.json() as Promise<T>,
  );
}
export function requestBlob(
  path: string,
  options: RequestInit = {},
): Promise<Blob> {
  return send(path, options, 30_000, (response) => response.blob());
}
export function search(params: Record<string, string | number | undefined>) {
  const result = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') result.set(key, String(value));
  });
  return `?${result.toString()}`;
}
