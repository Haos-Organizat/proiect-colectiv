import { createContext, use } from 'react';
import type { ApiError } from '@/api/client';
import type { EventSummary } from '@/types/api';

export type FavoritesStatus = 'idle' | 'loading' | 'success' | 'error';

export interface FavoritesContextValue {
  favorites: EventSummary[];
  favoriteIds: ReadonlySet<string>;
  pendingIds: ReadonlySet<string>;
  status: FavoritesStatus;
  error: ApiError | null;
  actionError: string | null;
  actionErrorEventId: string | null;
  clearActionError: () => void;
  isFavorite: (eventId: string) => boolean;
  isPending: (eventId: string) => boolean;
  toggleFavorite: (event: EventSummary) => Promise<void>;
  refresh: () => Promise<void>;
}

export const FavoritesContext = createContext<FavoritesContextValue | null>(null);

export function useFavorites() {
  const ctx = use(FavoritesContext);
  if (!ctx) throw new Error('useFavorites must be used inside <FavoritesProvider>');
  return ctx;
}
