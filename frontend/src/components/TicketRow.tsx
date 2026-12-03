import { ArrowRight, CalendarBlank, MapPin } from '@phosphor-icons/react';
import { Link } from 'react-router';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { formatDateTime } from '@/lib/format';
import { cn } from '@/lib/utils';
import type { Ticket } from '@/types/api';

const STATUS_LABEL: Record<Ticket['status'], string> = {
  valid: 'Valid',
  used: 'Checked in',
  cancelled: 'Înscriere anulată',
};

/** One line of "My tickets": title, date, venue and a link to the full ticket with its QR. */
export function TicketRow({ ticket }: { ticket: Ticket }) {
  const { event } = ticket;
  const eventCancelled = event.status === 'cancelled';
  const place = [event.venue, event.city].filter(Boolean).join(', ');

  return (
    <article className="flex flex-wrap items-center justify-between gap-4 rounded-[16px] border border-border bg-card p-4 text-card-foreground">
      <div className="grid gap-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className={cn('type-h4', eventCancelled && 'line-through')}>{event.title}</h3>
          {eventCancelled ? (
            <Badge variant="solid">Eveniment anulat</Badge>
          ) : (
            ticket.status !== 'valid' && (
              <Badge variant="muted">{STATUS_LABEL[ticket.status]}</Badge>
            )
          )}
        </div>
        <p className="flex items-center gap-1.5 font-mono text-sm font-medium text-primary-text">
          <CalendarBlank aria-hidden className="size-4" />
          {formatDateTime(event.startsAt)}
        </p>
        {place && (
          <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
            <MapPin aria-hidden className="size-4" />
            {place}
          </p>
        )}
      </div>
      <Button variant="outline" asChild>
        <Link
          to={`/account/tickets?ticket=${encodeURIComponent(ticket.id)}`}
          aria-label={`View ticket for ${event.title}`}
        >
          View ticket <ArrowRight />
        </Link>
      </Button>
    </article>
  );
}
