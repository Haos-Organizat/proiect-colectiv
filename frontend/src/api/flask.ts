import type {
  AppNotification,
  EventCategory,
  EventPeriod,
  EventSummary,
  NotificationsResponse,
  Order,
  User,
} from '@/types/api';
import { ApiError, request } from './client';

/*
 * Adapters for the endpoints the Flask backend implements today. Its JSON uses
 * snake_case and Romanian names; these functions translate to and from the frontend
 * types so pages never see the difference. docs/api-contract.md, section 3, lists the
 * exact request and response shapes.
 */

interface FlaskUser {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  birth_date: string | null;
  phone: string | null;
  role: 'participant' | 'organizator' | 'admin';
  status: 'activ' | 'inactiv';
}

function toUser(u: FlaskUser): User {
  return {
    id: String(u.id),
    name: `${u.first_name} ${u.last_name}`.trim(),
    email: u.email,
    role: u.role === 'admin' ? 'admin' : u.role === 'organizator' ? 'organizer' : 'student',
    university: null,
  };
}

/** Re-throws API errors with the backend's field names mapped to the form's. */
function mapFieldErrors(names: Record<string, string>) {
  return (err: unknown): never => {
    throw err instanceof ApiError ? err.withFieldNames(names) : err;
  };
}

export interface RegisterInput {
  firstName: string;
  lastName: string;
  email: string;
  password: string;
  confirmPassword: string;
}

interface FlaskRegisterResponse extends FlaskUser {
  requires_email_verification?: boolean;
  email_sent?: boolean;
  message?: string;
}

export interface RegisterResult {
  user: User;
  requiresEmailVerification: boolean;
  emailSent: boolean;
  message?: string;
}

export interface VerifyEmailResult {
  user: User;
  message: string;
}

export interface ResendVerificationResult {
  message: string;
  emailSent: boolean;
}

export const flaskAuth = {
  me: () => request<FlaskUser>('/auth/me').then(toUser),

  login: (body: { email: string; password: string }) =>
    request<FlaskUser>('/auth/login', { method: 'POST', body }).then(toUser),

  // /api/auth/register creates an unverified account and sends a confirmation link (KAN-75 / #57).
  register: (input: RegisterInput): Promise<RegisterResult> =>
    request<FlaskRegisterResponse>('/auth/register', {
      method: 'POST',
      body: {
        first_name: input.firstName,
        last_name: input.lastName,
        email: input.email,
        password: input.password,
        confirm_password: input.confirmPassword,
      },
    })
      .then((res) => ({
        user: toUser(res),
        requiresEmailVerification: res.requires_email_verification ?? true,
        emailSent: res.email_sent ?? false,
        message: res.message,
      }))
      .catch(
        mapFieldErrors({
          first_name: 'firstName',
          last_name: 'lastName',
          confirm_password: 'confirmPassword',
        }),
      ),

  verifyEmail: (token: string): Promise<VerifyEmailResult> =>
    request<{ user: FlaskUser; message: string }>('/auth/verify-email', {
      method: 'POST',
      body: { token },
    }).then((res) => ({ user: toUser(res.user), message: res.message })),

  resendVerification: (email: string): Promise<ResendVerificationResult> =>
    request<{ message: string; email_sent: boolean }>('/auth/resend-verification', {
      method: 'POST',
      body: { email },
    }).then((res) => ({ message: res.message, emailSent: res.email_sent })),

  logout: () => request<unknown>('/auth/logout', { method: 'POST' }).then(() => undefined),
};

/** Frontend category -> value accepted by the backend validator (CATEGORII_PRINCIPALE). */
const CATEGORY_TO_FLASK: Record<EventCategory, string> = {
  sport: 'sport',
  tech: 'IT',
  culture: 'cultură',
  party: 'petreceri',
  volunteering: 'voluntariat',
  education: 'educație',
  other: 'altele',
};

