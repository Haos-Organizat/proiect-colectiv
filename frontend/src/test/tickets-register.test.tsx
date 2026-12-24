import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

/*
 * Crearea contului și „Biletele mele": biletul cu QR și cod, renunțarea la înscriere și starea
 * goală. Rulează peste backend-ul simulat din src/api/mock, ca flows.test.tsx.
 */

const STUDENT = { email: 'student@uniconnect.test', password: 'student123' };

async function openApp(path: string) {
  window.history.pushState({}, '', path);
  vi.resetModules();
  const { default: App } = await import('@/App');
  return render(<App />);
}

function goTo(path: string) {
  window.history.pushState({}, '', path);
  window.dispatchEvent(new PopStateEvent('popstate'));
}

async function logIn(user: UserEvent) {
  await user.type(await screen.findByLabelText(/^email/i), STUDENT.email);
  await user.type(screen.getByLabelText(/^password/i), STUDENT.password);
  await user.click(screen.getByRole('button', { name: /^log in$/i }));
  await screen.findByRole('heading', { name: /my tickets/i });
}

async function registerForCampusSoundNight(user: UserEvent) {
  goTo('/events/campus-sound-night');
  await screen.findByRole('heading', { name: 'Campus Sound Night' });
  await user.click(await screen.findByRole('button', { name: /^(register|pay)/i }));
  await screen.findAllByText(/your spot .* confirmed|deja înscris/i);
  goTo('/account/tickets');
  await screen.findByRole('heading', { name: /my tickets/i });
}

async function fillRegisterForm(
  user: UserEvent,
  values: Partial<Record<'first' | 'last' | 'email' | 'password' | 'repeat', string>> = {},
) {
  const v = {
    first: 'Ana',
    last: 'Popescu',
    email: 'ana.noua@ubbcluj.ro',
    password: 'Parola123',
    repeat: 'Parola123',
    ...values,
  };
  await user.type(await screen.findByLabelText(/^first name/i), v.first);
  await user.type(screen.getByLabelText(/^last name/i), v.last);
  await user.type(screen.getByLabelText(/^email/i), v.email);
  await user.type(screen.getByLabelText(/^password$/i), v.password);
  await user.type(screen.getByLabelText(/^repeat password/i), v.repeat);
}

beforeAll(async () => {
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

describe('crearea contului', () => {
  it('creates an account, logs the new user in and leaves the register page', async () => {
    const user = userEvent.setup();
    await openApp('/register');

    await fillRegisterForm(user);
    await user.click(screen.getByRole('checkbox', { name: /i accept the/i }));
    await user.click(screen.getByRole('button', { name: /^create account$/i }));

    await waitFor(() => expect(window.location.pathname).toBe('/events'));
    expect(await screen.findByRole('heading', { name: /what's on/i })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /log out/i }).length).toBeGreaterThan(0);
  });

  it('shows every missing field when the form is submitted empty', async () => {
    const user = userEvent.setup();
    await openApp('/register');

    await user.click(await screen.findByRole('button', { name: /^create account$/i }));

    expect(await screen.findByText(/enter your first name/i)).toBeInTheDocument();
    expect(screen.getByText(/enter your last name/i)).toBeInTheDocument();
    expect(screen.getByText(/enter your email/i)).toBeInTheDocument();
    expect(screen.getByText(/accept the terms/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe('/register');
  });

  it('rejects a weak password and a mismatched confirmation', async () => {
    const user = userEvent.setup();
    await openApp('/register');

    await fillRegisterForm(user, { password: 'scurta', repeat: 'altceva' });
    await user.click(screen.getByRole('checkbox', { name: /i accept the/i }));
    await user.click(screen.getByRole('button', { name: /^create account$/i }));

    expect(await screen.findByText(/use at least 8 characters/i)).toBeInTheDocument();
    expect(screen.getByText(/passwords do not match/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe('/register');
  });

  it('tells the user when the email already has an account', async () => {
    const user = userEvent.setup();
    await openApp('/register');

    await fillRegisterForm(user, { email: STUDENT.email });
    await user.click(screen.getByRole('checkbox', { name: /i accept the/i }));
    await user.click(screen.getByRole('button', { name: /^create account$/i }));

    expect(await screen.findByText(/account with this email already exists/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe('/register');
  });
});

describe('biletele mele', () => {
  it('starts empty for a user without registrations', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user);

    expect(await screen.findByText(/shows up here, with its qr code/i)).toBeInTheDocument();
  });

  it('lists the ticket after registering and opens it with a QR code and a unique code', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user);
    await registerForCampusSoundNight(user);

    await user.click(
      await screen.findByRole('button', { name: /vezi biletul pentru campus sound night/i }),
    );

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByTitle(/qr code for ticket/i)).toBeInTheDocument();
    expect(within(dialog).getByText('Campus Sound Night')).toBeInTheDocument();
    const code = /ticket (\S+)$/.exec(
      within(dialog).getByTitle(/qr code for ticket/i).textContent ?? '',
    )?.[1];
    expect(code).toBeTruthy();
    expect(within(dialog).getByText(code!)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /închide biletul/i }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('cancels the registration after confirmation and marks the ticket as cancelled', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user);
    await registerForCampusSoundNight(user);
    await user.click(
      await screen.findByRole('button', { name: /vezi biletul pentru campus sound night/i }),
    );
    const dialog = await screen.findByRole('dialog');

    await user.click(within(dialog).getByRole('button', { name: /renunță la înscriere/i }));
    expect(within(dialog).getByText(/renunți la înscriere\?/i)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: /da, renunț/i }));

    expect(await screen.findByText(/ai renunțat la înscrierea la/i)).toBeInTheDocument();
    expect((await screen.findAllByText(/înscriere anulată/i)).length).toBeGreaterThan(0);
  });

  it('keeps the ticket when the user backs out of the cancellation', async () => {
    const user = userEvent.setup();
    await openApp('/login');
    await logIn(user);
    await registerForCampusSoundNight(user);
    await user.click(
      await screen.findByRole('button', { name: /vezi biletul pentru campus sound night/i }),
    );
    const dialog = await screen.findByRole('dialog');

    await user.click(within(dialog).getByRole('button', { name: /renunță la înscriere/i }));
    await user.click(within(dialog).getByRole('button', { name: /nu, păstrez biletul/i }));

    expect(screen.queryByText(/ai renunțat la înscrierea la/i)).toBeNull();
    expect(
      within(dialog).getByRole('button', { name: /renunță la înscriere/i }),
    ).toBeInTheDocument();
  });
});
