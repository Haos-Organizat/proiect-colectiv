import type {
  EventCategory,
  EventDetail,
  EventPeriod,
  EventScanSummary,
  EventSummary,
  Order,
  OrganizerEvent,
  OrganizerStats,
  Ticket,
  TicketScanResult,
  User,
  UserRole,
} from '@/types/api';
import { request, USE_MOCKS } from './client';
import {
  flaskAuth,
  flaskEvents,
  flaskFavorites,
  flaskNotifications,
  flaskOrders,
  type RegisterInput,
  type RegisterResult,
  type ResendVerificationResult,
  type VerifyEmailResult,
} from './flask';

/*
 * Every backend call the frontend makes. docs/api-contract.md describes each one.
 *
 * Endpoints the Flask app already implements go through the adapters in ./flask.ts
 * when VITE_USE_MOCKS is off. The rest use the contract shapes: the mock answers them
 * in mock mode, and the real server answers 404 ("not available yet") until it has them.
 */

const mockAuth = {
  me: () => request<User>('/auth/me'),
  login: (body: { email: string; password: string }) =>
    request<User>('/auth/login', { method: 'POST', body }),
  register: ({ firstName, lastName, email, password, role }: RegisterInput & { role: UserRole }) =>
    request<User & { requiresEmailVerification?: boolean; emailSent?: boolean }>('/auth/register', {
      method: 'POST',
      body: { name: `${firstName} ${lastName}`, email, password, university: null, role },
    }).then((res): RegisterResult => ({
      user: res,
      requiresEmailVerification: Boolean(res.requiresEmailVerification),
      emailSent: res.emailSent ?? true,
    })),
  verifyEmail: (token: string) =>
    request<VerifyEmailResult>('/auth/verify-email', { method: 'POST', body: { token } }),
  resendVerification: (email: string) =>
    request<ResendVerificationResult>('/auth/resend-verification', {
      method: 'POST',
      body: { email },
    }),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
};

export const authApi = USE_MOCKS ? mockAuth : flaskAuth;

export const eventsApi = {
  list: (params: { category?: EventCategory; period?: EventPeriod; q?: string } = {}) => {
    if (!USE_MOCKS) {
      return flaskEvents.list(params);
    }
    const search = new URLSearchParams();
    if (params.category) search.set('category', params.category);
    if (params.period && params.period !== 'any') search.set('period', params.period);
    if (params.q) search.set('q', params.q);
    const qs = search.toString();
    return request<EventSummary[]>(`/events${qs ? `?${qs}` : ''}`);
  },
  get: (slug: string) => request<EventDetail>(`/events/${encodeURIComponent(slug)}`),
};

export const ordersApi = {
  create: (body: { eventId: string; quantity: number }) =>
    USE_MOCKS ? request<Order>('/orders', { method: 'POST', body }) : flaskOrders.create(body),
};

export const ticketsApi = {
  mine: () => request<Ticket[]>('/me/tickets'),
  get: (id: string) => request<Ticket>(`/me/tickets/${encodeURIComponent(id)}`),
  /** KAN-49 (#35): cancel the registration; the seat frees up and the ticket stops being valid. */
  cancel: (id: string) =>
    request<Ticket>(`/me/tickets/${encodeURIComponent(id)}/renuntare`, { method: 'POST' }),
};

export const favoritesApi = {
  list: () => (USE_MOCKS ? request<EventSummary[]>('/me/favorites') : flaskFavorites.list()),
  add: (eventId: string) =>
    USE_MOCKS
      ? request<unknown>(`/me/favorites/${encodeURIComponent(eventId)}`, { method: 'POST' }).then(
          () => undefined,
        )
      : flaskFavorites.add(eventId),
  remove: (eventId: string) =>
    USE_MOCKS
      ? request<unknown>(`/me/favorites/${encodeURIComponent(eventId)}`, { method: 'DELETE' }).then(
          () => undefined,
        )
      : flaskFavorites.remove(eventId),
};

export interface EventPayload {
  title: string;
  category: EventCategory;
  description: string;
  startsAt: string;
  endsAt: string;
  venue: string;
  city: string;
  imageUrl: string;
  price: { amount: number; currency: 'RON' };
  capacity: number;
  maxPerOrder: number;
  status: 'draft' | 'published';
}

export interface Participant {
  ticketId: string;
  code: string;
  status: string;
  purchasedAt: string;
  firstName?: string;
  lastName?: string;
  holderName: string;
  email: string;
}

export const organizerApi = {
  events: () => request<OrganizerEvent[]>('/organizer/events'),
  event: (id: string) => request<OrganizerEvent>(`/organizer/events/${encodeURIComponent(id)}`),
  createEvent: (body: EventPayload): Promise<{ id: string }> =>
    USE_MOCKS
      ? request<OrganizerEvent>('/organizer/events', { method: 'POST', body })
      : flaskEvents.create(body),
  updateEvent: (id: string, body: Partial<EventPayload> | { status: 'cancelled' }) =>
    request<OrganizerEvent>(`/organizer/events/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body,
    }),
  cancelEvent: (id: string): Promise<void> =>
    USE_MOCKS
      ? request<OrganizerEvent>(`/organizer/events/${encodeURIComponent(id)}`, {
          method: 'PATCH',
          body: { status: 'cancelled' },
        }).then(() => undefined)
      : flaskEvents.cancel(id),

  uploadImage: (file: File, previousUrl?: string) => {
    const form = new FormData();
    form.append('file', file);
    if (previousUrl) form.append('previousUrl', previousUrl);
    return request<{ url: string }>('/organizer/uploads', { method: 'POST', body: form });
  },
  participants: (id: string, q?: string) => {
    const query = q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : '';
    return request<Participant[]>(
      `/organizer/events/${encodeURIComponent(id)}/participants${query}`,
    );
  },
  /** KAN-60 (#42): event info and live checked-in counters for door scanning. */
  scanSummary: (id: string) =>
    request<EventScanSummary>(`/organizer/events/${encodeURIComponent(id)}/scan`),
  /** KAN-60 (#42): atomically validate and check in a ticket by QR code or manual code. */
  scanTicket: (id: string, code: string) =>
    request<TicketScanResult>(`/organizer/events/${encodeURIComponent(id)}/scan`, {
      method: 'POST',
      body: { code },
    }),
  /** KAN-63 (#45): attendance for the organizer's events (all events for an admin). */
  stats: () => request<OrganizerStats>('/organizer/statistici'),
};

export const notificationsApi = {
  list: () => flaskNotifications.list(),
  markRead: (id: string) => flaskNotifications.markRead(id),
  markAllRead: () => flaskNotifications.markAllRead(),
};