const FLASK_TO_CATEGORY: Record<string, EventCategory> = {
  sport: 'sport',
  it: 'tech',
  tehnologie: 'tech',
  tech: 'tech',
  cultura: 'culture',
  cultură: 'culture',
  cultural: 'culture',
  culture: 'culture',
  arta: 'culture',
  artă: 'culture',
  petrecere: 'party',
  petreceri: 'party',
  party: 'party',
  voluntariat: 'volunteering',
  volunteering: 'volunteering',
  educatie: 'education',
  educație: 'education',
  education: 'education',
  academic: 'education',
  academice: 'education',
  conferinta: 'education',
  conferință: 'education',
  altele: 'other',
  other: 'other',
  social: 'other',
  sociale: 'other',
  muzica: 'other',
  muzică: 'other',
  concert: 'other',
  cariera: 'other',
  carieră: 'other',
  career: 'other',
  workshop: 'other',
};

interface FlaskEventItem {
  id: number | string;
  slug?: string;
  title?: string;
  titlu?: string;
  category?: string;
  categorie?: string;
  startsAt?: string;
  data_ora?: string;
  endsAt?: string;
  venue?: string;
  loc?: string;
  city?: string;
  imageUrl?: string;
  poza?: string | null;
  price?: { amount: number; currency: 'RON' };
  capacity?: number;
  numar_locuri?: number;
  locuri?: number;
  ticketsLeft?: number;
  locuri_ramase?: number;
  status?: string;
}

function toEventStatus(raw?: string): EventSummary['status'] {
  const normalized = (raw ?? '').trim().toLowerCase();
  if (normalized === 'anulat' || normalized === 'cancelled') return 'cancelled';
  if (normalized === 'draft') return 'draft';
  if (normalized === 'activ' || normalized === 'published') return 'published';
  return undefined;
}

function toEventSummary(raw: FlaskEventItem): EventSummary {
  const id = String(raw.id);
  const startsAt = raw.startsAt ?? raw.data_ora ?? new Date().toISOString();
  const rawCat = (raw.category ?? raw.categorie ?? '').trim().toLowerCase();
  const capacity = raw.capacity ?? raw.numar_locuri ?? raw.locuri ?? 0;
  const ticketsLeft = raw.ticketsLeft ?? raw.locuri_ramase ?? capacity;
  const status = toEventStatus(raw.status);
  return {
    id,
    slug: raw.slug ?? id,
    title: raw.title ?? raw.titlu ?? '',
    category: FLASK_TO_CATEGORY[rawCat] ?? 'other',
    startsAt,
    endsAt: raw.endsAt ?? startsAt,
    venue: raw.venue ?? raw.loc ?? '',
    city: raw.city ?? '',
    imageUrl: raw.imageUrl || raw.poza || '/mock/events/hero.webp',
    price: raw.price ?? { amount: 0, currency: 'RON' },
    ticketsLeft: Math.max(0, ticketsLeft),
    ...(status ? { status } : {}),
  };
}

export interface CreateEventInput {
  title: string;
  category: EventCategory;
  description: string;
  startsAt: string;
  venue: string;
  city: string;
  capacity: number;
  imageUrl: string;
  price?: { amount: number; currency: 'RON' };
  /** "draft" saves the event without publishing it (KAN-71). */
  status?: 'draft' | 'published';
}

export const flaskEvents = {
  list: (params: { category?: EventCategory; period?: EventPeriod; q?: string } = {}) => {
    const search = new URLSearchParams();
    if (params.category) search.set('category', params.category);
    if (params.period && params.period !== 'any') search.set('period', params.period);
    if (params.q) search.set('q', params.q);
    const qs = search.toString();
    return request<FlaskEventItem[]>(`/events${qs ? `?${qs}` : ''}`).then((items) =>
      items.map(toEventSummary),
    );
  },

  /** POST /api/evenimente. Price, end time and per-order limit are not stored yet. */
  create: (input: CreateEventInput) =>
    request<{ id: number }>('/evenimente', {
      method: 'POST',
      body: {
        titlu: input.title,
        descriere: input.description,
        categorie: CATEGORY_TO_FLASK[input.category],
        data_ora: input.startsAt,
        loc: `${input.venue}, ${input.city}`,
        numar_locuri: input.capacity,
        pret: input.price ? input.price.amount / 100 : 0,
        ...(input.imageUrl && !input.imageUrl.startsWith('data:') ? { poza: input.imageUrl } : {}),
        ...(input.status ? { status: input.status } : {}),
      },
    })
      .then((ev) => ({ id: String(ev.id) }))
      .catch(
        mapFieldErrors({
          titlu: 'title',
          descriere: 'description',
          categorie: 'category',
          data_ora: 'date',
          loc: 'venue',
          numar_locuri: 'capacity',
          locuri: 'capacity',
          pret: 'price',
        }),
      ),
  /** POST /api/evenimente/<id>/anulare. 403 unless creator or admin; 409 if past or already cancelled. */
  cancel: (id: string) =>
    request<unknown>(`/evenimente/${encodeURIComponent(id)}/anulare`, { method: 'POST' }).then(
      () => undefined,
    ),
};

