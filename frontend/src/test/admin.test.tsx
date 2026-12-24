import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import { AuthContext } from '@/hooks/useAuth';
import { AdminPage } from '@/pages/AdminPage';
import { AdminRequestsPage } from '@/pages/AdminRequestsPage';
import { AdminUsersPage } from '@/pages/AdminUsersPage';
import type { User } from '@/types/api';

/*
 * Panoul de administrare: cereri de organizator (listă, filtre, aprobare, respingere) și
 * utilizatori (listă, căutare, filtru, dezactivare, reactivare). Backend-ul simulat din
 * src/api/mock nu are rute de admin, deci aici `request` este înlocuit cu un backend în memorie
 * care răspunde exact ca Flask (aceleași rute și aceleași forme de răspuns).
 */

type Handler = (method: string, path: string, body: unknown) => unknown;
const backend = vi.hoisted(() => ({ handler: null as Handler | null }));

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>();
  return {
    ...actual,
    request: (path: string, opts: { method?: string; body?: unknown } = {}) =>
      Promise.resolve().then(() => backend.handler!(opts.method ?? 'GET', path, opts.body)),
  };
});

interface FakeRequest {
  id: number;
  organization_name: string;
  message: string | null;
  status: 'in_asteptare' | 'aprobata' | 'respinsa';
  rejection_reason: string | null;
  created_at: string;
  user_name: string;
  user_email: string;
}

interface FakeUser {
  id: number;
  first_name: string;
  last_name: string;
  email: string;
  role: 'participant' | 'organizator' | 'admin';
  status: 'activ' | 'inactiv';
  created_at: string;
}

const ADMIN = { id: '1', name: 'Admin Test', email: 'admin@ubbcluj.ro', role: 'admin' } as User;

let requests: FakeRequest[];
let users: FakeUser[];
let failStatusFor: number | null;

function resetData() {
  failStatusFor = null;
  requests = [
    {
      id: 1,
      organization_name: 'Liga Studenților',
      message: 'Organizăm hackathoane',
      status: 'in_asteptare',
      rejection_reason: null,
      created_at: '2026-12-01T10:00:00+00:00',
      user_name: 'Ana Popescu',
      user_email: 'ana@ubbcluj.ro',
    },
    {
      id: 2,
      organization_name: 'Clubul de Film',
      message: null,
      status: 'in_asteptare',
      rejection_reason: null,
      created_at: '2026-12-02T10:00:00+00:00',
      user_name: 'Ion Ionescu',
      user_email: 'ion@ubbcluj.ro',
    },
    {
      id: 3,
      organization_name: 'Echipa Veche',
      message: null,
      status: 'aprobata',
      rejection_reason: null,
      created_at: '2026-11-01T10:00:00+00:00',
      user_name: 'Maria Pop',
      user_email: 'maria@ubbcluj.ro',
    },
  ];
  users = [
    user(1, 'Admin', 'Test', 'admin@ubbcluj.ro', 'admin'),
    user(2, 'Oana', 'Organizator', 'org@ubbcluj.ro', 'organizator'),
    user(3, 'Ana', 'Popescu', 'ana@ubbcluj.ro', 'participant'),
    user(4, 'Vlad', 'Inactiv', 'vlad@ubbcluj.ro', 'participant', 'inactiv'),
  ];
}

function user(
  id: number,
  first_name: string,
  last_name: string,
  email: string,
  role: FakeUser['role'],
  status: FakeUser['status'] = 'activ',
): FakeUser {
  return { id, first_name, last_name, email, role, status, created_at: '2026-10-05T08:00:00Z' };
}

const conflict = () =>
  new ApiError(409, { code: 'conflict', message: 'Cererea a fost deja rezolvată.' });

