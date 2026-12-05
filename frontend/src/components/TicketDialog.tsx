import { X } from '@phosphor-icons/react';
import { Dialog } from 'radix-ui';
import { TicketCard } from '@/components/TicketCard';
import { Button } from '@/components/ui/button';
import type { Ticket } from '@/types/api';

export function TicketDialog({
  ticket,
  onClose,
  onCancelled,
}: {
  ticket: Ticket | null;
  onClose: () => void;
  onCancelled?: (ticket: Ticket) => void;
}) {
  return (
    <Dialog.Root open={ticket !== null} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 motion-safe:animate-fade-in" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-1rem)] w-[calc(100vw-1rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto overscroll-contain rounded-[16px] bg-background text-foreground motion-safe:animate-fade-in sm:max-h-[calc(100dvh-4rem)] sm:w-[440px]">
          {ticket && (
            <>
              <Dialog.Title className="sr-only">Biletul tău</Dialog.Title>
              <Dialog.Description className="sr-only">
                Bilet pentru {ticket.event.title}, pe numele {ticket.holderName}, cod {ticket.code}.
              </Dialog.Description>
              {}
              <Dialog.Close asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Închide biletul"
                  className="absolute top-1.5 right-1.5 z-10"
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