export const flaskFavorites = {
  list: () => request<FlaskEventItem[]>('/me/favorites').then((items) => items.map(toEventSummary)),

  add: (eventId: string) =>
    request<unknown>(`/me/favorites/${encodeURIComponent(eventId)}`, { method: 'POST' }).then(
      () => undefined,
    ),

  remove: (eventId: string) =>
    request<unknown>(`/me/favorites/${encodeURIComponent(eventId)}`, { method: 'DELETE' }).then(
      () => undefined,
    ),
};

export type OrganizerRequestStatus = 'in_asteptare' | 'aprobata' | 'respinsa';

interface FlaskOrganizerRequest {
  id: number;
  organization_name: string;
  message: string | null;
  status: OrganizerRequestStatus;
  rejection_reason: string | null;
  created_at: string | null;
}

export interface OrganizerRequest {
  id: string;
  organizationName: string;
  message: string | null;
  status: OrganizerRequestStatus;
  rejectionReason: string | null;
  createdAt: string | null;
}

function toOrganizerRequest(r: FlaskOrganizerRequest): OrganizerRequest {
  return {
    id: String(r.id),
    organizationName: r.organization_name,
    message: r.message,
    status: r.status,
    rejectionReason: r.rejection_reason ?? null,
    createdAt: r.created_at,
  };
}

export const flaskOrganizerRequests = {
  mine: () =>
    request<{ cerere: FlaskOrganizerRequest | null }>('/cereri-organizator/mea').then((r) =>
      r.cerere ? toOrganizerRequest(r.cerere) : null,
    ),

  create: (input: { organizationName: string; message: string }) =>
    request<FlaskOrganizerRequest>('/cereri-organizator', {
      method: 'POST',
      body: { organization_name: input.organizationName, message: input.message },
    })
      .then(toOrganizerRequest)
      .catch(mapFieldErrors({ organization_name: 'organizationName' })),
};

interface FlaskAdminOrganizerRequest extends FlaskOrganizerRequest {
  user_name: string;
  user_email: string | null;
}

export interface AdminOrganizerRequest extends OrganizerRequest {
  userName: string;
  userEmail: string | null;
}

export const flaskAdminRequests = {
  list: (status: OrganizerRequestStatus) =>
    request<FlaskAdminOrganizerRequest[]>(
      `/admin/cereri-organizator?status=${encodeURIComponent(status)}`,
    ).then((rows) =>
      rows.map((r): AdminOrganizerRequest => ({
        ...toOrganizerRequest(r),
        userName: r.user_name,
        userEmail: r.user_email,
      })),
    ),

  pendingCount: () =>
    request<{ in_asteptare: number }>('/admin/cereri-organizator/numar').then(
      (r) => r.in_asteptare,
    ),

  approve: (id: string) =>
    request<FlaskOrganizerRequest>(`/admin/cereri-organizator/${id}/aproba`, {
      method: 'POST',
    }).then(toOrganizerRequest),

  reject: (id: string, reason: string) =>
    request<FlaskOrganizerRequest>(`/admin/cereri-organizator/${id}/respinge`, {
      method: 'POST',
      body: { motiv: reason },
    })
      .then(toOrganizerRequest)
      .catch(mapFieldErrors({ motiv: 'reason' })),
};

export type AdminUserRole = 'participant' | 'organizator' | 'admin';
export type AdminUserStatus = 'activ' | 'inactiv';

interface FlaskAdminUser {
  id: number;
  first_name: string;
  last_name: string;
  email: string;
  role: AdminUserRole;
  status: AdminUserStatus;
  created_at: string | null;
}

