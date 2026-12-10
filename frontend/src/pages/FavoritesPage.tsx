import { ArrowRight } from '@phosphor-icons/react';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { EventCard } from '@/components/EventCard';
import { ErrorState, FormAlert } from '@/components/PageState';
import { Seo } from '@/components/Seo';
import { EventGridSkeleton } from '@/components/Skeletons';
import { Button } from '@/components/ui/button';
import { useFavorites } from '@/hooks/useFavorites';

export function FavoritesPage() {
  const { favorites, status, error, actionError, clearActionError, refresh } = useFavorites();

  useEffect(() => {
    void refresh();
    return () => clearActionError();
  }, [refresh, clearActionError]);

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <Seo title="Favorites" noindex />
      <p className="type-label mb-4 text-primary-text">Your account</p>
      <h1 className="type-h1 mb-8">Favorites.</h1>

      {actionError && (
        <div className="mb-6">
          <FormAlert>{actionError}</FormAlert>
        </div>
      )}

      {status === 'error' && error && <ErrorState error={error} onRetry={() => void refresh()} />}
      {(status === 'idle' || status === 'loading') && <EventGridSkeleton count={3} />}
      {status === 'success' && favorites.length === 0 && (
        <div className="grid justify-items-start gap-4 rounded-[16px] border border-border bg-card p-6">
          <p className="type-h3">No favorite events yet.</p>
          <p className="text-muted-foreground">
            Tap the heart on any event to save it here and find it quickly later.
          </p>
          <Button asChild>
            <Link to="/events">
              Browse events <ArrowRight />
            </Link>
          </Button>
        </div>
      )}
      {status === 'success' && favorites.length > 0 && (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {favorites.map((event) => (
            <li key={event.id} className="grid">
              <EventCard event={event} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
