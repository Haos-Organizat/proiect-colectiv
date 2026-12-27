import { useCallback, useEffect, useState } from 'react';
import { notificationsApi } from '@/api/endpoints';
import type { AppNotification } from '@/types/api';

const refreshListeners = new Set<() => void>();

export function refreshNotifications() {
  refreshListeners.forEach((listener) => listener());
}

export function useNotifications(userId: string | null) {
  const [items, setItems] = useState<AppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadedUserId, setLoadedUserId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!userId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await notificationsApi.list();
      setItems(res.items);
      setUnreadCount(res.unreadCount);
      setLoadedUserId(userId);
    } catch {
      setError('Could not load notifications.');
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    if (!userId) {
      return;
    }

    let cancelled = false;

    notificationsApi
      .list()
      .then((res) => {
        if (cancelled) return;
        setItems(res.items);
        setUnreadCount(res.unreadCount);
        setLoadedUserId(userId);
        setError(null);
      })
      .catch(() => {
        if (cancelled) return;
        setError('Could not load notifications.');
        setLoadedUserId(userId);
      });

    const handleRefresh = () => {
      void load();
    };
    const handleFocus = () => {
      void load();
    };

    refreshListeners.add(handleRefresh);
    window.addEventListener('focus', handleFocus);
    return () => {
      cancelled = true;
      refreshListeners.delete(handleRefresh);
      window.removeEventListener('focus', handleFocus);
    };
  }, [userId, load]);

  const markRead = useCallback(
    async (id: string) => {
      if (!userId) return;
      const target = items.find((n) => n.id === id);
      if (!target || target.isRead) return;

      setItems((prev) => prev.map((n) => (n.id === id ? { ...n, isRead: true } : n)));
      setUnreadCount((prev) => Math.max(0, prev - 1));
      try {
        await notificationsApi.markRead(id);
      } catch {
        void load();
      }
    },
    [userId, items, load],
  );

  const markAllRead = useCallback(async () => {
    if (!userId || unreadCount === 0) return;

    setItems((prev) => prev.map((n) => ({ ...n, isRead: true })));
    setUnreadCount(0);
    try {
      await notificationsApi.markAllRead();
    } catch {
      void load();
    }
  }, [userId, unreadCount, load]);

  const isCurrentUserData = userId !== null && loadedUserId === userId;
  return {
    items: isCurrentUserData ? items : [],
    unreadCount: isCurrentUserData ? unreadCount : 0,
    loading: loading || (userId !== null && !isCurrentUserData),
    error: isCurrentUserData ? error : null,
    refresh: load,
    markRead,
    markAllRead,
  };
}
