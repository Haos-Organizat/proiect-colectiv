import { Bell, Checks } from '@phosphor-icons/react';
import { Popover } from 'radix-ui';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import { useNotifications } from '@/hooks/useNotifications';
import { formatDateTime } from '@/lib/format';
import { cn } from '@/lib/utils';

export function NotificationsBell({ userId }: { userId: string }) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const { items, unreadCount, loading, error, refresh, markRead, markAllRead } =
    useNotifications(userId);

  const handleOpenChange = (nextOpen: boolean) => {
    setOpen(nextOpen);
    if (nextOpen) {
      void refresh();
    }
  };

  const handleSelect = (id: string, isRead: boolean, link: string) => {
    if (!isRead) {
      void markRead(id);
    }
    setOpen(false);
    const safeLink = link.startsWith('/') ? link : '/';
    navigate(safeLink);
  };

  return (
    <Popover.Root open={open} onOpenChange={handleOpenChange}>
      <Popover.Trigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="relative"
          aria-label={unreadCount > 0 ? `Notifications, ${unreadCount} unread` : 'Notifications'}
        >
          <Bell aria-hidden />
          {unreadCount > 0 && (
            <span
              aria-hidden
              className="absolute top-1 right-1 inline-grid h-[18px] min-w-[18px] place-items-center rounded-full bg-primary px-1 text-[11px] leading-none font-bold text-primary-foreground"
            >
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          )}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={8}
          className="z-50 w-[min(380px,calc(100vw-2rem))] overflow-hidden rounded-[16px] border border-border bg-card text-card-foreground shadow-lg"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
            <h2 className="text-sm font-bold text-foreground">Notifications</h2>
            {unreadCount > 0 && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-auto px-2 py-1 text-xs"
                onClick={() => void markAllRead()}
              >
                <Checks aria-hidden /> Mark all as read
              </Button>
            )}
          </div>

          <div className="max-h-[min(420px,65dvh)] overflow-y-auto">
            {loading && items.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-muted-foreground">
                Loading notifications...
              </p>
            ) : error && items.length === 0 ? (
              <div className="grid justify-items-center gap-3 px-4 py-8 text-center">
                <p className="text-sm text-muted-foreground">{error}</p>
                <Button type="button" variant="outline" size="sm" onClick={() => void refresh()}>
                  Try again
                </Button>
              </div>
            ) : items.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-muted-foreground">
                You have no notifications.
              </p>
            ) : (
              <ul aria-label="Notification list" className="divide-y divide-border">
                {items.map((n) => (
                  <li key={n.id}>
                    <button
                      type="button"
                      onClick={() => handleSelect(n.id, n.isRead, n.link)}
                      className={cn(
                        'flex w-full items-start gap-3 px-4 py-3 text-left transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring',
                        !n.isRead && 'bg-muted/60',
                      )}
                    >
                      <span
                        aria-hidden
                        className={cn(
                          'mt-1.5 size-2 shrink-0 rounded-full',
                          n.isRead ? 'bg-transparent' : 'bg-primary',
                        )}
                      />
                      <span className="grid min-w-0 gap-1">
                        <span
                          className={cn(
                            'text-sm leading-snug break-words',
                            n.isRead ? 'text-muted-foreground' : 'font-semibold text-foreground',
                          )}
                        >
                          {n.message}
                        </span>
                        {n.createdAt && (
                          <span className="font-mono text-xs text-muted-foreground">
                            {formatDateTime(n.createdAt)}
                          </span>
                        )}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