const fakeFlask: Handler = (method, path, body) => {
  const url = new URL(path, 'http://test');
  const p = url.pathname;

  if (method === 'GET' && p === '/admin/cereri-organizator/numar') {
    return { in_asteptare: requests.filter((r) => r.status === 'in_asteptare').length };
  }
  if (method === 'GET' && p === '/admin/cereri-organizator') {
    const status = url.searchParams.get('status');
    return requests.filter((r) => r.status === status);
  }
  const action = /^\/admin\/cereri-organizator\/(\d+)\/(aproba|respinge)$/.exec(p);
  if (method === 'POST' && action) {
    const found = requests.find((r) => r.id === Number(action[1]));
    if (!found) throw new ApiError(404, { code: 'not_found', message: 'Cererea nu există.' });
    if (found.status !== 'in_asteptare') throw conflict();
    found.status = action[2] === 'aproba' ? 'aprobata' : 'respinsa';
    if (action[2] === 'respinge') {
      found.rejection_reason = (body as { motiv?: string }).motiv || null;
    }
    return found;
  }

  if (method === 'GET' && p === '/admin/utilizatori') {
    const text = (url.searchParams.get('cauta') ?? '').toLowerCase();
    const role = url.searchParams.get('rol');
    return users.filter(
      (u) =>
        (!role || u.role === role) &&
        (!text || `${u.first_name} ${u.last_name} ${u.email}`.toLowerCase().includes(text)),
    );
  }
  const statusRoute = /^\/admin\/utilizatori\/(\d+)\/status$/.exec(p);
  if (method === 'PATCH' && statusRoute) {
    const id = Number(statusRoute[1]);
    if (id === failStatusFor) {
      throw new ApiError(500, {
        code: 'unknown_error',
        message: 'A apărut o eroare, încearcă din nou.',
      });
    }
    const found = users.find((u) => u.id === id)!;
    found.status = (body as { status: FakeUser['status'] }).status;
    return found;
  }
  throw new Error(`Rută necunoscută în backend-ul de test: ${method} ${path}`);
};

function renderAdmin(route: string) {
  return render(
    <AuthContext value={{ user: ADMIN, setUser: () => undefined, logout: async () => undefined }}>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/admin" element={<AdminPage />} />
          <Route path="/admin/cereri" element={<AdminRequestsPage />} />
          <Route path="/admin/utilizatori" element={<AdminUsersPage />} />
        </Routes>
      </MemoryRouter>
    </AuthContext>,
  );
}

const rowOf = async (text: string) => (await screen.findByText(text)).closest('tr') as HTMLElement;

beforeEach(() => {
  resetData();
  backend.handler = fakeFlask;
});

describe('panoul de administrare', () => {
  it('shows both sections and how many organizer requests are pending', async () => {
    renderAdmin('/admin');

    expect(await screen.findByRole('heading', { name: /panoul de administrare/i })).toBeVisible();
    expect(screen.getByRole('link', { name: /cereri de organizator/i })).toHaveAttribute(
      'href',
      '/admin/cereri',
    );
    expect(screen.getByRole('link', { name: /utilizatori/i })).toHaveAttribute(
      'href',
      '/admin/utilizatori',
    );
    expect(await screen.findByText(/2 cereri în așteptare/i)).toBeInTheDocument();
  });
});

