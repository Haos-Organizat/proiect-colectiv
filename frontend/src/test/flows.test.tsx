import { render, screen, waitFor } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

/*
 * Fluxurile principale, cap-coadă prin interfață, peste backend-ul simulat (src/api/mock):
 * autentificare, înscriere la eveniment, „Biletele mele" și protejarea paginilor după rol.
 * Aplicația se importă din nou pentru fiecare test (stare curată a router-ului și a mock-ului).
 */

const STUDENT = { email: 'student@uniconnect.test', password: 'student123' };
const ORGANIZER = { email: 'organizer@uniconnect.test', password: 'student123' };

async function openApp(path: string) {
  window.history.pushState({}, '', path);
  vi.resetModules();
  const { default: App } = await import('@/App');
  return render(<App />);
}

async function logIn(user: UserEvent, creds: { email: string; password: string }) {
  await user.type(await screen.findByLabelText(/^email/i), creds.email);
  await user.type(screen.getByLabelText(/^password/i), creds.password);
  await user.click(screen.getByRole('button', { name: /^log in$/i }));
}

beforeAll(async () => {
  // Prima încărcare a paginilor lazy e lentă (transformare Vite); o facem o singură dată.
  await Promise.all([
    import('@/App'),
    import('@/pages/AuthPages'),
    import('@/pages/TicketsPage'),
    import('@/pages/EventDetailPage'),
  ]);
}, 90000);

beforeEach(() => {
  window.scrollTo = () => undefined;
});

describe('autentificare', () => {
  it('logs in with valid credentials and lands on My tickets', async () => {
    const user = userEvent.setup();
    await openApp('/login');

    await logIn(user, STUDENT);

    expect(await screen.findByRole('heading', { name: /my tickets/i })).toBeInTheDocument();
  });

  it('shows an error and stays on the login page for a wrong password', async () => {
    const user = userEvent.setup();
    await openApp('/login');

    await logIn(user, { email: STUDENT.email, password: 'gresita123' });

    expect(await screen.findByText(/email or password is incorrect/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe('/login');
  });

  it('validates the form before calling the server', async () => {
    const user = userEvent.setup();
    await openApp('/login');

    await user.click(await screen.findByRole('button', { name: /^log in$/i }));

    expect(await screen.findByText(/enter your email/i)).toBeInTheDocument();
    expect(screen.getByText(/enter your password/i)).toBeInTheDocument();
  });

  it('logs out and drops access to account pages', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user, STUDENT);
    await screen.findByRole('heading', { name: /my tickets/i });

    await user.click(screen.getAllByRole('button', { name: /log out/i })[0]);

    await waitFor(() => expect(screen.queryByRole('heading', { name: /my tickets/i })).toBeNull());
    expect(window.location.pathname).not.toBe('/account/tickets');
  });
});

describe('protejarea paginilor', () => {
  it.each(['/account/tickets', '/favorites', '/profile', '/organizer', '/admin'])(
    'redirects an anonymous visitor from %s to the login page',
    async (path) => {
      await openApp(path);

      await waitFor(() => expect(window.location.pathname).toBe('/login'));
      expect(await screen.findByRole('heading', { name: /welcome back/i })).toBeInTheDocument();
    },
  );

  it('returns the user to the page they asked for after logging in', async () => {
    const user = userEvent.setup();
    await openApp('/favorites');
    await screen.findByRole('heading', { name: /welcome back/i });

    await logIn(user, STUDENT);

    await waitFor(() => expect(window.location.pathname).toBe('/favorites'));
  });

  it('blocks a student from the organizer area', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user, STUDENT);
    await screen.findByRole('heading', { name: /my tickets/i });

    window.history.pushState({}, '', '/organizer');
    window.dispatchEvent(new PopStateEvent('popstate'));

    expect(await screen.findByRole('heading', { name: /organizer accounts only/i })).toBeVisible();
  });

  it('lets an organizer into the organizer area', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user, ORGANIZER);
    await screen.findByRole('heading', { level: 1 });

    window.history.pushState({}, '', '/organizer');
    window.dispatchEvent(new PopStateEvent('popstate'));

    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: /organizer accounts only/i })).toBeNull(),
    );
    expect(window.location.pathname).toBe('/organizer');
  });
});

describe('evenimente', () => {
  it('lists events and filters them with the search box', async () => {
    const user = userEvent.setup();
    await openApp('/events');
    expect(await screen.findByText('Campus Sound Night')).toBeInTheDocument();
    expect(screen.getByText('Hack the Campus 24h')).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText(/search by name or venue/i), 'Hack{Enter}');

    await waitFor(() => expect(screen.queryByText('Campus Sound Night')).toBeNull(), {
      timeout: 4000,
    });
    expect(screen.getByText('Hack the Campus 24h')).toBeInTheDocument();
  });

  it('shows a visitor the log-in prompt instead of the registration form', async () => {
    await openApp('/events/campus-sound-night');

    expect(await screen.findByRole('heading', { name: 'Campus Sound Night' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /log in to register/i })).toBeInTheDocument();
  });

  it('shows a friendly page for an event that does not exist', async () => {
    await openApp('/events/nu-exista');

    expect(await screen.findByText('404')).toBeInTheDocument();
  });

  it('registers for an event, then lists the ticket in My tickets', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user, STUDENT);
    await screen.findByRole('heading', { name: /my tickets/i });

    window.history.pushState({}, '', '/events/campus-sound-night');
    window.dispatchEvent(new PopStateEvent('popstate'));
    await screen.findByRole('heading', { name: 'Campus Sound Night' });
    await user.click(await screen.findByRole('button', { name: /^(register|pay)/i }));

    expect(
      (await screen.findAllByText(/your spot .* confirmed|deja înscris/i)).length,
    ).toBeGreaterThan(0);

    await user.click(screen.getByRole('link', { name: /view ticket/i }));
    expect((await screen.findAllByText('Campus Sound Night')).length).toBeGreaterThan(0);
    expect(screen.queryByText(/no tickets yet|nothing here yet/i)).toBeNull();
  });
});

describe('pagini lipsă', () => {
  it('shows the 404 page for an unknown route', async () => {
    await openApp('/ruta-inexistenta');

    expect(await screen.findByRole('heading', { name: /nothing on this stage/i })).toBeVisible();
  });
});
