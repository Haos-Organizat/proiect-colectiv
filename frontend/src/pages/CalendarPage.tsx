import { CaretLeft, CaretRight } from '@phosphor-icons/react';
import { Link, useSearchParams } from 'react-router';
import { eventsApi } from '@/api/endpoints';
import { ErrorState, LoadingText } from '@/components/PageState';
import { Seo } from '@/components/Seo';
import { Button } from '@/components/ui/button';
import { useFetch } from '@/hooks/useFetch';
import { formatTime } from '@/lib/format';
import { cn } from '@/lib/utils';
import type { EventSummary } from '@/types/api';

const TIME_ZONE = 'Europe/Bucharest';
const WEEKDAYS = ['Lun', 'Mar', 'Mie', 'Joi', 'Vin', 'Sâm', 'Dum'];
const MONTH_RE = /^(\d{4})-(0[1-9]|1[0-2])$/;

/** "2026-12-04": the calendar day of a moment, in Romanian time. */
const DAY_KEY = new Intl.DateTimeFormat('en-CA', {
  timeZone: TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});
const MONTH_LABEL = new Intl.DateTimeFormat('ro-RO', {
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
});
const DAY_LABEL = new Intl.DateTimeFormat('ro-RO', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  timeZone: 'UTC',
});

type Month = { year: number; month: number }; // month: 1–12

function dayKey(date: Date) {
  return DAY_KEY.format(date);
}

function monthParam({ year, month }: Month) {
  return `${year}-${String(month).padStart(2, '0')}`;
}

function parseMonth(value: string | null): Month | null {
  const match = value ? MONTH_RE.exec(value) : null;
  return match ? { year: Number(match[1]), month: Number(match[2]) } : null;
}

function currentMonth(): Month {
  const [year, month] = dayKey(new Date()).split('-').map(Number);
  return { year, month };
}

function addMonths({ year, month }: Month, delta: number): Month {
  const index = year * 12 + (month - 1) + delta;
  return { year: Math.floor(index / 12), month: (index % 12) + 1 };
}

/** The 5 or 6 weeks (Monday to Sunday) that cover the month, as UTC dates. */
function monthGrid({ year, month }: Month) {
  const first = new Date(Date.UTC(year, month - 1, 1));
  const offset = (first.getUTCDay() + 6) % 7; // 0 = Monday
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const cells = Math.ceil((offset + daysInMonth) / 7) * 7;
  return Array.from(
    { length: cells },
    (_, i) => new Date(Date.UTC(year, month - 1, 1 - offset + i)),
  );
}

function utcKey(date: Date) {
  return date.toISOString().slice(0, 10);
}

/** #28 Calendar cu evenimente: vedere lunară, cu navigare între luni. */
export function CalendarPage() {
  const [params, setParams] = useSearchParams();
  const month = parseMonth(params.get('luna')) ?? currentMonth();
  const today = dayKey(new Date());

  // The list endpoint already leaves out cancelled events.
  const events = useFetch(() => eventsApi.list(), 'calendar-events');

  const goTo = (target: Month) => setParams({ luna: monthParam(target) });

  const byDay = new Map<string, EventSummary[]>();
  if (events.status === 'success') {
    const sorted = [...events.data].sort((a, b) => a.startsAt.localeCompare(b.startsAt));
    for (const event of sorted) {
      const key = dayKey(new Date(event.startsAt));
      byDay.set(key, [...(byDay.get(key) ?? []), event]);
    }
  }

  const days = monthGrid(month);
  const prefix = monthParam(month);
  const daysWithEvents = days.filter((d) => utcKey(d).startsWith(prefix) && byDay.has(utcKey(d)));
  const title = MONTH_LABEL.format(new Date(Date.UTC(month.year, month.month - 1, 1)));

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <Seo title="Calendar" />
      <p className="type-label mb-4 text-primary-text">Calendar</p>

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="type-h2 first-letter:uppercase">{title}</h1>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label="Luna anterioară"
            onClick={() => goTo(addMonths(month, -1))}
          >
            <CaretLeft />
          </Button>
          <Button type="button" variant="outline" onClick={() => goTo(currentMonth())}>
            Azi
          </Button>
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label="Luna următoare"
            onClick={() => goTo(addMonths(month, 1))}
          >
            <CaretRight />
          </Button>
        </div>
      </div>

      {events.status === 'loading' ? (
        <LoadingText>Se încarcă evenimentele</LoadingText>
      ) : events.status === 'error' ? (
        <ErrorState error={events.error} onRetry={events.retry} />
      ) : (
        <>
          {/* Calculator: grila lunii. */}
          <div className="hidden overflow-hidden rounded-[16px] border border-border bg-card md:block">
            <div className="grid grid-cols-7 border-b border-border">
              {WEEKDAYS.map((d) => (
                <div key={d} className="type-label p-3 text-muted-foreground">
                  {d}
                </div>
              ))}
            </div>
            <div className="grid grid-cols-7">
              {days.map((date) => {
                const key = utcKey(date);
                const inMonth = key.startsWith(prefix);
                const dayEvents = byDay.get(key) ?? [];
                return (
                  <div
                    key={key}
                    className={cn(
                      'min-h-28 min-w-0 border-r border-b border-border p-2 [&:nth-child(7n)]:border-r-0',
                      !inMonth && 'bg-muted/40',
                    )}
                  >
                    <span
                      className={cn(
                        'mb-1 inline-flex size-7 items-center justify-center rounded-full text-sm',
                        !inMonth && 'text-muted-foreground',
                        key === today && 'bg-primary font-semibold text-primary-foreground',
                      )}
                    >
                      {date.getUTCDate()}
                    </span>
                    <ul className="grid grid-cols-1 gap-1">
                      {dayEvents.map((e) => (
                        <li key={e.id}>
                          <Link
                            to={`/events/${e.slug}`}
                            title={e.title}
                            className="block truncate rounded-md bg-muted px-2 py-1 text-xs hover:bg-foreground hover:text-background"
                          >
                            <span className="font-mono">{formatTime(e.startsAt)}</span> {e.title}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Telefon: doar zilele cu evenimente, ca listă. */}
          <div className="md:hidden">
            {daysWithEvents.length > 0 && (
              <ul className="grid gap-4">
                {daysWithEvents.map((date) => {
                  const key = utcKey(date);
                  return (
                    <li key={key} className="rounded-[16px] border border-border bg-card p-4">
                      <h2
                        className={cn(
                          'mb-2 font-semibold first-letter:uppercase',
                          key === today && 'text-primary-text',
                        )}
                      >
                        {DAY_LABEL.format(date)}
                        {key === today && ' (azi)'}
                      </h2>
                      <ul className="grid gap-2">
                        {(byDay.get(key) ?? []).map((e) => (
                          <li key={e.id}>
                            <Link
                              to={`/events/${e.slug}`}
                              className="flex gap-3 underline-offset-4 hover:underline"
                            >
                              <span className="font-mono text-sm">{formatTime(e.startsAt)}</span>
                              <span>{e.title}</span>
                            </Link>
                          </li>
                        ))}
                      </ul>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {daysWithEvents.length === 0 && (
            <p className="mt-6 text-muted-foreground">Nu sunt evenimente în luna aceasta.</p>
          )}
        </>
      )}
    </div>
  );
}