describe('cereri de organizator', () => {
  it('lists the pending requests with applicant, email, organization and message', async () => {
    renderAdmin('/admin/cereri');

    const row = await rowOf('Liga Studenților');
    expect(within(row).getByText('Ana Popescu')).toBeInTheDocument();
    expect(within(row).getByText('ana@ubbcluj.ro')).toBeInTheDocument();
    expect(within(row).getByText('Organizăm hackathoane')).toBeInTheDocument();
    expect(screen.getByText('Clubul de Film')).toBeInTheDocument();
    expect(screen.queryByText('Echipa Veche')).toBeNull();
  });

  it('switches between pending, approved and rejected requests', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/cereri');
    await screen.findByText('Liga Studenților');

    await user.click(screen.getByRole('button', { name: 'Aprobate' }));
    expect(await screen.findByText('Echipa Veche')).toBeInTheDocument();
    expect(screen.queryByText('Liga Studenților')).toBeNull();

    await user.click(screen.getByRole('button', { name: 'Respinse' }));
    expect(await screen.findByText('Nu există cereri respinse.')).toBeInTheDocument();
  });

  it('approves a request after an explicit confirmation', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/cereri');
    const row = await rowOf('Liga Studenților');

    await user.click(within(row).getByRole('button', { name: /aprobă/i }));
    expect(within(row).getByText(/va deveni organizator/i)).toBeInTheDocument();
    expect(requests[0].status).toBe('in_asteptare');
    await user.click(within(row).getByRole('button', { name: /da, aprobă/i }));

    await waitFor(() => expect(screen.queryByText('Liga Studenților')).toBeNull());
    expect(requests[0].status).toBe('aprobata');
    expect(screen.getByText('Clubul de Film')).toBeInTheDocument();
  });

  it('can back out of an approval without changing anything', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/cereri');
    const row = await rowOf('Liga Studenților');

    await user.click(within(row).getByRole('button', { name: /aprobă/i }));
    await user.click(within(row).getByRole('button', { name: /renunță/i }));

    expect(within(row).getByRole('button', { name: /aprobă/i })).toBeInTheDocument();
    expect(requests[0].status).toBe('in_asteptare');
  });

  it('rejects a request with a reason that the admin then sees under "Respinse"', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/cereri');
    const row = await rowOf('Clubul de Film');

    await user.click(within(row).getByRole('button', { name: /respinge/i }));
    await user.type(within(row).getByLabelText(/motivul respingerii/i), 'Date incomplete');
    await user.click(within(row).getByRole('button', { name: /respinge cererea/i }));

    await waitFor(() => expect(screen.queryByText('Clubul de Film')).toBeNull());
    expect(requests[1]).toMatchObject({ status: 'respinsa', rejection_reason: 'Date incomplete' });

    await user.click(screen.getByRole('button', { name: 'Respinse' }));
    expect(await screen.findByText('Clubul de Film')).toBeInTheDocument();
    expect(screen.getByText(/motiv: date incomplete/i)).toBeInTheDocument();
  });

  it('rejects without a reason, since the reason is optional', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/cereri');
    const row = await rowOf('Clubul de Film');

    await user.click(within(row).getByRole('button', { name: /respinge/i }));
    await user.click(within(row).getByRole('button', { name: /respinge cererea/i }));

    await waitFor(() => expect(requests[1].status).toBe('respinsa'));
    expect(requests[1].rejection_reason).toBeNull();
  });

  it('shows the server error when a request was already resolved by someone else', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/cereri');
    const row = await rowOf('Liga Studenților');
    requests[0].status = 'aprobata'; // altcineva a rezolvat-o între timp

    await user.click(within(row).getByRole('button', { name: /aprobă/i }));
    await user.click(within(row).getByRole('button', { name: /da, aprobă/i }));

    expect(await within(row).findByText(/cererea a fost deja rezolvată/i)).toBeInTheDocument();
  });

  it('shows an empty state when there is nothing to review', async () => {
    requests = [];
    renderAdmin('/admin/cereri');

    expect(await screen.findByText('Nu există cereri în așteptare.')).toBeInTheDocument();
  });

  it('shows an error state when the server fails', async () => {
    backend.handler = () => {
      throw new ApiError(500, { code: 'unknown_error', message: 'Serverul nu răspunde.' });
    };
    renderAdmin('/admin/cereri');

    expect(await screen.findByText(/serverul nu răspunde/i)).toBeInTheDocument();
  });
});

