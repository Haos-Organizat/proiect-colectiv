import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { ApiError } from '@/api/client';
import { favoritesApi } from '@/api/endpoints';
import { useAuth } from '@/hooks/useAuth';
import { FavoritesContext, type FavoritesStatus } from '@/hooks/useFavorites';
import type { EventSummary } from '@/types/api';

interface FavoritesStore {
  ownerId: string | null;
  items: EventSummary[];
  status: FavoritesStatus;
  error: ApiError | null;
}

interface ActionErrorState {
  ownerId: string | null;
  eventId: string | null;
  message: string | null;
}

const EMPTY_ITEMS: EventSummary[] = [];
const EMPTY_SET: ReadonlySet<string> = new Set();

function toSummary(event: EventSummary): EventSummary {
  return {
    id: event.id,
    slug: event.slug,
    title: event.title,
    category: event.category,
    startsAt: event.startsAt,
    endsAt: event.endsAt,
    venue: event.venue,
    city: event.city,
    imageUrl: event.imageUrl,
    price: event.price,
    ticketsLeft: event.ticketsLeft,
    ...(event.status ? { status: event.status } : {}),
  };
}

/** Keeps the logged-in user's favorite events in sync across cards, detail pages and /favorites. */
export function FavoritesProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const userId = user?.id ?? null;

  const [store, setStore] = useState<FavoritesStore>({
    ownerId: null,
    items: EMPTY_ITEMS,
    status: 'idle',
    error: null,
  });
  const [pendingState, setPendingState] = useState<{ ownerId: string | null; ids: Set<string> }>({
    ownerId: null,
    ids: new Set(),
  });
  const [actionErrorState, setActionErrorState] = useState<ActionErrorState>({
    ownerId: null,
    eventId: null,
    message: null,
  });

  const pendingRef = useRef<Set<string>>(new Set());
  const requestSeqRef = useRef(0);
  const activeUserIdRef = useRef<string | null>(userId);
  const favoritesRef = useRef<EventSummary[]>(EMPTY_ITEMS);
  const inFlightFetchRef = useRef<{ userId: string; seq: number; promise: Promise<void> } | null>(
    null,
  );

  const isCurrentOwner = userId !== null && store.ownerId === userId;
  const favorites = isCurrentOwner ? store.items : EMPTY_ITEMS;
  const status: FavoritesStatus =
    userId === null ? 'idle' : isCurrentOwner ? store.status : 'loading';
  const error = isCurrentOwner ? store.error : null;
  const pendingIds: ReadonlySet<string> =
    userId !== null && pendingState.ownerId === userId ? pendingState.ids : EMPTY_SET;
  const actionError =
    userId !== null && actionErrorState.ownerId === userId ? actionErrorState.message : null;
  const actionErrorEventId =
    userId !== null && actionErrorState.ownerId === userId ? actionErrorState.eventId : null;

  useEffect(() => {
    activeUserIdRef.current = userId;
  }, [userId]);

  useEffect(() => {
    favoritesRef.current = favorites;
  }, [favorites]);

  const fetchFavorites = useCallback((targetUserId: string) => {
    const existing = inFlightFetchRef.current;
    if (existing && existing.userId === targetUserId) {
      return existing.promise;
    }

    const seq = ++requestSeqRef.current;
    const promise = (async () => {
      try {
        const items = await favoritesApi.list();
        if (requestSeqRef.current !== seq || activeUserIdRef.current !== targetUserId) return;
        setStore({ ownerId: targetUserId, items, status: 'success', error: null });
      } catch (err: unknown) {
        if (requestSeqRef.current !== seq || activeUserIdRef.current !== targetUserId) return;
        const apiErr =
          err instanceof ApiError
            ? err
            : new ApiError(0, { code: 'network_error', message: 'Could not reach the server.' });
        setStore((prev) => ({
          ownerId: targetUserId,
          items: prev.ownerId === targetUserId ? prev.items : EMPTY_ITEMS,
          status: 'error',
          error: apiErr,
        }));
      } finally {
        if (inFlightFetchRef.current?.seq === seq) {
          inFlightFetchRef.current = null;
        }
      }
    })();

    inFlightFetchRef.current = { userId: targetUserId, seq, promise };
    return promise;
  }, []);

  useEffect(() => {
    activeUserIdRef.current = userId;
    pendingRef.current.clear();
    inFlightFetchRef.current = null;
    if (!userId) {
      requestSeqRef.current += 1;
      return;
    }

    void fetchFavorites(userId);
  }, [userId, fetchFavorites]);

  const clearActionError = useCallback(() => {
    setActionErrorState((prev) =>
      prev.message === null ? prev : { ownerId: prev.ownerId, eventId: null, message: null },
    );
  }, []);

  const refresh = useCallback(async () => {
    if (!userId) return;
    setActionErrorState({ ownerId: userId, eventId: null, message: null });
    await fetchFavorites(userId);
  }, [userId, fetchFavorites]);

  const favoriteIds = useMemo(() => new Set(favorites.map((e) => e.id)), [favorites]);

  const isFavorite = useCallback((eventId: string) => favoriteIds.has(eventId), [favoriteIds]);

  const isPending = useCallback((eventId: string) => pendingIds.has(eventId), [pendingIds]);

  const toggleFavorite = useCallback(
    async (event: EventSummary) => {
      if (!userId) return;
      if (pendingRef.current.has(event.id)) return;

      const currentList = favoritesRef.current;
      const existingIndex = currentList.findIndex((e) => e.id === event.id);
      const wasFavorite = existingIndex !== -1;
      const removedItem = wasFavorite ? currentList[existingIndex] : null;
      const summaryItem = toSummary(event);

      pendingRef.current.add(event.id);
      setPendingState({ ownerId: userId, ids: new Set(pendingRef.current) });
      setActionErrorState({ ownerId: userId, eventId: null, message: null });

      setStore((prev) => {
        const currentItems = prev.ownerId === userId ? prev.items : EMPTY_ITEMS;
        const nextItems = wasFavorite
          ? currentItems.filter((e) => e.id !== event.id)
          : currentItems.some((e) => e.id === event.id)
            ? currentItems
            : [summaryItem, ...currentItems];
        return {
          ownerId: userId,
          items: nextItems,
          status: prev.ownerId === userId ? prev.status : 'success',
          error: prev.ownerId === userId ? prev.error : null,
        };
      });

      try {
        if (wasFavorite) {
          await favoritesApi.remove(event.id);
        } else {
          await favoritesApi.add(event.id);
        }
      } catch (err: unknown) {
        if (activeUserIdRef.current !== userId) return;
        const isAlreadySaved = !wasFavorite && err instanceof ApiError && err.status === 409;
        const isAlreadyRemoved = wasFavorite && err instanceof ApiError && err.status === 404;
        if (!isAlreadySaved && !isAlreadyRemoved) {
          // Revert only this event so concurrent toggles on other cards stay intact.
          setStore((prev) => {
            if (prev.ownerId !== userId) return prev;
            if (wasFavorite) {
              if (prev.items.some((e) => e.id === event.id)) return prev;
              const restored = [...prev.items];
              const insertAt = Math.min(existingIndex, restored.length);
              restored.splice(insertAt, 0, removedItem ?? summaryItem);
              return { ...prev, items: restored };
            }
            return { ...prev, items: prev.items.filter((e) => e.id !== event.id) };
          });
          setActionErrorState({
            ownerId: userId,
            eventId: event.id,
            message:
              err instanceof ApiError
                ? err.message
                : 'Could not update favorites. Try again in a moment.',
          });
        }
      } finally {
        if (activeUserIdRef.current === userId) {
          pendingRef.current.delete(event.id);
          setPendingState({ ownerId: userId, ids: new Set(pendingRef.current) });
        }
      }
    },
    [userId],
  );

  const value = useMemo(
    () => ({
      favorites,
      favoriteIds,
      pendingIds,
      status,
      error,
      actionError,
      actionErrorEventId,
      clearActionError,
      isFavorite,
      isPending,
      toggleFavorite,
      refresh,
    }),
    [
      favorites,
      favoriteIds,
      pendingIds,
      status,
      error,
      actionError,
      actionErrorEventId,
      clearActionError,
      isFavorite,
      isPending,
      toggleFavorite,
      refresh,
    ],
  );

  return <FavoritesContext value={value}>{children}</FavoritesContext>;
}
