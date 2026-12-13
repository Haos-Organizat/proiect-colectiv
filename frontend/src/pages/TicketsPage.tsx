import { ArrowRight, CheckCircle, Envelope } from '@phosphor-icons/react';
import { useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import { ticketsApi } from '@/api/endpoints';
import { ErrorState } from '@/components/PageState';
import { Pagination } from '@/components/Pagination';
import { SkeletonGroup, TicketCardSkeleton } from '@/components/Skeletons';
import { Seo } from '@/components/Seo';
import { TicketCard } from '@/components/TicketCard';
import { TicketDialog } from '@/components/TicketDialog';
import { TicketRow } from '@/components/TicketRow';
import { Button } from '@/components/ui/button';
import { useFetch } from '@/hooks/useFetch';
import { formatPrice } from '@/lib/format';
import type { Order, Ticket } from '@/types/api';

const PER_PAGE = 20;

export function TicketsPage() {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const order = (location.state as { order?: Order } | null)?.order;
  const justBought = params.get('order') && order?.id === params.get('order') ? order : undefined;
  const tickets = useFetch(() => ticketsApi.mine(), 'mine');
  // Tickets the holder cancelled on this page. Patching them in place, instead of
  // refetching, keeps the list (and the scroll position) where it is.
  const [updated, setUpdated] = useState<Record<string, Ticket>>({});
  const all = tickets.data?.map((t) => updated[t.id] ?? t);

  // The ticket open in the dialog. An event page links here with ?ticket=<id> to open it.
  const [openId, setOpenId] = useState(() => params.get('ticket'));
  const openTicket = (openId && all?.find((t) => t.id === openId)) || null;
  const closeTicket = () => {
    setOpenId(null);
    if (params.has('ticket')) {
      const next = new URLSearchParams(params);
      next.delete('ticket');
      setParams(next, { replace: true, preventScrollReset: true, state: location.state });
    }
  };

  const now = new Date();
  const upcoming = all?.filter((t) => new Date(t.event.startsAt) > now) ?? [];
  const past = (all?.filter((t) => new Date(t.event.startsAt) <= now) ?? []).reverse();
  // Full tickets with QR on top for the order just placed. Prefer the fetched copies,
  // so a cancellation shows up without leaving the page.
  const featuredIds = new Set(justBought?.tickets.map((t) => t.id));
  const featured: Ticket[] = all?.filter((t) => featuredIds.has(t.id)) ?? justBought?.tickets ?? [];
  const [cancelledTitle, setCancelledTitle] = useState<string | null>(null);
  const onCancelled = (ticket: Ticket) => {
    setUpdated((prev) => ({ ...prev, [ticket.id]: ticket }));
    setCancelledTitle(ticket.event.title);
  };

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <Seo title="My tickets" noindex />
      <p className="type-label mb-4 text-primary-text">Your account</p>
      <h1 className="type-h1 mb-8">My tickets.</h1>

      {justBought && (
        <div
          role="status"
          className="mb-8 grid gap-2 rounded-[16px] border-[1.5px] border-success bg-card p-5 motion-safe:animate-fade-in"
        >
          <p className="flex items-center gap-2 font-semibold">
            <CheckCircle weight="bold" aria-hidden className="size-5 text-success" />
            {justBought.quantity === 1
              ? 'Your ticket is ready.'
              : `Your ${justBought.quantity} tickets are ready.`}
            {justBought.total.amount > 0 && (
              <span className="font-mono">{formatPrice(justBought.total)}</span>
            )}
          </p>
          <p className="flex items-center gap-2 text-muted-foreground">
            <Envelope aria-hidden className="size-[18px]" />
            We also sent {justBought.quantity === 1 ? 'it' : 'them'} to {justBought.emailedTo}.
          </p>
        </div>
      )}

      {cancelledTitle && (
        <p
          role="status"
          className="mb-8 flex items-center gap-2 rounded-[16px] border border-border bg-card p-5 font-semibold motion-safe:animate-fade-in"
        >
          <CheckCircle weight="bold" aria-hidden className="size-5 shrink-0 text-success" />
          Ai renunțat la înscrierea la „{cancelledTitle}”. Locul tău este acum liber.
        </p>
      )}

      {featured.length > 0 && (
        <ul className="mb-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {featured.map((t) => (
            <li key={t.id}>
              <TicketCard ticket={t} reveal={Boolean(justBought)} onCancelled={onCancelled} />
            </li>
          ))}
        </ul>
      )}

      {tickets.status === 'error' && <ErrorState error={tickets.error} onRetry={tickets.retry} />}
      {tickets.status === 'loading' && (
        <SkeletonGroup label="Loading tickets" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <TicketCardSkeleton />
          <div className="hidden sm:block">
            <TicketCardSkeleton />
          </div>
        </SkeletonGroup>
      )}
      {tickets.status === 'success' && tickets.data.length === 0 && (
        <div className="grid justify-items-start gap-4 rounded-[16px] border border-border bg-card p-6">
          <p className="type-h3">No tickets yet.</p>
          <p className="text-muted-foreground">
            When you register for an event it shows up here, with its QR code.
          </p>
          <Button asChild>
            <Link to="/">
              Find an event <ArrowRight />
            </Link>
          </Button>
        </div>
      )}

      {upcoming.length > 0 && (
        <TicketSection
          id="upcoming-title"
          title="Viitoare"
          tickets={upcoming}
          onView={(t) => setOpenId(t.id)}
        />
      )}
      {past.length > 0 && (
        <TicketSection
          id="past-title"
          title="Trecute"
          tickets={past}
          onView={(t) => setOpenId(t.id)}
        />
      )}

      <TicketDialog ticket={openTicket} onClose={closeTicket} onCancelled={onCancelled} />
    </div>
  );
}

function TicketSection({
  id,
  title,
  tickets,
  onView,
}: {
  id: string;
  title: string;
  tickets: Ticket[];
  onView: (ticket: Ticket) => void;
}) {
  const [page, setPage] = useState(1);
  const totalPages = Math.max(1, Math.ceil(tickets.length / PER_PAGE));
  const currentPage = Math.min(page, totalPages);
  const paginatedTickets = tickets.slice(
    (currentPage - 1) * PER_PAGE,
    currentPage * PER_PAGE,
  );

  return (
    <section className="mb-12" aria-labelledby={id}>
      <h2 id={id} className="type-h3 mb-6">
        {title}
      </h2>
      <ul className="grid gap-4">
        {paginatedTickets.map((t) => (
          <li key={t.id}>
            <TicketRow ticket={t} onView={onView} />
          </li>
        ))}
      </ul>
      <Pagination
        currentPage={currentPage}
        totalPages={totalPages}
        onPageChange={setPage}
        ariaLabel={`Paginare bilete ${title.toLowerCase()}`}
      />
    </section>
  );
}