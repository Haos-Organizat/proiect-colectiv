import type {
  ApiErrorBody,
  EventDetail,
  EventSummary,
  Order,
  OrganizerEvent,
  Ticket,
  User,
  EventStatus,
} from '@/types/api';
import { ApiError } from '../client';
import type { EventPayload } from '../endpoints';
import { MOCK_PASSWORD, seedEvents, seedUsers } from './data';

/*
 * In-browser fake backend for VITE_USE_MOCKS=true. It follows docs/api-contract.md:
 * same paths, same response shapes, same error codes. State survives reloads via
 * localStorage; clear "uc-mock-db" (or call window.ucResetMocks()) to start over.
 */

interface Db {
  users: (User & { password: string })[];
  sessionUserId: string | null;
  events: OrganizerEvent[];
  tickets: (Ticket & { ownerId: string; scannedAt?: string | null })[];
  favorites: { userId: string; eventId: string; createdAt: string }[];
  notifications: {
    id: string;
    userId: string;
    type: string;
    message: string;
    link: string;
    isRead: boolean;
    createdAt: string;
  }[];
}

const STORAGE_KEY = 'uc-mock-db';
/** Fake network delay. Set localStorage "uc-mock-latency" (ms) to test loading states. */
function latency() {
  try {
    const custom = Number(localStorage.getItem('uc-mock-latency'));
    if (Number.isFinite(custom) && custom > 0) return custom;
  } catch {
    // Storage blocked: use the default.
  }
  return 350;
}

function freshDb(): Db {
  return {
    users: seedUsers.map((u) => ({ ...u, password: MOCK_PASSWORD })),
    sessionUserId: null,
    events: structuredClone(seedEvents),
    tickets: [],
    favorites: [],
    notifications: [],
  };
}

function load(): Db {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<Db>;
      return {
        ...freshDb(),
        ...parsed,
        favorites: Array.isArray(parsed.favorites) ? parsed.favorites : [],
        notifications: Array.isArray(parsed.notifications) ? parsed.notifications : [],
      };
    }
  } catch {
    // Storage blocked or corrupt: fall back to fresh seed data.
  }
  return freshDb();
}

let db = load();

function save() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(db));
  } catch {
    // Mock state then only lives in memory for this tab.
  }
}

declare global {
  interface Window {
    ucResetMocks?: () => void;
  }
}
window.ucResetMocks = () => {
  db = freshDb();
  save();
  location.reload();
};

function fail(
  status: number,
  code: string,
  message: string,
  fields?: Record<string, string>,
): never {
  const error: ApiErrorBody['error'] = { code, message, fields };
  throw new ApiError(status, error);
}

function currentUser() {
  const user = db.users.find((u) => u.id === db.sessionUserId);
  if (!user) fail(401, 'unauthenticated', 'Log in to continue.');
  return user;
}

function publicUser(record: User & { password: string }): User {
  const user: Partial<typeof record> = { ...record };
  delete user.password;
  return user as User;
}

function publicTicket(record: Ticket & { ownerId: string }): Ticket {
  const ticket: Partial<typeof record> = { ...record };
  delete ticket.ownerId;
  return ticket as Ticket;
}

function summary(e: OrganizerEvent): EventSummary {
  const { id, slug, title, category, startsAt, endsAt, venue, city, imageUrl, price, ticketsLeft } =
    e;
  return { id, slug, title, category, startsAt, endsAt, venue, city, imageUrl, price, ticketsLeft };
}

function detail(e: OrganizerEvent): EventDetail & { status: EventStatus } {
  return {
    ...summary(e),
    description: e.description,
    organizer: e.organizer,
    capacity: e.capacity,
    maxPerOrder: e.maxPerOrder,
    status: e.status,
  };
}

function slugify(title: string) {
  const base = title
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/(^-|-$)/g, '');
  let slug = base;
  for (let n = 2; db.events.some((e) => e.slug === slug); n++) slug = `${base}-${n}`;
  return slug;
}

