import { Heart } from '@phosphor-icons/react';
import type { MouseEvent } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/hooks/useAuth';
import { useFavorites } from '@/hooks/useFavorites';
import { cn } from '@/lib/utils';
import type { EventSummary } from '@/types/api';

interface FavoriteButtonProps {
  event: EventSummary;
  variant: 'icon' | 'button';
  className?: string;
}

export function FavoriteButton({ event, variant, className }: FavoriteButtonProps) {
  const { user } = useAuth();
  const { isFavorite, isPending, toggleFavorite } = useFavorites();
  const navigate = useNavigate();
  const location = useLocation();

  const saved = Boolean(user && isFavorite(event.id));
  const pending = isPending(event.id);

  const handleClick = (e: MouseEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    if (!user) {
      navigate('/login', { state: { from: `${location.pathname}${location.search}` } });
      return;
    }
    void toggleFavorite(event);
  };

  if (variant === 'icon') {
    return (
      <Button
        type="button"
        variant="ghost"
        size="icon"
        disabled={pending}
        aria-pressed={saved}
        aria-label={
          saved ? `Remove ${event.title} from favorites` : `Save ${event.title} to favorites`
        }
        onClick={handleClick}
        className={className}
      >
        <Heart
          aria-hidden
          weight={saved ? 'fill' : 'regular'}
          className={cn(saved ? 'text-primary-text' : 'text-muted-foreground')}
        />
      </Button>
    );
  }

  return (
    <Button
      type="button"
      variant="outline"
      disabled={pending}
      aria-pressed={saved}
      onClick={handleClick}
      className={className}
    >
      <Heart
        aria-hidden
        weight={saved ? 'fill' : 'regular'}
        className={cn(saved && 'text-primary-text')}
      />
      {saved ? 'Saved to favorites' : 'Save to favorites'}
    </Button>
  );
}
