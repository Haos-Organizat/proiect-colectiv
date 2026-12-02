import { ArrowRight, CheckCircle, Envelope } from '@phosphor-icons/react';
import { useEffect, useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import { ticketsApi } from '@/api/endpoints';
import { ErrorState } from '@/components/PageState';
import { SkeletonGroup, TicketCardSkeleton } from '@/components/Skeletons';
import { Seo } from '@/components/Seo';
import { TicketCard } from '@/components/TicketCard';
import { TicketRow } from '@/components/TicketRow';
import { Button } from '@/components/ui/button';
import { useFetch } from '@/hooks/useFetch';
import { formatPrice } from '@/lib/format';
import type { Order, Ticket } from '@/types/api';

export function TicketsPage() {
  const [params] = useSearchParams();
  const location = useLocation();
  const order = (location.state as { order?: Order } | null)?.order;
  const justBought = params.get('order') && order?.id === params.get('order') ? order : undefined;
  const selectedId = params.get('ticket');
  const tickets = useFetch(() => ticketsApi.mine(), 'mine');

  // "View ticket" on a row (or on an event page) lands here with ?ticket=<id>.
  useEffect(() => {
    if (selectedId) window.scrollTo({ top: 0 });
  }, [selectedId]);

  const now = new Date();
  const upcoming = tickets.data?.filter((t) => new Date(t.event.startsAt) > now) ?? [];
  const past = (tickets.data?.filter((t) => new Date(t.event.startsAt) <= now) ?? []).reverse();
  // Full tickets with QR on top: the order just placed, or the one picked with ?ticket=<id>.
  // Prefer the fetched copies, so a cancellation shows up without leaving the page.
  const featuredIds = new Set(justBought ? justBought.tickets.map((t) => t.id) : [selectedId]);
  const featured: Ticket[] =
    tickets.data?.filter((t) => featuredIds.has(t.id)) ?? justBought?.tickets ?? [];
  const [cancelledTitle, setCancelledTitle] = useState<string | null>(null);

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
          className="mb-8 flex items-center gap-2 rounded-[16px] border-[1.5px] border-border bg-card p-5 font-semibold motion-safe:animate-fade-in"
        >
          <CheckCircle weight="bold" aria-hidden className="size-5 shrink-0 text-success" />
          Ai renunțat la înscrierea la „{cancelledTitle}”. Locul tău este acum liber.
        </p>
      )}

      {featured.length > 0 && (
        <ul className="mb-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {featured.map((t) => (
            <li key={t.id}>
              <TicketCard
                ticket={t}
                reveal={Boolean(justBought)}
                onCancelled={(updated) => {
                  setCancelledTitle(updated.event.title);
                  tickets.retry();
                }}
              />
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
        <TicketSection id="upcoming-title" title="Viitoare" tickets={upcoming} />
      )}
      {past.length > 0 && <TicketSection id="past-title" title="Trecute" tickets={past} />}
    </div>
  );
}

function TicketSection({ id, title, tickets }: { id: string; title: string; tickets: Ticket[] }) {
  return (
    <section className="mb-12" aria-labelledby={id}>
      <h2 id={id} className="type-h3 mb-6">
        {title}
      </h2>
      <ul className="grid gap-4">
        {tickets.map((t) => (
          <li key={t.id}>
            <TicketRow ticket={t} />
          </li>
        ))}
      </ul>
    </section>
  );
}
