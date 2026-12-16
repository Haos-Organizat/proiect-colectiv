import { ArrowLeft } from '@phosphor-icons/react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';
import { organizerApi, type Participant } from '@/api/endpoints';
import { ErrorState } from '@/components/PageState';
import { Pagination } from '@/components/Pagination';
import { Seo } from '@/components/Seo';
import { SkeletonGroup, Skeleton } from '@/components/Skeletons';
import { Button } from '@/components/ui/button';
import { Field, FieldLabel, Input } from '@/components/ui/field';
import { useFetch } from '@/hooks/useFetch';

const PER_PAGE = 20;

const CANCELLED_STATUSES = new Set(['anulata', 'cancelled']);

const REGISTRATION_DATE_FORMAT = new Intl.DateTimeFormat('ro-RO', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Europe/Bucharest',
});

function normalizeSearch(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');
}

function getParticipantNames(p: Participant): { firstName: string; lastName: string } {
  const first = (p.firstName ?? '').trim();
  const last = (p.lastName ?? '').trim();
  if (first || last) {
    return { firstName: first, lastName: last };
  }
  const parts = (p.holderName ?? '').trim().split(/\s+/).filter(Boolean);
  return {
    firstName: parts[0] ?? '',
    lastName: parts.slice(1).join(' '),
  };
}

function formatRegistrationDate(iso: string): string {
  if (!iso) return '-';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '-';
  return REGISTRATION_DATE_FORMAT.format(date);
}

export function ParticipantsPage() {
  const { id = '' } = useParams();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const participants = useFetch(() => organizerApi.participants(id), `participants-${id}`);

  useEffect(() => {
    setPage(1);
  }, [id]);

  const activeParticipants =
    participants.status === 'success'
      ? participants.data.filter(
          (p) => !CANCELLED_STATUSES.has((p.status ?? '').trim().toLowerCase()),
        )
      : [];

  const normalizedQuery = normalizeSearch(search);
  const filteredParticipants = normalizedQuery
    ? activeParticipants.filter((p) => {
        const { firstName, lastName } = getParticipantNames(p);
        const haystack = normalizeSearch(
          `${firstName} ${lastName} ${lastName} ${firstName} ${p.holderName} ${p.email}`,
        );
        return haystack.includes(normalizedQuery);
      })
    : activeParticipants;

  const totalPages = Math.max(1, Math.ceil(filteredParticipants.length / PER_PAGE));
  const currentPage = Math.min(page, totalPages);
  const paginatedParticipants = filteredParticipants.slice(
    (currentPage - 1) * PER_PAGE,
    currentPage * PER_PAGE,
  );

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
        <ErrorState
          error={participants.error}
          onRetry={
            participants.error.status === 403 || participants.error.status === 404
              ? undefined
              : participants.retry
          }
        />
      )}

      {participants.status === 'loading' && (
        <SkeletonGroup label="Se încarcă participanții" className="grid gap-3">
          {Array.from({ length: 5 }, (_, i) => (
            <div
              key={i}
              className="grid gap-2 rounded-[16px] border border-border bg-card p-4 sm:grid-cols-4"
            >
              <Skeleton className="h-5 w-28" />
              <Skeleton className="h-5 w-28" />
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-5 w-32" />
            </div>
          ))}
        </SkeletonGroup>
      )}

      {participants.status === 'success' && activeParticipants.length === 0 && (
        <div className="rounded-[16px] border border-border bg-card p-6">
          <p className="type-h3">Încă nu s-a înscris nimeni.</p>
        </div>
      )}

      {participants.status === 'success' && activeParticipants.length > 0 && (
        <div className="grid gap-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <Field className="w-full max-w-[420px]">
              <FieldLabel>Caută după nume sau email</FieldLabel>
              <Input
                type="search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="ex. Popescu sau ana@student.ro"
              />
            </Field>
            <div className="grid gap-0.5 text-left sm:text-right">
              <p className="font-mono text-sm font-medium text-foreground">
                Total înscriși: {activeParticipants.length}
              </p>
              {normalizedQuery && (
                <p className="font-mono text-xs text-muted-foreground">
                  Rezultate afișate: {filteredParticipants.length}
                </p>
              )}
            </div>
          </div>

          {filteredParticipants.length === 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-[16px] border border-border bg-card p-6">
              <p className="text-muted-foreground">
                Niciun participant nu corespunde căutării "{search.trim()}".
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setSearch('');
                  setPage(1);
                }}
              >
                Resetează căutarea
              </Button>
            </div>
          ) : (
            <>
              <div className="overflow-x-auto rounded-[16px] border border-border bg-card">
                <table className="w-full min-w-[640px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-border">
                      <th
                        scope="col"
                        className="type-label px-4 py-3 font-medium text-muted-foreground"
                      >
                        Prenume
                      </th>
                      <th
                        scope="col"
                        className="type-label px-4 py-3 font-medium text-muted-foreground"
                      >
                        Nume
                      </th>
                      <th
                        scope="col"
                        className="type-label px-4 py-3 font-medium text-muted-foreground"
                      >
                        Email
                      </th>
                      <th
                        scope="col"
                        className="type-label px-4 py-3 font-medium text-muted-foreground"
                      >
                        Data înscrierii
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginatedParticipants.map((p) => {
                      const { firstName, lastName } = getParticipantNames(p);
                      return (
                        <tr key={p.ticketId} className="border-b border-border last:border-b-0">
                          <td className="px-4 py-3 font-semibold">{firstName || '-'}</td>
                          <td className="px-4 py-3 font-semibold">{lastName || '-'}</td>
                          <td className="px-4 py-3 text-muted-foreground">{p.email || '-'}</td>
                          <td className="px-4 py-3 font-mono whitespace-nowrap">
                            {formatRegistrationDate(p.purchasedAt)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <Pagination
                currentPage={currentPage}
                totalPages={totalPages}
                onPageChange={setPage}
                ariaLabel="Paginare participanți"
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}
