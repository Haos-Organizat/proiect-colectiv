import {
  ArrowSquareOut,
  ChartBar,
  CheckCircle,
  PaperPlaneTilt,
  PencilSimple,
  Plus,
  Prohibit,
  QrCode,
  Users,
} from '@phosphor-icons/react';
import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { ApiError } from '@/api/client';
import { organizerApi } from '@/api/endpoints';
import { ErrorState, FormAlert } from '@/components/PageState';
import { Pagination } from '@/components/Pagination';
import { OrganizerRowSkeleton, SkeletonGroup } from '@/components/Skeletons';
import { Seo } from '@/components/Seo';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { useFetch } from '@/hooks/useFetch';
import { formatDateTime, formatPrice } from '@/lib/format';
import type { EventStatus, OrganizerEvent } from '@/types/api';

const PER_PAGE = 20;

const STATUS: Record<EventStatus, { label: string; variant: 'success' | 'muted' | 'outline' }> = {
  published: { label: 'Publicat', variant: 'success' },
  draft: { label: 'Ciornă', variant: 'outline' },
  cancelled: { label: 'Anulat', variant: 'muted' },
};

export function OrganizerDashboardPage() {
  const events = useFetch(() => organizerApi.events(), 'organizer-events');
  const saved = (useLocation().state as { saved?: string } | null)?.saved;
  const [upcomingPage, setUpcomingPage] = useState(1);
  const [pastPage, setPastPage] = useState(1);

  const totals = events.data?.reduce(
    (acc, e) => ({
      sold: acc.sold + e.ticketsSold,
      revenue: acc.revenue + e.revenue.amount,
      live: acc.live + (e.status === 'published' ? 1 : 0),
    }),
    { sold: 0, revenue: 0, live: 0 },
  );

  const now = new Date();
  const upcoming = events.data?.filter((e) => new Date(e.startsAt) >= now) ?? [];
  const past = events.data?.filter((e) => new Date(e.startsAt) < now) ?? [];

  const upcomingTotalPages = Math.max(1, Math.ceil(upcoming.length / PER_PAGE));
  const currentUpcomingPage = Math.min(upcomingPage, upcomingTotalPages);
  const paginatedUpcoming = upcoming.slice(
    (currentUpcomingPage - 1) * PER_PAGE,
    currentUpcomingPage * PER_PAGE,
  );

  const pastTotalPages = Math.max(1, Math.ceil(past.length / PER_PAGE));
  const currentPastPage = Math.min(pastPage, pastTotalPages);
  const paginatedPast = past.slice((currentPastPage - 1) * PER_PAGE, currentPastPage * PER_PAGE);

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-6">
        <div className="grid gap-4">
          <Seo title="Organizer dashboard" noindex />
          <p className="type-label text-primary-text">Organizer</p>
          <h1 className="type-h1">Your events.</h1>
        </div>
        {events.status === 'success' && events.data.length > 0 && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" asChild>
              <Link to="/organizer/statistici">
                <ChartBar /> Statistici
              </Link>
            </Button>
            <Button asChild>
              <Link to="/organizer/events/new">
                <Plus /> Create event
              </Link>
            </Button>
          </div>
        )}
      </div>

      {saved && (
        <p
          role="status"
          className="mb-8 flex items-center gap-2 rounded-[16px] border-[1.5px] border-success bg-card p-5 font-semibold motion-safe:animate-fade-in"
        >
          <CheckCircle weight="bold" aria-hidden className="size-5 shrink-0 text-success" />
          Saved "{saved}".
        </p>
      )}

      {totals && (
        <dl className="mb-10 grid grid-cols-3 border-y border-border">
          <Stat label="Published" value={String(totals.live)} />
          <Stat label="Tickets sold" value={totals.sold.toLocaleString('en-GB')} />
          <Stat
            label="Revenue"
            value={formatPrice({ amount: totals.revenue, currency: 'RON' }).replace(
              'Free',
              '0 RON',
            )}
          />
        </dl>
      )}

      {events.status === 'error' && <ErrorState error={events.error} onRetry={events.retry} />}
      {events.status === 'loading' && (
        <SkeletonGroup label="Loading your events" className="grid gap-3">
          <OrganizerRowSkeleton />
          <OrganizerRowSkeleton />
          <OrganizerRowSkeleton />
        </SkeletonGroup>
      )}
      {events.status === 'success' && events.data.length === 0 && (
        <div className="grid justify-items-start gap-4 rounded-[16px] border border-border bg-card p-6">
          <p className="type-h3">Nu ai creat încă niciun eveniment.</p>
          <p className="text-muted-foreground">
            Create your first event. You can save it as a draft and publish later.
          </p>
          <Button asChild>
            <Link to="/organizer/events/new">
              <Plus /> Create event
            </Link>
          </Button>
        </div>
      )}
      {events.status === 'success' && events.data.length > 0 && (
        <div className="grid gap-10">
          {upcoming.length > 0 && (
            <section className="grid gap-3">
              <h2 className="type-h3 border-b border-border pb-3">Viitoare</h2>
              <ul className="grid gap-3">
                {paginatedUpcoming.map((e) => (
                  <li key={e.id}>
                    <EventRow event={e} refetch={events.retry} />
                  </li>
                ))}
              </ul>
              <Pagination
                currentPage={currentUpcomingPage}
                totalPages={upcomingTotalPages}
                onPageChange={setUpcomingPage}
                ariaLabel="Paginare evenimente viitoare"
              />
            </section>
          )}
          {past.length > 0 && (
            <section className="grid gap-3">
              <h2 className="type-h3 border-b border-border pb-3">Trecute</h2>
              <ul className="grid gap-3">
                {paginatedPast.map((e) => (
                  <li key={e.id}>
                    <EventRow event={e} refetch={events.retry} />
                  </li>
                ))}
              </ul>
              <Pagination
                currentPage={currentPastPage}
                totalPages={pastTotalPages}
                onPageChange={setPastPage}
                ariaLabel="Paginare evenimente trecute"
              />
            </section>
          )}
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid gap-1 border-r border-border py-5 pr-3 last:border-r-0 [&:not(:first-child)]:pl-3 md:[&:not(:first-child)]:pl-6">
      <dt className="type-label text-muted-foreground">{label}</dt>
      <dd className="font-display text-2xl font-black md:text-4xl">{value}</dd>
    </div>
  );
}