export interface AdminUser {
  id: string;
  name: string;
  email: string;
  role: AdminUserRole;
  status: AdminUserStatus;
  createdAt: string | null;
}

function toAdminUser(u: FlaskAdminUser): AdminUser {
  return {
    id: String(u.id),
    name: `${u.first_name} ${u.last_name}`.trim(),
    email: u.email,
    role: u.role,
    status: u.status,
    createdAt: u.created_at,
  };
}

export const flaskAdminUsers = {
  list: (search: string, role: AdminUserRole | '') => {
    const params = new URLSearchParams();
    if (search.trim()) params.set('cauta', search.trim());
    if (role) params.set('rol', role);
    const query = params.toString();
    return request<FlaskAdminUser[]>(`/admin/utilizatori${query ? `?${query}` : ''}`).then((rows) =>
      rows.map(toAdminUser),
    );
  },

  setStatus: (id: string, status: AdminUserStatus) =>
    request<FlaskAdminUser>(`/admin/utilizatori/${id}/status`, {
      method: 'PATCH',
      body: { status },
    }).then(toAdminUser),
};

interface FlaskBilet {
  id: number;
  cod: string;
  status: string;
  data_inscriere: string;
  titular: string;
  email: string;
  email_trimis?: boolean;
  eveniment: { id: number; titlu: string; data_ora: string; loc: string; poza: string | null };
}

function toOrder(b: FlaskBilet): Order {
  const eventId = String(b.eveniment.id);
  return {
    id: String(b.id),
    eventId,
    quantity: 1,
    total: { amount: 0, currency: 'RON' },
    emailedTo: b.email_trimis === false ? '' : b.email,
    tickets: [
      {
        id: String(b.id),
        code: b.cod,
        // No signed QR payload on the Flask side yet; the code is what check-in reads.
        qrPayload: b.cod,
        status: b.status === 'activa' ? 'valid' : 'cancelled',
        holderName: b.titular,
        purchasedAt: b.data_inscriere,
        event: {
          id: eventId,
          slug: eventId,
          title: b.eveniment.titlu,
          startsAt: b.eveniment.data_ora,
          venue: b.eveniment.loc,
          city: '',
          imageUrl: b.eveniment.poza ?? '/mock/events/hero.webp',
        },
      },
    ],
  };
}

export const flaskOrders = {
  /**
   * POST /api/evenimente/<id>/inscriere: one free ticket per user and event.
   * 401 if logged out, 404 if the event is missing, 409 if cancelled, past, sold out
   * or already registered.
   */
  create: ({ eventId }: { eventId: string; quantity: number }) =>
    request<FlaskBilet>(`/evenimente/${encodeURIComponent(eventId)}/inscriere`, {
      method: 'POST',
    }).then(toOrder),
};

interface FlaskNotification {
  id: number | string;
  tip?: string;
  type?: string;
  mesaj?: string;
  message?: string;
  link?: string;
  citita?: boolean;
  isRead?: boolean;
  created_at?: string;
  createdAt?: string;
}

interface FlaskNotificationsResponse {
  notificari?: FlaskNotification[];
  items?: FlaskNotification[];
  necitite?: number;
  unreadCount?: number;
}

function toNotification(n: FlaskNotification): AppNotification {
  return {
    id: String(n.id),
    type: n.tip ?? n.type ?? '',
    message: n.mesaj ?? n.message ?? '',
    link: n.link ?? '/',
    isRead: Boolean(n.citita ?? n.isRead ?? false),
    createdAt: n.created_at ?? n.createdAt ?? '',
  };
}

export const flaskNotifications = {
  list: () =>
    request<FlaskNotificationsResponse>('/notificari').then((res): NotificationsResponse => {
      const rows = res.notificari ?? res.items ?? [];
      const items = rows.map(toNotification);
      const unreadCount = res.necitite ?? res.unreadCount ?? items.filter((i) => !i.isRead).length;
      return { items, unreadCount };
    }),

  markRead: (id: string) =>
    request<FlaskNotification>(`/notificari/${encodeURIComponent(id)}/citita`, {
      method: 'PATCH',
    }).then(toNotification),

  markAllRead: () =>
    request<{ actualizate?: number; necitite?: number }>('/notificari/citeste-toate', {
      method: 'POST',
    }).then(() => undefined),
};
