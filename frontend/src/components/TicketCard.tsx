import { CalendarBlank, MapPin, WarningCircle, XCircle } from '@phosphor-icons/react';
import { QRCodeSVG } from 'qrcode.react';
import { useState } from 'react';
import { ApiError } from '@/api/client';
import { ticketsApi } from '@/api/endpoints';
import { FormAlert } from '@/components/PageState';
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

/**
 * Full ticket with QR. The QR is always black on white, in both themes, so door
 * scanners read it (brand_guidelines.md, section 8). `reveal` plays the one-time
 * ticket-in animation used right after a purchase. `layout="dialog"` is the compact
 * version shown in TicketDialog: the QR is sized to the screen height so the whole ticket
 * fits without scrolling, and the top right corner is left free for the close button.
 */
export function TicketCard({
  ticket,
  reveal = false,
  layout = 'card',
  onCancelled,
}: {
  ticket: Ticket;
  reveal?: boolean;
  layout?: 'card' | 'dialog';
  /** Called with the updated ticket after the holder cancels; omit to hide the action. */
  onCancelled?: (ticket: Ticket) => void;
}) {
  const eventCancelled = ticket.event.status === 'cancelled';
  const place = [ticket.event.venue, ticket.event.city].filter(Boolean).join(', ');
  // Same rules as the backend: only an unused ticket for an event that has not started.
  const canCancel =
    Boolean(onCancelled) &&
    ticket.status === 'valid' &&
    !eventCancelled &&
    new Date(ticket.event.startsAt) > new Date();

  const dialog = layout === 'dialog';

  return (
    <article
      className={cn(
        'relative rounded-[16px] border border-border bg-card text-card-foreground',
        reveal && 'motion-safe:animate-ticket-in',
      )}
    >
      <header className={cn('grid', dialog ? 'gap-1.5 p-4 pr-14' : 'gap-2 p-5')}>
        <div className="flex items-start justify-between gap-3">
          <h3 className="type-h4">{ticket.event.title}</h3>
          {eventCancelled ? (
            <Badge variant="solid">Eveniment anulat</Badge>
          ) : (
            <Badge variant={ticket.status === 'valid' ? 'success' : 'muted'}>
              {STATUS_LABEL[ticket.status]}
            </Badge>
          )}
        </div>
        <p className="flex items-center gap-1.5 font-mono text-sm font-medium text-primary-text">
          <CalendarBlank aria-hidden className="size-4" />
          {formatDateTime(ticket.event.startsAt)}
        </p>
        <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
          <MapPin aria-hidden className="size-4" />
          {place}
        </p>
        {eventCancelled && (
          <p className="mt-1 flex items-start gap-2 rounded-[12px] border-[1.5px] border-destructive p-3 text-sm font-medium text-destructive">
            <WarningCircle weight="bold" aria-hidden className="mt-0.5 size-4 shrink-0" />
            Eveniment anulat. Biletul nu mai este valid la intrare.
          </p>
        )}
      </header>

      {/* Tear line with half-circle notches */}
      <div aria-hidden className="relative mx-5 border-t-2 border-dashed border-border">
        <span className="absolute -top-[12px] -left-[31px] size-[22px] rounded-full border border-border bg-background [clip-path:inset(0_0_0_50%)]" />
        <span className="absolute -top-[12px] -right-[31px] size-[22px] rounded-full border border-border bg-background [clip-path:inset(0_50%_0_0)]" />
      </div>

      <div className={cn('grid justify-items-center', dialog ? 'gap-2 p-4' : 'gap-3 p-5')}>
        <div
          className={cn(
            'rounded-[10px] bg-white p-3',
            // Big enough to scan (never under the 196px QR minimum), small enough that
            // the title, code and holder above and below still fit on the screen.
            dialog && 'w-[min(100%,360px,max(220px,calc(100dvh-400px)))]',
            (eventCancelled || ticket.status !== 'valid') && 'opacity-40',
          )}
        >
          <QRCodeSVG
            value={ticket.qrPayload}
            size={196}
            level="M"
            bgColor="#ffffff"
            fgColor="#0b0a09"
            className={dialog ? 'h-auto w-full' : undefined}
            title={`QR code for ticket ${ticket.code}`}
          />
        </div>
        <p className="font-mono text-base font-semibold tracking-[0.1em]">{ticket.code}</p>
        <dl
          className={cn(
            'grid w-full gap-x-4 gap-y-2 text-sm',
            dialog ? 'grid-cols-1 text-center' : 'grid-cols-2',
          )}
        >
          <div className="grid gap-0.5">
            <dt className="type-label text-muted-foreground">Holder</dt>
            <dd className="font-medium">{ticket.holderName}</dd>
          </div>
          <div className={cn('grid gap-0.5', dialog && 'hidden')}>
            <dt className="type-label text-muted-foreground">Bought</dt>
            <dd className="font-mono font-medium">{formatDateTime(ticket.purchasedAt)}</dd>
          </div>
        </dl>
        {canCancel && onCancelled && (
          <CancelRegistration ticket={ticket} onCancelled={onCancelled} />
        )}
      </div>
    </article>
  );
}

/** KAN-49 (#35): "Renunță la înscriere", with an explicit confirmation step. */
function CancelRegistration({
  ticket,
  onCancelled,
}: {
  ticket: Ticket;
  onCancelled: (ticket: Ticket) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const titleId = `cancel-registration-${ticket.id}`;

  const confirm = async () => {
    setBusy(true);
    setError(null);
    try {
      onCancelled(await ticketsApi.cancel(ticket.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Nu s-a putut anula înscrierea.');
      setBusy(false);
    }
  };

  if (!confirming) {
    return (
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className="w-full text-destructive hover:text-destructive"
        onClick={() => setConfirming(true)}
      >
        <XCircle /> Renunță la înscriere
      </Button>
    );
  }

  return (
    <div
      role="alertdialog"
      aria-labelledby={titleId}
      className="grid w-full gap-3 border-t border-border pt-4"
    >
      <p id={titleId} className="type-h4">
        Renunți la înscriere?
      </p>
      <p className="text-sm text-muted-foreground">
        Locul tău la „{ticket.event.title}” devine liber pentru altcineva, iar biletul nu va mai fi
        valid la intrare. Nu poți anula această acțiune.
      </p>
      {error && <FormAlert>{error}</FormAlert>}
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="destructive" size="sm" onClick={confirm} disabled={busy}>
          {busy ? 'Se anulează' : 'Da, renunț'}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={busy}
          onClick={() => {
            setConfirming(false);
            setError(null);
          }}
        >
          Nu, păstrez biletul
        </Button>
      </div>
    </div>
  );
}
