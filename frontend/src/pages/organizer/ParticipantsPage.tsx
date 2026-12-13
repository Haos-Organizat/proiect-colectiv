import { ArrowLeft } from '@phosphor-icons/react';
import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { organizerApi } from '@/api/endpoints';
import { ErrorState } from '@/components/PageState';
import { Pagination } from '@/components/Pagination';
import { Seo } from '@/components/Seo';
import { SkeletonGroup, Skeleton } from '@/components/Skeletons';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { useFetch } from '@/hooks/useFetch';

const PER_PAGE = 20;

const TICKET_STATUS: Record<string, { label: string; variant: 'success' | 'muted' | 'outline' }> = {
  activa: { label: 'Activă', variant: 'success' },
  valid: { label: 'Valid', variant: 'success' },
  folosita: { label: 'Folosit', variant: 'muted' },
  utilizata: { label: 'Folosit', variant: 'muted' },
  used: { label: 'Folosit', variant: 'muted' },
  anulata: { label: 'Anulată', variant: 'muted' },
  cancelled: { label: 'Anulat', variant: 'muted' },
};

export function ParticipantsPage() {
  const { id = '' } = useParams();
  const [page, setPage] = useState(1);
  const participants = useFetch(() => organizerApi.participants(id), `participants-${id}`);

  const totalPages =
    participants.status === 'success'
      ? Math.max(1, Math.ceil(participants.data.length / PER_PAGE))
      : 1;
  const currentPage = Math.min(page, totalPages);
  const paginatedParticipants =
    participants.status === 'success'
      ? participants.data.slice((currentPage - 1) * PER_PAGE, currentPage * PER_PAGE)
      : [];

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <Seo title="Participanți" noindex />

      <div className="mb-8 flex flex-wrap items-center gap-4">
        <Button variant="ghost" size="sm" asChild>
          <Link to="/organizer">
            <ArrowLeft /> Înapoi
          </Link>
        </Button>
        <div className="grid gap-1">
          <p className="type-label text-primary-text">Organizator</p>
          <h1 className="type-h1">Participanți</h1>
        </div>
      </div>

      {participants.status === 'error' && (
        <ErrorState error={participants.error} onRetry={participants.retry} />
      )}

      {participants.status === 'loading' && (
        <SkeletonGroup label="Se încarcă participanții" className="grid gap-3">
          {Array.from({ length: 5 }, (_, i) => (
            <div
              key={i}
              className="grid gap-2 rounded-[16px] border border-border bg-card p-4 sm:grid-cols-[1fr_1fr_auto]"
            >
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-5 w-56" />
              <Skeleton className="h-6 w-20 rounded-full" />
            </div>
          ))}
        </SkeletonGroup>
      )}

      {participants.status === 'success' && participants.data.length === 0 && (
        <div className="rounded-[16px] border border-border bg-card p-6">
          <p className="type-h3">Niciun participant încă.</p>
          <p className="mt-1 text-muted-foreground">
            Nu a fost cumpărat niciun bilet pentru acest eveniment.
          </p>
        </div>
      )}

      {participants.status === 'success' && participants.data.length > 0 && (
        <div className="grid gap-3">
          <p className="font-mono text-sm text-muted-foreground">
            {participants.data.length}{' '}
            {participants.data.length === 1 ? 'participant' : 'participanți'}
          </p>
          <ul className="grid gap-2">
            {paginatedParticipants.map((p) => {
              const st = TICKET_STATUS[p.status] ?? {
                label: p.status,
                variant: 'outline' as const,
              };
              return (
                <li
                  key={p.ticketId}
                  className="grid gap-3 rounded-[16px] border border-border bg-card p-4 sm:grid-cols-[1fr_1fr_auto] sm:items-center"
                >
                  <div>
                    <p className="font-semibold">{p.holderName || '-'}</p>
                    <p className="text-sm text-muted-foreground">{p.email}</p>
                  </div>
                  <p className="font-mono text-sm text-muted-foreground">{p.code}</p>
                  <Badge variant={st.variant}>{st.label}</Badge>
                </li>
              );
            })}
          </ul>

          <Pagination
            currentPage={currentPage}
            totalPages={totalPages}
            onPageChange={setPage}
            ariaLabel="Paginare participanți"
          />
        </div>
      )}
    </div>
  );
}