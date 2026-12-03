import { ArrowLeft, ChartBar } from '@phosphor-icons/react';
import { Link } from 'react-router';
import { organizerApi } from '@/api/endpoints';
import { ErrorState } from '@/components/PageState';
import { Seo } from '@/components/Seo';
import { OrganizerRowSkeleton, SkeletonGroup } from '@/components/Skeletons';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/hooks/useAuth';
import { useFetch } from '@/hooks/useFetch';
import { formatDateTime } from '@/lib/format';
import { cn } from '@/lib/utils';
import type { EventAttendance, OrganizerStats } from '@/types/api';

/*
 * KAN-63 (#45) Statistici de prezență pentru organizator.
 * Registered = valid or used tickets (cancelled registrations are not counted),
 * present = tickets scanned at the door. Cancelled events are left out by the API.
 */

const percent = (rate: number) => `${Math.round(rate * 100)}%`;

/** "45 din 60 au venit (75%)", or why there is no rate yet. */
function attendanceText(e: EventAttendance) {
  if (!e.hasTakenPlace) return 'Nu a avut loc încă';
  if (e.attendanceRate === null) return 'Fără înscriși';
  return `${e.present} din ${e.registered} au venit (${percent(e.attendanceRate)})`;
}

export function StatsPage() {
  const { user } = useAuth();
  const stats = useFetch(() => organizerApi.stats(), 'organizer-stats');

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <Seo title="Statistici de prezență" noindex />
      <Button variant="ghost" size="sm" asChild className="mb-6 -ml-3">
        <Link to="/organizer">
          <ArrowLeft /> Evenimentele mele
        </Link>
      </Button>
      <p className="type-label mb-4 text-primary-text">
        {user?.role === 'admin' ? 'Admin / toți organizatorii' : 'Organizer'}
      </p>
      <h1 className="type-h1 mb-8">Statistici de prezență.</h1>

      {stats.status === 'error' && <ErrorState error={stats.error} onRetry={stats.retry} />}
      {stats.status === 'loading' && (
        <SkeletonGroup label="Se încarcă statisticile" className="grid gap-3">
          <OrganizerRowSkeleton />
          <OrganizerRowSkeleton />
        </SkeletonGroup>
      )}
      {stats.status === 'success' &&
        (stats.data.events.length === 0 ? (
          <div className="grid justify-items-start gap-4 rounded-[16px] border border-border bg-card p-6">
            <p className="type-h3">Încă nu ai statistici.</p>
            <p className="text-muted-foreground">
              Când creezi evenimente și se înscrie lumea la ele, înscrierile și prezența apar aici.
            </p>
          </div>
        ) : (
          <StatsContent stats={stats.data} />
        ))}
    </div>
  );
}

function StatsContent({ stats }: { stats: OrganizerStats }) {
  const { totals, events } = stats;
  return (
    <>
      <dl className="mb-10 grid grid-cols-1 border-y border-border sm:grid-cols-3">
        <Total label="Evenimente organizate" value={String(totals.events)} />
        <Total
          label="Total participanți înscriși"
          value={totals.registered.toLocaleString('ro-RO')}
        />
        <Total
          label="Rata medie de prezență"
          value={
            totals.averageAttendanceRate === null ? '-' : percent(totals.averageAttendanceRate)
          }
          hint={totals.averageAttendanceRate === null ? 'Apare după primul eveniment' : undefined}
        />
      </dl>

      <section aria-labelledby="chart-title" className="mb-12">
        <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
          <h2 id="chart-title" className="type-h3 flex items-center gap-2">
            <ChartBar aria-hidden className="size-6" /> Înscriși și prezenți
          </h2>
          <Legend />
        </div>
        <AttendanceChart events={events} />
      </section>

      <section aria-labelledby="table-title">
        <h2 id="table-title" className="type-h3 mb-5">
          Pe fiecare eveniment
        </h2>
        <AttendanceTable events={events} />
      </section>
    </>
  );
}

