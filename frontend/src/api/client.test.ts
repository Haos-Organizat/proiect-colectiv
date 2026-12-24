import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

type ClientModule = typeof import('./client');
type ApiErr = InstanceType<ClientModule['ApiError']>;

/** Awaits a request that must fail and returns the ApiError. */
async function failure(call: Promise<unknown>): Promise<ApiErr> {
  return (await call.catch((e: unknown) => e)) as ApiErr;
}

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

/** Loads client.ts with the real (non-mock) transport and a stubbed fetch. */
async function loadClient(fetchMock: ReturnType<typeof vi.fn>): Promise<ClientModule> {
  vi.stubEnv('VITE_USE_MOCKS', 'false');
  vi.stubGlobal('fetch', fetchMock);
  vi.resetModules();
  return import('./client');
}

beforeEach(() => {
  vi.unstubAllEnvs();
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe('request', () => {
  it('calls a relative /api path with the session cookie and JSON body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { ok: true }));
    const { request } = await loadClient(fetchMock);

    const data = await request('/auth/login', { method: 'POST', body: { email: 'a@b.ro' } });

    expect(data).toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/auth/login');
    expect(init.method).toBe('POST');
    expect(init.credentials).toBe('same-origin');
    expect(init.body).toBe(JSON.stringify({ email: 'a@b.ro' }));
  });

  it('returns undefined for 204 responses', async () => {
    const { request } = await loadClient(
      vi.fn().mockResolvedValue(new Response(null, { status: 204 })),
    );

    await expect(request('/auth/logout', { method: 'POST' })).resolves.toBeUndefined();
  });

  it('maps { errors: {...} } to field errors with a validation code', async () => {
    const { request, ApiError } = await loadClient(
      vi.fn().mockResolvedValue(jsonResponse(400, { errors: { email: 'Email invalid' } })),
    );

    const err = await failure(request('/auth/register', { method: 'POST', body: {} }));

    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(400);
    expect(err.code).toBe('validation_error');
    expect(err.fields).toEqual({ email: 'Email invalid' });
  });

  it('maps { error: "message" } to a plain message', async () => {
    const { request } = await loadClient(
      vi.fn().mockResolvedValue(jsonResponse(403, { error: 'Acces interzis' })),
    );

    const err = await failure(request('/admin/utilizatori'));

    expect(err.status).toBe(403);
    expect(err.code).toBe('forbidden');
    expect(err.message).toBe('Acces interzis');
  });

  it('keeps the documented { error: { code, message, fields } } shape', async () => {
    const { request } = await loadClient(
      vi
        .fn()
        .mockResolvedValue(
          jsonResponse(409, { error: { code: 'sold_out', message: 'Nu mai sunt locuri.' } }),
        ),
    );

    const err = await failure(request('/orders', { method: 'POST', body: {} }));

    expect(err.code).toBe('sold_out');
    expect(err.message).toBe('Nu mai sunt locuri.');
  });

  it('turns an HTML 404 into a friendly "not available" error', async () => {
    const { request } = await loadClient(
      vi.fn().mockResolvedValue(new Response('<html>404</html>', { status: 404 })),
    );

    const err = await failure(request('/nope'));

    expect(err.status).toBe(404);
    expect(err.code).toBe('not_available');
  });

  it('announces every 401 so the app can drop the session', async () => {
    const { request, UNAUTHORIZED_EVENT } = await loadClient(
      vi.fn().mockResolvedValue(jsonResponse(401, { error: 'Neautentificat' })),
    );
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);

    await request('/auth/me').catch(() => undefined);
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);

    expect(listener).toHaveBeenCalledOnce();
  });

  it('renames error fields with withFieldNames', async () => {
    const { ApiError } = await loadClient(vi.fn());
    const err = new ApiError(400, {
      code: 'validation_error',
      message: 'x',
      fields: { first_name: 'Obligatoriu' },
    });

    expect(err.withFieldNames({ first_name: 'firstName' }).fields).toEqual({
      firstName: 'Obligatoriu',
    });
  });
});
