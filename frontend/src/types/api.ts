/*
 * Shapes exchanged with the backend. docs/api-contract.md documents every endpoint
 * that returns or accepts these; keep the two in sync.
 *
 * Conventions: ids are strings, dates are ISO 8601 with timezone offset,
 * money is an integer in minor units (bani) plus an ISO 4217 currency code.
 */

export type UserRole = 'student' | 'organizer' | 'admin';

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  university: string | null;
}

export const EVENT_CATEGORIES = [
  'sport',
  'tech',
  'culture',
  'party',
  'volunteering',
  'education',
  'other',
] as const;

export type EventCategory = (typeof EVENT_CATEGORIES)[number];

export const EVENT_PERIODS = ['today', 'week', 'month', 'any'] as const;

export type EventPeriod = (typeof EVENT_PERIODS)[number];

export interface Money {
  /** Integer in minor units: 4500 means 45.00. */
  amount: number;
  currency: 'RON';
}

export interface EventSummary {
  id: string;
  slug: string;
  title: string;
  category: EventCategory;
  startsAt: string;
  endsAt: string;
  venue: string;
  city: string;
  imageUrl: string;
  price: Money;
  /** Seats still available. 0 means sold out. */
  ticketsLeft: number;
  status?: EventStatus;
}

export interface EventDetail extends EventSummary {
  description: string;
  organizer: { id: string; name: string };
  capacity: number;
  /** Max tickets one user can buy in a single order. */
  maxPerOrder: number;
}

export type TicketStatus = 'valid' | 'used' | 'cancelled';

export interface Ticket {
  id: string;
  /** Human readable code, shown under the QR for manual check-in. */
  code: string;
  /** Opaque, signed string the QR encodes. The door scanner sends it back to the API. */
  qrPayload: string;
  status: TicketStatus;
  holderName: string;
  purchasedAt: string;
  event: Pick<
    EventSummary,
    'id' | 'slug' | 'title' | 'startsAt' | 'venue' | 'city' | 'imageUrl'
  > & {
    /** "cancelled" when the organizer cancelled the event. */
    status?: EventStatus;
  };
}

export interface Order {
  id: string;
  eventId: string;
  quantity: number;
  total: Money;
  tickets: Ticket[];
  /** Address the tickets were emailed to. */
  emailedTo: string;
}

export type EventStatus = 'draft' | 'published' | 'cancelled';

export interface OrganizerEvent extends EventDetail {
  status: EventStatus;
  ticketsSold: number;
  revenue: Money;
}

export interface ApiErrorBody {
  error: {
    /** Stable machine code, e.g. "invalid_credentials", "sold_out". */
    code: string;
    message: string;
    /** Per-field messages for 422 validation errors, keyed by request field name. */
    fields?: Record<string, string>;
  };
}

/** One event in GET /api/organizer/statistici (KAN-63, #45). */
export interface EventAttendance {
  id: string;
  title: string;
  startsAt: string;
  capacity: number;
  /** Valid or used tickets; cancelled registrations are not counted. */
  registered: number;
  /** Tickets scanned at the door. Always 0 before the event takes place. */
  present: number;
  hasTakenPlace: boolean;
  /** present / registered (0 to 1), or null for upcoming events and events without registrations. */
  attendanceRate: number | null;
}

/** Attendance statistics for an organizer's events (an admin gets every organizer's). */
export interface OrganizerStats {
  totals: {
    events: number;
    registered: number;
    present: number;
    /** Mean of the per-event rates, or null when no event has a rate yet. */
    averageAttendanceRate: number | null;
  };
  events: EventAttendance[];
}

export type TicketScanOutcome = 'valid' | 'already_used' | 'cancelled' | 'wrong_event' | 'invalid';

/** GET /api/organizer/events/:id/scan (KAN-60, #42). */
export interface EventScanSummary {
  event: {
    id: string;
    title: string;
    startsAt: string;
    venue: string;
    status: EventStatus;
  };
  checkedIn: number;
  totalRegistered: number;
}

/** POST /api/organizer/events/:id/scan (KAN-60, #42). */
export interface TicketScanResult {
  outcome: TicketScanOutcome;
  code: string;
  holderName: string;
  scannedAt: string | null;
  checkedIn: number;
  totalRegistered: number;
}

export type NotificationType =
  | 'cerere_noua'
  | 'cerere_aprobata'
  | 'cerere_respinsa'
  | 'eveniment_modificat'
  | 'eveniment_anulat'
  | string;

/** One in-app notification returned by GET /api/notificari (KAN-72, #54). */
export interface AppNotification {
  id: string;
  type: NotificationType;
  message: string;
  link: string;
  isRead: boolean;
  createdAt: string;
}

export interface NotificationsResponse {
  items: AppNotification[];
  unreadCount: number;
}