function Total({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="grid content-start gap-1 border-b border-border py-5 last:border-b-0 sm:border-r sm:border-b-0 sm:pr-3 sm:last:border-r-0 sm:[&:not(:first-child)]:pl-6">
      <dt className="type-label text-muted-foreground">{label}</dt>
      <dd className="font-display text-3xl font-black md:text-4xl">{value}</dd>
      {hint && <dd className="text-sm text-muted-foreground">{hint}</dd>}
    </div>
  );
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-4 text-sm" aria-label="Legendă">
      <li className="flex items-center gap-2">
        <span aria-hidden className="size-3 rounded-[3px] bg-chart-registered" /> Înscriși
      </li>
      <li className="flex items-center gap-2">
        <span aria-hidden className="size-3 rounded-[3px] bg-chart-present" /> Prezenți
      </li>
    </ul>
  );
}

/**
 * Horizontal grouped bars: one pair per event, on one shared scale (the largest
 * registration count), so events compare against each other. Bars are thin, anchored
 * at the left baseline with a rounded data end, 2px apart. Every value is also in
 * the table below, and each row explains itself on hover or keyboard focus.
 */
function AttendanceChart({ events }: { events: EventAttendance[] }) {
  const max = Math.max(1, ...events.map((e) => e.registered));
  const width = (n: number) => `${(n / max) * 100}%`;

  return (
    <ol className="grid gap-5 rounded-[16px] border border-border bg-card p-4 md:p-6">
      {events.map((e) => (
        <li
          key={e.id}
          tabIndex={0}
          aria-label={`${e.title}: ${e.registered} înscriși, ${attendanceText(e)}`}
          className="group relative grid gap-2 rounded-[10px] outline-none focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring md:grid-cols-[minmax(0,220px)_minmax(0,1fr)] md:items-center md:gap-6"
        >
          <div className="min-w-0">
            <p className="truncate font-semibold">{e.title}</p>
            <p className="font-mono text-xs text-muted-foreground">{formatDateTime(e.startsAt)}</p>
          </div>
          <div aria-hidden className="grid gap-[2px]">
            <Bar width={width(e.registered)} value={e.registered} className="bg-chart-registered" />
            {e.hasTakenPlace ? (
              <Bar width={width(e.present)} value={e.present} className="bg-chart-present" />
            ) : (
              <p className="h-3 text-xs leading-3 text-muted-foreground">Nu a avut loc încă</p>
            )}
          </div>
          <span
            role="tooltip"
            className="pointer-events-none absolute right-0 -top-2 z-10 hidden -translate-y-full rounded-[10px] border border-border bg-popover px-3 py-2 text-sm text-popover-foreground shadow-[0_10px_30px_-10px_rgb(0_0_0/0.35)] group-hover:block group-focus-visible:block"
          >
            <span className="font-semibold">{e.registered} înscriși</span>
            {' / '}
            {attendanceText(e)}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Bar({ width, value, className }: { width: string; value: number; className: string }) {
  return (
    <div className="flex items-center gap-2">
      <div
        className={cn('h-3 min-w-[2px] rounded-r-[4px]', className)}
        style={{ width: value === 0 ? '2px' : width }}
      />
      <span className="font-mono text-xs text-muted-foreground">{value}</span>
    </div>
  );
}

function AttendanceTable({ events }: { events: EventAttendance[] }) {
  return (
    <div className="overflow-x-auto rounded-[16px] border border-border bg-card">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead>
          <tr className="border-b border-border">
            {['Eveniment', 'Data', 'Locuri', 'Înscriși', 'Prezenți', 'Prezență'].map((h) => (
              <th
                key={h}
                scope="col"
                className="type-label px-4 py-3 font-medium text-muted-foreground"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {events.map((e) => (
            <tr key={e.id} className="border-b border-border last:border-b-0">
              <th scope="row" className="px-4 py-3 font-semibold">
                {e.title}
              </th>
              <td className="px-4 py-3 font-mono">{formatDateTime(e.startsAt)}</td>
              <td className="px-4 py-3 font-mono">{e.capacity}</td>
              <td className="px-4 py-3 font-mono">{e.registered}</td>
              <td className="px-4 py-3 font-mono">{e.hasTakenPlace ? e.present : '-'}</td>
              <td className="px-4 py-3">{attendanceText(e)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
