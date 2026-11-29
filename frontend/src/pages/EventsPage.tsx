import { MagnifyingGlass } from '@phosphor-icons/react';
import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router';
import { eventsApi } from '@/api/endpoints';
import { EventCard } from '@/components/EventCard';
import { ErrorState } from '@/components/PageState';
import { EventGridSkeleton } from '@/components/Skeletons';
import { Seo } from '@/components/Seo';
import { Button } from '@/components/ui/button';
import { Field, FieldLabel, Input } from '@/components/ui/field';
import { Select, SelectItem } from '@/components/ui/select';
import { useFetch } from '@/hooks/useFetch';
import { CATEGORY_LABELS, PERIOD_LABELS } from '@/lib/format';
import { cn } from '@/lib/utils';
import { EVENT_CATEGORIES, EVENT_PERIODS, type EventCategory, type EventPeriod } from '@/types/api';

const PER_PAGE = 12;

function isCategory(value: string | null): value is EventCategory {
  return EVENT_CATEGORIES.includes(value as EventCategory);
}

function isPeriod(value: string | null): value is EventPeriod {
  return EVENT_PERIODS.includes(value as EventPeriod);
}

export function EventsPage() {
  const [params, setParams] = useSearchParams();
  const rawCategory = params.get('category');
  const category = isCategory(rawCategory) ? rawCategory : undefined;
  const rawPeriod = params.get('period');
  const period: EventPeriod = isPeriod(rawPeriod) ? rawPeriod : 'any';
  const q = params.get('q') ?? '';
  const rawPage = Number(params.get('page'));
  const page = Number.isInteger(rawPage) && rawPage > 0 ? rawPage : 1;
  const [query, setQuery] = useState(q);
  const [prevQ, setPrevQ] = useState(q);
  if (prevQ !== q) {
    setPrevQ(q);
    setQuery(q);
  }

  const events = useFetch(
    () =>
      eventsApi.list({
        category,
        period: period === 'any' ? undefined : period,
        q: q || undefined,
      }),
    `${category ?? ''}|${period}|${q}`,
  );

  const update = (next: {
    category?: EventCategory;
    period?: EventPeriod;
    q?: string;
    page?: number;
  }) => {
    const p = new URLSearchParams();
    if (next.category) p.set('category', next.category);
    if (next.period && next.period !== 'any') p.set('period', next.period);
    if (next.q) p.set('q', next.q);
    if (next.page && next.page > 1) p.set('page', String(next.page));
    setParams(p, { replace: true });
  };

  const onSearch = (e: FormEvent) => {
    e.preventDefault();
    update({ category, period, q: query.trim(), page: 1 });
  };

  const hasActiveFilters = Boolean(category || period !== 'any' || q);

  const totalPages =
    events.status === 'success' ? Math.max(1, Math.ceil(events.data.length / PER_PAGE)) : 1;
  const currentPage = Math.min(page, totalPages);
  const paginatedEvents =
    events.status === 'success'
      ? events.data.slice((currentPage - 1) * PER_PAGE, currentPage * PER_PAGE)
      : [];

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <Seo
        title={category ? `${CATEGORY_LABELS[category]} for students` : 'Student events'}
        description={
          category
            ? `${CATEGORY_LABELS[category]} for students in Cluj-Napoca. See dates, venues and prices, and get your ticket on UniConnect.`
            : 'Every upcoming student event in Cluj-Napoca: concerts, hackathons, career fairs, parties and more. Buy tickets in a few taps.'
        }
      />
      <p className="type-label mb-4 text-primary-text">All events</p>
      <h1 className="type-h1 mb-8">What's on.</h1>

      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end">
        <form role="search" onSubmit={onSearch} className="flex min-w-0 flex-1 items-end gap-2">
          <Field className="min-w-0 flex-1">
            <FieldLabel className="sr-only">Search events</FieldLabel>
            <Input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by name or venue"
              enterKeyHint="search"
            />
          </Field>
          <Button
            type="submit"
            variant="secondary"
            size="icon"
            aria-label="Search"
            className="size-12 shrink-0"
          >
            <MagnifyingGlass />
          </Button>
        </form>

        <Field className="sm:w-52">
          <FieldLabel className="sr-only">Perioadă</FieldLabel>
          <Select
            value={period}
            onValueChange={(value) => {
              if (isPeriod(value)) {
                update({ category, period: value, q, page: 1 });
              }
            }}
            placeholder={PERIOD_LABELS.any}
          >
            {EVENT_PERIODS.map((p) => (
              <SelectItem key={p} value={p}>
                {PERIOD_LABELS[p]}
              </SelectItem>
            ))}
          </Select>
        </Field>
      </div>

      <div
        role="group"
        aria-label="Filter by category"
        className="-mx-4 mb-8 flex gap-2 overflow-x-auto px-4 pb-2 md:mx-0 md:flex-wrap md:px-0"
      >
        {[undefined, ...EVENT_CATEGORIES].map((c) => {
          const active = c === category;
          return (
            <button
              key={c ?? 'all'}
              type="button"
              aria-pressed={active}
              onClick={() => update({ category: c, period, q, page: 1 })}
              className={cn(
                'min-h-10 shrink-0 rounded-full border-[1.5px] px-4 text-sm font-semibold transition-colors duration-150',
                active
                  ? 'border-secondary bg-secondary text-secondary-foreground'
                  : 'border-input hover:bg-accent',
              )}
            >
              {c ? CATEGORY_LABELS[c] : 'All'}
            </button>
          );
        })}
      </div>

      {events.status === 'error' && <ErrorState error={events.error} onRetry={events.retry} />}
      {events.status === 'loading' && <EventGridSkeleton />}
      {events.status === 'success' &&
        (events.data.length === 0 ? (
          <div className="grid justify-items-start gap-4 rounded-[16px] border border-border bg-card p-6">
            <p className="font-semibold">Niciun eveniment găsit</p>
            <p className="text-sm text-muted-foreground">
              Încearcă o altă categorie, o altă perioadă sau șterge căutarea.
            </p>
            {hasActiveFilters && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setQuery('');
                  update({});
                }}
              >
                Resetează filtrele
              </Button>
            )}
          </div>
        ) : (
          <>
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {paginatedEvents.map((e) => (
                <li key={e.id} className="grid">
                  <EventCard event={e} />
                </li>
              ))}
            </ul>

            <nav
              aria-label="Paginare evenimente"
              className="mt-8 flex items-center justify-center gap-4"
            >
              <Button
                variant="outline"
                size="sm"
                disabled={currentPage <= 1}
                onClick={() => update({ category, period, q, page: currentPage - 1 })}
              >
                Înapoi
              </Button>
              <span className="text-sm font-medium">
                Pagina {currentPage} din {totalPages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={currentPage >= totalPages}
                onClick={() => update({ category, period, q, page: currentPage + 1 })}
              >
                Înainte
              </Button>
            </nav>
          </>
        ))}
    </div>
  );
}