describe('lista de utilizatori', () => {
  it('lists every user with role and status, and marks the current admin', async () => {
    renderAdmin('/admin/utilizatori');

    const ana = await rowOf('Ana Popescu');
    expect(within(ana).getByText('ana@ubbcluj.ro')).toBeInTheDocument();
    expect(within(ana).getByText('Participant')).toBeInTheDocument();
    expect(within(ana).getByText('Activ')).toBeInTheDocument();
    expect(within(await rowOf('Vlad Inactiv')).getByText('Inactiv')).toBeInTheDocument();
    expect(within(await rowOf('Admin Test')).getByText('(tu)')).toBeInTheDocument();
  });

  it('offers no action for administrator accounts', async () => {
    renderAdmin('/admin/utilizatori');

    const row = await rowOf('Admin Test');
    expect(within(row).queryByRole('button')).toBeNull();
  });

  it('searches by name or email once the admin stops typing', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/utilizatori');
    await screen.findByText('Ana Popescu');

    await user.type(screen.getByLabelText(/caută după nume sau email/i), 'popescu');

    await waitFor(() => expect(screen.queryByText('Oana Organizator')).toBeNull(), {
      timeout: 4000,
    });
    expect(await screen.findByText('Ana Popescu')).toBeInTheDocument();
    expect(screen.queryByText('Oana Organizator')).toBeNull();

    await user.clear(screen.getByLabelText(/caută după nume sau email/i));
    await user.type(screen.getByLabelText(/caută după nume sau email/i), 'org@ubbcluj');
    expect(await screen.findByText('Oana Organizator')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('Ana Popescu')).toBeNull(), { timeout: 4000 });
  });

  it('filters by role', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/utilizatori');
    await screen.findByText('Ana Popescu');

    await user.click(screen.getByRole('button', { name: 'Organizatori' }));

    expect(await screen.findByText('Oana Organizator')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('Ana Popescu')).toBeNull(), { timeout: 4000 });
    expect(screen.getByRole('button', { name: 'Organizatori' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('shows nothing found for a search without results', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/utilizatori');
    await screen.findByText('Ana Popescu');

    await user.type(screen.getByLabelText(/caută după nume sau email/i), 'zzzz');

    await waitFor(() => expect(screen.queryByText('Ana Popescu')).toBeNull(), { timeout: 4000 });
  });

  it('deactivates an account after confirmation and then reactivates it', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/utilizatori');
    const row = await rowOf('Ana Popescu');

    await user.click(within(row).getByRole('button', { name: 'Dezactivează' }));
    expect(within(row).getByText(/nu se va mai putea loga/i)).toBeInTheDocument();
    expect(users[2].status).toBe('activ');
    await user.click(within(row).getByRole('button', { name: /da, dezactivează/i }));

    expect(await within(row).findByText('Inactiv')).toBeInTheDocument();
    expect(users[2].status).toBe('inactiv');

    await user.click(within(row).getByRole('button', { name: 'Reactivează' }));

    expect(await within(row).findByText('Activ')).toBeInTheDocument();
    expect(users[2].status).toBe('activ');
  });

  it('can back out of a deactivation', async () => {
    const user = userEvent.setup();
    renderAdmin('/admin/utilizatori');
    const row = await rowOf('Ana Popescu');

    await user.click(within(row).getByRole('button', { name: 'Dezactivează' }));
    await user.click(within(row).getByRole('button', { name: /renunță/i }));

    expect(within(row).getByRole('button', { name: 'Dezactivează' })).toBeInTheDocument();
    expect(users[2].status).toBe('activ');
  });

  it('shows the error and keeps the status when the server refuses the change', async () => {
    const user = userEvent.setup();
    failStatusFor = 3;
    renderAdmin('/admin/utilizatori');
    const row = await rowOf('Ana Popescu');

    await user.click(within(row).getByRole('button', { name: 'Dezactivează' }));
    await user.click(within(row).getByRole('button', { name: /da, dezactivează/i }));

    expect(await within(row).findByText(/a apărut o eroare/i)).toBeInTheDocument();
    expect(within(row).getByText('Activ')).toBeInTheDocument();
  });
});