function randomCode(length: number) {
  const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  return Array.from(
    crypto.getRandomValues(new Uint8Array(length)),
    (b) => alphabet[b % alphabet.length],
  ).join('');
}

function readFile(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

const BUCHAREST_DATE_FMT = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Europe/Bucharest',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

function bucharestDayParts(date: Date): { year: number; month: number; day: number } {
  const [year, month, day] = BUCHAREST_DATE_FMT.format(date).split('-').map(Number);
  return { year, month, day };
}

function matchesPeriod(startsAt: string, period: string | null, now = new Date()): boolean {
  const normalized = (period ?? '').trim().toLowerCase();
  if (
    !normalized ||
    normalized === 'any' ||
    normalized === 'all' ||
    normalized === 'oricand' ||
    normalized === 'oricând'
  ) {
    return true;
  }

  const eventDate = new Date(startsAt);
  if (Number.isNaN(eventDate.getTime())) return false;

  const ev = bucharestDayParts(eventDate);
  const ref = bucharestDayParts(now);

  if (normalized === 'today' || normalized === 'azi') {
    return ev.year === ref.year && ev.month === ref.month && ev.day === ref.day;
  }

  if (
    normalized === 'week' ||
    normalized === 'this_week' ||
    normalized === 'saptamana_asta' ||
    normalized === 'săptămâna_asta' ||
    normalized === 'saptamana asta' ||
    normalized === 'săptămâna asta'
  ) {
    const evUtc = Date.UTC(ev.year, ev.month - 1, ev.day);
    const refUtc = Date.UTC(ref.year, ref.month - 1, ref.day);
    // Monday = 0, Sunday = 6
    const refWeekday = (new Date(refUtc).getUTCDay() + 6) % 7;
    const weekStart = refUtc - refWeekday * 86_400_000;
    const weekEnd = weekStart + 6 * 86_400_000;
    return evUtc >= weekStart && evUtc <= weekEnd;
  }

  if (
    normalized === 'month' ||
    normalized === 'this_month' ||
    normalized === 'luna_asta' ||
    normalized === 'luna asta'
  ) {
    return ev.year === ref.year && ev.month === ref.month;
  }

  return false;
}

type Handler = (ctx: { params: string[]; query: URLSearchParams; body: unknown }) => unknown;

const routes: [string, RegExp, Handler][] = [
  // Auth
  ['GET', /^\/auth\/me$/, () => publicUser(currentUser())],
  [
    'POST',
    /^\/auth\/login$/,
    ({ body }) => {
      const { email, password } = body as { email: string; password: string };
      const user = db.users.find((u) => u.email.toLowerCase() === email.toLowerCase());
      if (!user || user.password !== password) {
        fail(401, 'invalid_credentials', 'Email or password is incorrect.');
      }
      db.sessionUserId = user.id;
      return publicUser(user);
    },
  ],
  [
    'POST',
    /^\/auth\/register$/,
    ({ body }) => {
      const input = body as Omit<User, 'id'> & { password: string };
      if (db.users.some((u) => u.email.toLowerCase() === input.email.toLowerCase())) {
        fail(409, 'email_taken', 'An account with this email already exists.', {
          email: 'An account with this email already exists.',
        });
      }
      const user = { ...input, id: `u_${randomCode(8)}` };
      db.users.push(user);
      db.sessionUserId = user.id;
      return {
        ...publicUser(user),
        requiresEmailVerification: false,
        emailSent: true,
      };
    },
  ],
  [
    'POST',
    /^\/auth\/verify-email$/,
    () => {
      const user = currentUser();
      return { user: publicUser(user), message: 'Email confirmed. Welcome!' };
    },
  ],
  [
    'POST',
    /^\/auth\/resend-verification$/,
    () => ({
      message: 'We sent you a confirmation email. Check your inbox.',
      emailSent: true,
    }),
  ],
  [
    'POST',
    /^\/auth\/logout$/,
    () => {
      db.sessionUserId = null;
      return undefined;
    },
  ],

  // Public events
  [
    'GET',
    /^\/events$/,
    ({ query }) => {
      const category = query.get('category');
      const period = query.get('period') ?? query.get('perioada');
      const q = query.get('q')?.toLowerCase();
      return db.events
        .filter((e) => e.status === 'published' && new Date(e.endsAt) > new Date())
        .filter((e) => !category || e.category === category)
        .filter((e) => matchesPeriod(e.startsAt, period))
        .filter((e) => !q || `${e.title} ${e.venue} ${e.city}`.toLowerCase().includes(q))
        .sort((a, b) => a.startsAt.localeCompare(b.startsAt))
        .map(summary);
    },
  ],
  [
    'GET',
    /^\/events\/([^/]+)$/,
    ({ params }) => {
      const event = db.events.find(
        (e) => (e.slug === params[0] && e.status === 'published') || e.status === 'cancelled',
      );
      if (!event) fail(404, 'not_found', 'This event does not exist or was removed.');
      return detail(event);
    },
  ],

  // Orders and tickets
  [
    'POST',
    /^\/orders$/,
    ({ body }) => {
      const user = currentUser();
      const { eventId, quantity } = body as { eventId: string; quantity: number };
      const event = db.events.find((e) => e.id === eventId && e.status === 'published');
      if (!event) fail(404, 'not_found', 'This event does not exist or was removed.');
      if (event.organizer.id === user.id) {
        fail(403, 'organizer_cannot_register', 'Ești organizatorul acestui eveniment.');
      }
      if (event.ticketsLeft === 0) fail(409, 'sold_out', 'This event is sold out.');
      if (quantity > event.ticketsLeft) {
        fail(409, 'not_enough_tickets', `Only ${event.ticketsLeft} tickets are left.`, {
          quantity: `Only ${event.ticketsLeft} tickets are left.`,
        });
      }
      if (quantity < 1 || quantity > event.maxPerOrder) {
        fail(422, 'validation_error', 'Check the quantity.', {
          quantity: `You can buy between 1 and ${event.maxPerOrder} tickets.`,
        });
      }
      const purchasedAt = new Date().toISOString();
      const tickets = Array.from({ length: quantity }, () => {
        const code = `UC-${randomCode(4)}-${randomCode(4)}`;
        return {
          id: `t_${randomCode(10)}`,
          code,
          qrPayload: `uc1.${event.id}.${code}.${randomCode(16)}`,
          status: 'valid' as const,
          holderName: user.name,
          purchasedAt,
          ownerId: user.id,
          event: {
            id: event.id,
            slug: event.slug,
            title: event.title,
            startsAt: event.startsAt,
            venue: event.venue,
            city: event.city,
            imageUrl: event.imageUrl,
          },
        };
      });
      event.ticketsLeft -= quantity;
      event.ticketsSold += quantity;
      event.revenue = {
        ...event.revenue,
        amount: event.revenue.amount + event.price.amount * quantity,
      };
      db.tickets.push(...tickets);
      const order: Order = {
        id: `o_${randomCode(10)}`,
        eventId,
        quantity,
        total: { amount: event.price.amount * quantity, currency: event.price.currency },
        tickets: tickets.map(publicTicket),
        emailedTo: user.email,
      };
      return order;
    },
  ],
  [
    'GET',
    /^\/me\/tickets$/,
    () => {
      const user = currentUser();
      return db.tickets
        .filter((t) => t.ownerId === user.id)
        .map(publicTicket)
        .map((t) => ({
          ...t,
          event: { ...t.event, status: db.events.find((e) => e.id === t.event.id)?.status },
        }))
        .sort((a, b) => a.event.startsAt.localeCompare(b.event.startsAt));
    },
  ],
  [
    'GET',
    /^\/me\/tickets\/([^/]+)$/,
    ({ params }) => {
      const user = currentUser();
      const ticket = db.tickets.find((t) => t.id === params[0] && t.ownerId === user.id);
      if (!ticket) fail(404, 'not_found', 'Ticket not found.');
      return publicTicket(ticket);
    },
  ],
  [
    'POST',
    /^\/me\/tickets\/([^/]+)\/renuntare$/,
    ({ params }) => {
      // Same rules as renunta_la_inscriere in the database (KAN-49, #35).
      const user = currentUser();
      const ticket = db.tickets.find((t) => t.id === params[0] && t.ownerId === user.id);
      if (!ticket) fail(404, 'not_found', 'Biletul nu a fost găsit.');
      if (ticket.status === 'used') {
        fail(409, 'conflict', 'Biletul a fost deja folosit la intrare, nu mai poți renunța.');
      }
      if (ticket.status === 'cancelled') {
        fail(409, 'conflict', 'Ai renunțat deja la această înscriere.');
      }
      if (new Date(ticket.event.startsAt) <= new Date()) {
        fail(409, 'conflict', 'Nu poți renunța la un eveniment care a început sau s-a terminat.');
      }
      ticket.status = 'cancelled';
      const event = db.events.find((e) => e.id === ticket.event.id);
      if (event) {
        event.ticketsLeft += 1;
        event.ticketsSold -= 1;
      }
      return publicTicket(ticket);
    },
  ],

  // Favorites
  [
    'GET',
    /^\/me\/favorites$/,
    () => {
      const user = currentUser();
      const byId = new Map(db.events.map((e) => [e.id, e]));
      return db.favorites
        .filter((f) => f.userId === user.id)
        .toSorted((a, b) => b.createdAt.localeCompare(a.createdAt))
        .map((f) => byId.get(f.eventId))
        .filter((e): e is OrganizerEvent => Boolean(e))
        .map((e) => ({ ...summary(e), status: e.status }));
    },
  ],
  [
    'POST',
    /^\/me\/favorites\/([^/]+)$/,
    ({ params }) => {
      const user = currentUser();
      const event = db.events.find((e) => e.id === params[0]);
      if (!event) fail(404, 'not_found', 'Event not found.');
      if (db.favorites.some((f) => f.userId === user.id && f.eventId === event.id)) {
        fail(409, 'already_favorite', 'This event is already saved to favorites.');
      }
      db.favorites.push({
        userId: user.id,
        eventId: event.id,
        createdAt: new Date().toISOString(),
      });
      return { eventId: event.id, isFavorite: true };
    },
  ],
  [
    'DELETE',
    /^\/me\/favorites\/([^/]+)$/,
    ({ params }) => {
      const user = currentUser();
      const index = db.favorites.findIndex((f) => f.userId === user.id && f.eventId === params[0]);
      if (index === -1) fail(404, 'not_found', 'Favorite not found.');
      db.favorites.splice(index, 1);
      return { eventId: params[0], isFavorite: false };
    },
  ],

  // Notifications (KAN-72 / #54)
  [
    'GET',
    /^\/notificari$/,
    () => {
      const user = currentUser();
      const mine = db.notifications
        .filter((n) => n.userId === user.id)
        .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
      return {
        notificari: mine.map((n) => ({
          id: n.id,
          tip: n.type,
          mesaj: n.message,
          link: n.link,
          citita: n.isRead,
          created_at: n.createdAt,
        })),
        necitite: mine.filter((n) => !n.isRead).length,
      };
    },
  ],
  [
    'PATCH',
    /^\/notificari\/([^/]+)\/citita$/,
    ({ params }) => {
      const user = currentUser();
      const found = db.notifications.find((n) => n.id === params[0] && n.userId === user.id);
      if (!found) fail(404, 'not_found', 'Notification not found.');
      found.isRead = true;
      return {
        id: found.id,
        tip: found.type,
        mesaj: found.message,
        link: found.link,
        citita: found.isRead,
        created_at: found.createdAt,
      };
    },
  ],
  [
    'POST',
    /^\/notificari\/citeste-toate$/,
    () => {
      const user = currentUser();
      let updated = 0;
      db.notifications.forEach((n) => {
        if (n.userId === user.id && !n.isRead) {
          n.isRead = true;
          updated += 1;
        }
      });
      return { actualizate: updated, necitite: 0 };
    },
  ],

  // Organizer
  [
    'GET',
    /^\/organizer\/statistici$/,
    () => {
      // Seed events have no door scans, so "present" is 0 until a ticket is marked used.
      const user = requireOrganizer();
      const now = new Date();
      const events = db.events
        .filter(
          (e) => (user.role === 'admin' || e.organizer.id === user.id) && e.status !== 'cancelled',
        )
        .sort((a, b) => a.startsAt.localeCompare(b.startsAt))
        .map((e) => {
          const hasTakenPlace = new Date(e.startsAt) <= now;
          const present = hasTakenPlace
            ? db.tickets.filter((t) => t.event.id === e.id && t.status === 'used').length
            : 0;
          return {
            id: e.id,
            title: e.title,
            startsAt: e.startsAt,
            capacity: e.capacity,
            registered: e.ticketsSold,
            present,
            hasTakenPlace,
            attendanceRate: hasTakenPlace && e.ticketsSold > 0 ? present / e.ticketsSold : null,
          };
        });
      const rates = events.flatMap((e) => (e.attendanceRate === null ? [] : [e.attendanceRate]));
      return {
        totals: {
          events: events.length,
          registered: events.reduce((n, e) => n + e.registered, 0),
          present: events.reduce((n, e) => n + e.present, 0),
          averageAttendanceRate: rates.length
            ? rates.reduce((a, b) => a + b, 0) / rates.length
            : null,
        },
        events,
      };
    },
  ],
  [
    'GET',
    /^\/organizer\/events$/,
    () => {
      const user = requireOrganizer();
      return db.events
        .filter((e) => e.organizer.id === user.id)
        .sort((a, b) => a.startsAt.localeCompare(b.startsAt));
    },
  ],
  ['GET', /^\/organizer\/events\/([^/]+)$/, ({ params }) => ownEvent(params[0])],
  [
    'GET',
    /^\/organizer\/events\/([^/]+)\/scan$/,
    ({ params }) => {
      const event = ownEvent(params[0]);
      const eventTickets = db.tickets.filter(
        (t) => t.event.id === event.id && t.status !== 'cancelled',
      );
      const checkedIn = eventTickets.filter((t) => t.status === 'used').length;
      return {
        event: {
          id: event.id,
          title: event.title,
          startsAt: event.startsAt,
          venue: [event.venue, event.city].filter(Boolean).join(', '),
          status: event.status,
        },
        checkedIn,
        totalRegistered: eventTickets.length,
      };
    },
  ],
  [
    'POST',
    /^\/organizer\/events\/([^/]+)\/scan$/,
    ({ params, body }) => {
      const event = ownEvent(params[0]);
      if (event.status === 'cancelled') {
        fail(409, 'event_cancelled', 'This event has been cancelled. Ticket scanning is disabled.');
      }
      const input = body as { code?: string; qrPayload?: string };
      const rawCode = (input.code ?? input.qrPayload ?? '').trim();
      if (!rawCode) {
        fail(422, 'validation_error', 'Enter a ticket code.', { code: 'Enter a ticket code.' });
      }
      const normalized = rawCode.toUpperCase();
      const counts = () => {
        const eventTickets = db.tickets.filter(
          (t) => t.event.id === event.id && t.status !== 'cancelled',
        );
        return {
          checkedIn: eventTickets.filter((t) => t.status === 'used').length,
          totalRegistered: eventTickets.length,
        };
      };

      const ticket = db.tickets.find(
        (t) => t.code.toUpperCase() === normalized || t.qrPayload.toUpperCase() === normalized,
      );
      if (!ticket) {
        return {
          outcome: 'invalid',
          code: normalized,
          holderName: '',
          scannedAt: null,
          ...counts(),
        };
      }
      if (ticket.event.id !== event.id) {
        return {
          outcome: 'wrong_event',
          code: ticket.code,
          holderName: '',
          scannedAt: null,
          ...counts(),
        };
      }
      if (ticket.status === 'used') {
        return {
          outcome: 'already_used',
          code: ticket.code,
          holderName: ticket.holderName,
          scannedAt: ticket.scannedAt ?? null,
          ...counts(),
        };
      }
      if (ticket.status !== 'valid') {
        return {
          outcome: 'cancelled',
          code: ticket.code,
          holderName: ticket.holderName,
          scannedAt: null,
          ...counts(),
        };
      }
      ticket.status = 'used';
      ticket.scannedAt = new Date().toISOString();
      return {
        outcome: 'valid',
        code: ticket.code,
        holderName: ticket.holderName,
        scannedAt: ticket.scannedAt,
        ...counts(),
      };
    },
  ],
  [
    'POST',
    /^\/organizer\/events$/,
    ({ body }) => {
      const user = requireOrganizer();
      const input = body as EventPayload;
      const event: OrganizerEvent = {
        ...input,
        // The photo is optional; fall back to a neutral campus shot.
        imageUrl: input.imageUrl || '/mock/events/hero.webp',
        id: `e_${randomCode(8)}`,
        slug: slugify(input.title),
        organizer: { id: user.id, name: user.name },
        ticketsLeft: input.capacity,
        ticketsSold: 0,
        revenue: { amount: 0, currency: 'RON' },
      };
      db.events.push(event);
      return event;
    },
  ],
  [
    'PATCH',
    /^\/organizer\/events\/([^/]+)$/,
    ({ params, body }) => {
      const event = ownEvent(params[0]);
      const input = body as Partial<EventPayload> | { status: 'cancelled' };
      if ('status' in input && input.status === 'cancelled') {
        if (event.status === 'cancelled') {
          fail(409, 'already_cancelled', 'This event is already cancelled.');
        }
        if (new Date(event.startsAt) <= new Date()) {
          fail(409, 'event_past', 'An event that already took place cannot be cancelled.');
        }
      }
      Object.assign(event, input);
      if ('capacity' in input && typeof input.capacity === 'number') {
        if (input.capacity < event.ticketsSold) {
          fail(422, 'validation_error', 'Capacity is below tickets already sold.', {
            capacity: `At least ${event.ticketsSold} tickets are already sold.`,
          });
        }
        event.ticketsLeft = input.capacity - event.ticketsSold;
      }
      return event;
    },
  ],
  [
    'POST',
    /^\/organizer\/uploads$/,
    async ({ body }) => {
      requireOrganizer();
      const file = (body as FormData).get('file');
      if (!(file instanceof File))
        fail(422, 'validation_error', 'Choose an image.', { file: 'Choose an image.' });
      if (file.size > 5 * 1024 * 1024) {
        fail(413, 'file_too_large', 'Images must be under 5 MB.', {
          file: 'Images must be under 5 MB.',
        });
      }
      return { url: await readFile(file) };
    },
  ],
];

function requireOrganizer() {
  const user = currentUser();
  if (user.role !== 'organizer') fail(403, 'forbidden', 'Only organizer accounts can do this.');
  return user;
}

function ownEvent(id: string) {
  const user = requireOrganizer();
  const event = db.events.find((e) => e.id === id && e.organizer.id === user.id);
  if (!event) fail(404, 'not_found', 'Event not found.');
  return event;
}

export async function mockRequest<T>(method: string, fullPath: string, body: unknown): Promise<T> {
  await new Promise((r) => setTimeout(r, latency()));
  const [path, qs = ''] = fullPath.split('?');
  for (const [m, pattern, handler] of routes) {
    const match = m === method ? pattern.exec(path) : null;
    if (!match) continue;
    const result = await handler({
      params: match.slice(1).map(decodeURIComponent),
      query: new URLSearchParams(qs),
      body,
    });
    save();
    // Return copies so callers can never mutate the mock database by accident.
    return (result === undefined ? undefined : structuredClone(result)) as T;
  }
  fail(404, 'not_found', `Mock has no route for ${method} ${path}.`);
}