function EventRow({ event: e, refetch }: { event: OrganizerEvent; refetch: () => void }) {
  const navigate = useNavigate();
  const pct = e.capacity > 0 ? Math.round((e.ticketsSold / e.capacity) * 100) : 0;
  const status = STATUS[e.status];
  const isPast = new Date(e.startsAt) < new Date();
  const isCancelled = e.status === 'cancelled';
  const isDraft = e.status === 'draft';
  const canEdit = !isPast && !isCancelled;
  // A draft was never published, so there is nothing to cancel.
  const canCancel = !isPast && !isCancelled && !isDraft;
  const [confirmingCancel, setConfirmingCancel] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState<string | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [publishError, setPublishError] = useState<string | null>(null);

  const handlePublish = async () => {
    setPublishing(true);
    setPublishError(null);
    try {
      await organizerApi.updateEvent(e.id, { status: 'published' });
      refetch();
    } catch (err) {
      setPublishError(err instanceof ApiError ? err.message : 'Could not publish the event.');
    } finally {
      setPublishing(false);
    }
  };

  const handleCancel = async () => {
    setCancelling(true);
    setCancelError(null);
    try {
      await organizerApi.cancelEvent(e.id);
      setConfirmingCancel(false);
      refetch();
    } catch (err) {
      setCancelError(err instanceof ApiError ? err.message : 'Nu s-a putut anula evenimentul.');
    } finally {
      setCancelling(false);
    }
  };

  return (
    <article className="grid gap-4 rounded-[16px] border border-border bg-card p-4 sm:grid-cols-[120px_1fr_auto] sm:items-center">
      <img
        src={e.imageUrl}
        alt=""
        width={240}
        height={160}
        loading="lazy"
        className="aspect-[3/2] w-full rounded-[10px] object-cover sm:w-[120px]"
      />
      <div className="grid min-w-0 gap-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={status.variant}>{status.label}</Badge>
          <span className="font-mono text-sm text-primary-text">{formatDateTime(e.startsAt)}</span>
        </div>
        <h2 className="type-h4 truncate">{e.title}</h2>
        <div className="grid gap-1.5">
          <p className="flex justify-between gap-3 font-mono text-sm">
            <span>
              {e.ticketsSold} / {e.capacity} sold
            </span>
            <span className="text-muted-foreground">{formatPrice(e.price)} each</span>
          </p>
          {/* Static progress bar: sold share of capacity */}
          <div
            role="progressbar"
            aria-label={`${pct}% sold`}
            aria-valuenow={pct}
            aria-valuemin={0}
            aria-valuemax={100}
            className="h-1.5 overflow-hidden rounded-full bg-muted"
          >
            <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
          </div>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 sm:flex-col">
        {/* Publică (doar ciornele) */}
        {isDraft && !isPast && (
          <Button size="sm" className="flex-1" onClick={handlePublish} disabled={publishing}>
            <PaperPlaneTilt /> {publishing ? 'Publishing' : 'Publish'}
          </Button>
        )}
        {/* Vezi */}
        {e.status === 'published' && (
          <Button variant="ghost" size="sm" asChild className="flex-1">
            <Link to={`/events/${e.slug}`}>
              <ArrowSquareOut /> View
            </Link>
          </Button>
        )}
        {/* Editează */}
        {canEdit && (
          <Button variant="outline" size="sm" asChild className="flex-1">
            <Link to={`/organizer/events/${e.id}/edit`}>
              <PencilSimple /> Edit
            </Link>
          </Button>
        )}
        {/* Participanți */}
        {!isDraft && (
          <Button
            variant="outline"
            size="sm"
            className="flex-1"
            onClick={() => navigate(`/organizer/events/${e.id}/participants`)}
          >
            <Users /> Participants
          </Button>
        )}
        {/* Scan tickets */}
        {!isCancelled && !isDraft && (
          <Button variant="secondary" size="sm" asChild className="flex-1">
            <Link to={`/organizer/events/${e.id}/scan`}>
              <QrCode /> Scan tickets
            </Link>
          </Button>
        )}
        {/* Anulează */}
        {canCancel && !confirmingCancel && (
          <Button
            variant="ghost"
            size="sm"
            className="flex-1 text-destructive hover:text-destructive"
            onClick={() => {
              setConfirmingCancel(true);
              setCancelError(null);
            }}
          >
            <Prohibit /> Cancel
          </Button>
        )}
      </div>
      {publishError && (
        <div className="sm:col-span-3">
          <FormAlert>{publishError}</FormAlert>
        </div>
      )}
      {confirmingCancel && (
        <div
          role="alertdialog"
          aria-labelledby={`cancel-event-title-${e.id}`}
          className="grid gap-3 border-t border-border pt-4 sm:col-span-3"
        >
          <p id={`cancel-event-title-${e.id}`} className="type-h4">
            Cancel this event?
          </p>
          <p className="text-sm text-muted-foreground">
            Active ticket holders will be notified by email that "{e.title}" is cancelled. This
            cannot be undone.
          </p>
          {cancelError && <FormAlert>{cancelError}</FormAlert>}
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" onClick={handleCancel} disabled={cancelling}>
              {cancelling ? 'Cancelling' : 'Yes, cancel event'}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={cancelling}
              onClick={() => {
                setConfirmingCancel(false);
                setCancelError(null);
              }}
            >
              Keep event
            </Button>
          </div>
        </div>
      )}
    </article>
  );
}
