import { X } from '@phosphor-icons/react';
import { Dialog } from 'radix-ui';
import { TicketCard } from '@/components/TicketCard';
import { Button } from '@/components/ui/button';
import type { Ticket } from '@/types/api';

/**
 * Full ticket (QR, code, event, holder) in a window over "My tickets", so it can be shown
 * at the door without leaving the list. Closes with X, Esc or a click outside; nothing
 * navigates, so the list keeps its scroll position. Almost full screen on phones.
 */
export function TicketDialog({
  ticket,
  onClose,
  onCancelled,
}: {
  /** The ticket to show; `null` keeps the dialog closed. */
  ticket: Ticket | null;
  onClose: () => void;
  onCancelled?: (ticket: Ticket) => void;
}) {
  return (
    <Dialog.Root open={ticket !== null} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 motion-safe:animate-fade-in" />
        <Dialog.Content
          // Centered, almost the full screen width on phones. Closing returns focus to the
          // "Vezi biletul" button, which is still in view. Scrolls only on very short screens.
          className="fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-1rem)] w-[calc(100vw-1rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto overscroll-contain rounded-[16px] bg-background text-foreground motion-safe:animate-fade-in sm:max-h-[calc(100dvh-4rem)] sm:w-[440px]"
        >
          {ticket && (
            <>
              <Dialog.Title className="sr-only">Biletul tău</Dialog.Title>
              <Dialog.Description className="sr-only">
                Bilet pentru {ticket.event.title}, pe numele {ticket.holderName}, cod {ticket.code}.
              </Dialog.Description>
              {/* First in the DOM so it gets focus on open, drawn over the ticket's corner. */}
              <Dialog.Close asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Închide biletul"
                  className="absolute top-1.5 right-1.5"
                >
                  <X />
                </Button>
              </Dialog.Close>
              <TicketCard ticket={ticket} layout="dialog" onCancelled={onCancelled} />
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
