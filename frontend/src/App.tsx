import { ArrowRight } from '@phosphor-icons/react';
import { lazy, Suspense, type ReactNode } from 'react';
import {
  createBrowserRouter,
  Link,
  Navigate,
  Outlet,
  RouterProvider,
  ScrollRestoration,
  useLocation,
} from 'react-router';
import { USE_MOCKS } from '@/api/client';
import { Seo } from '@/components/Seo';
import { PageSkeleton } from '@/components/Skeletons';
import { SiteFooter } from '@/components/SiteFooter';
import { SiteHeader } from '@/components/SiteHeader';
import { Button } from '@/components/ui/button';
import { AuthProvider } from '@/components/AuthProvider';
import { FavoritesProvider } from '@/components/FavoritesProvider';
import { useAuth } from '@/hooks/useAuth';
import { EventsPage } from '@/pages/EventsPage';
import { HomePage } from '@/pages/HomePage';
import type { UserRole } from '@/types/api';

// Home and the event list load up front; pages with forms, QR codes or organizer
// tools load on demand so the first visit stays light.
const EventDetailPage = lazy(() =>
  import('@/pages/EventDetailPage').then((m) => ({ default: m.EventDetailPage })),
);
const LoginPage = lazy(() => import('@/pages/AuthPages').then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() =>
  import('@/pages/AuthPages').then((m) => ({ default: m.RegisterPage })),
);
const VerifyEmailPage = lazy(() =>
  import('@/pages/VerifyEmailPage').then((m) => ({ default: m.VerifyEmailPage })),
);
const TicketsPage = lazy(() =>
  import('@/pages/TicketsPage').then((m) => ({ default: m.TicketsPage })),
);
const FavoritesPage = lazy(() =>
  import('@/pages/FavoritesPage').then((m) => ({ default: m.FavoritesPage })),
);
const ProfilePage = lazy(() => import('@/pages/ProfilePage'));
const AdminPage = lazy(() => import('@/pages/AdminPage').then((m) => ({ default: m.AdminPage })));
const AdminRequestsPage = lazy(() =>
  import('@/pages/AdminRequestsPage').then((m) => ({ default: m.AdminRequestsPage })),
);
const AdminUsersPage = lazy(() =>
  import('@/pages/AdminUsersPage').then((m) => ({ default: m.AdminUsersPage })),
);
const CalendarPage = lazy(() =>
  import('@/pages/CalendarPage').then((m) => ({ default: m.CalendarPage })),
);
const OrganizerDashboardPage = lazy(() =>
  import('@/pages/organizer/OrganizerDashboardPage').then((m) => ({
    default: m.OrganizerDashboardPage,
  })),
);
const CreateEventPage = lazy(() =>
  import('@/pages/organizer/EventFormPage').then((m) => ({ default: m.CreateEventPage })),
);
const EditEventPage = lazy(() =>
  import('@/pages/organizer/EventFormPage').then((m) => ({ default: m.EditEventPage })),
);
const ParticipantsPage = lazy(() =>
  import('@/pages/organizer/ParticipantsPage').then((m) => ({ default: m.ParticipantsPage })),
);
const ScanTicketsPage = lazy(() =>
  import('@/pages/organizer/ScanTicketsPage').then((m) => ({ default: m.ScanTicketsPage })),
);
const StatsPage = lazy(() =>
  import('@/pages/organizer/StatsPage').then((m) => ({ default: m.StatsPage })),
);

function Layout() {
  return (
    <div className="flex min-h-dvh flex-col">
      {USE_MOCKS && (
        <p className="bg-secondary px-4 py-1.5 text-center font-mono text-xs tracking-[0.06em] text-secondary-foreground uppercase">
          Mock data / VITE_USE_MOCKS=true
        </p>
      )}
      <SiteHeader />
      <main className="flex-1">
        <Suspense fallback={<PageSkeleton />}>
          <Outlet />
        </Suspense>
      </main>
      <SiteFooter />
      <ScrollRestoration />
    </div>
  );
}

/** Sends logged-out users to /login (and back afterwards); optionally checks the role. */
function RequireAuth({ role, children }: { role?: UserRole; children: ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();
  if (user === undefined) return <PageSkeleton />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (role && user.role !== role && user.role !== 'admin') {
    return (
      <div className="mx-auto grid max-w-[1200px] justify-items-start gap-4 px-4 py-16 md:px-8">
        <h1 className="type-h2">Organizer accounts only.</h1>
        <p className="max-w-[50ch] text-muted-foreground">
          This area is for student organizations that run events. Create an organizer account to
          publish events.
        </p>
        <Button asChild>
          <Link to="/events">
            Back to events <ArrowRight />
          </Link>
        </Button>
      </div>
    );
  }
  return children;
}

function NotFoundPage() {
  return (
    <div className="mx-auto grid max-w-[1200px] justify-items-start gap-6 px-4 py-20 md:px-8">
      <Seo title="Page not found" noindex />
      <p className="type-label text-primary-text">404</p>
      <h1 className="type-h1">Nothing on this stage.</h1>
      <Button asChild>
        <Link to="/">
          Go home <ArrowRight />
        </Link>
      </Button>
    </div>
  );
}

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/events', element: <EventsPage /> },
      { path: '/events/:slug', element: <EventDetailPage /> },
      { path: '/calendar', element: <CalendarPage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/verify-email', element: <VerifyEmailPage /> },
      {
        path: '/account/tickets',
        element: (
          <RequireAuth>
            <TicketsPage />
          </RequireAuth>
        ),
      },
      {
        path: '/favorites',
        element: (
          <RequireAuth>
            <FavoritesPage />
          </RequireAuth>
        ),
      },
      {
        path: '/account/favorites',
        element: <Navigate to="/favorites" replace />,
      },
      {
        path: '/profile',
        element: (
          <RequireAuth>
            <ProfilePage />
          </RequireAuth>
        ),
      },
      {
        path: '/organizer',
        element: (
          <RequireAuth role="organizer">
            <OrganizerDashboardPage />
          </RequireAuth>
        ),
      },
      {
        path: '/organizer/events/new',
        element: (
          <RequireAuth role="organizer">
            <CreateEventPage />
          </RequireAuth>
        ),
      },
      {
        path: '/organizer/events/:id/edit',
        element: (
          <RequireAuth role="organizer">
            <EditEventPage />
          </RequireAuth>
        ),
      },
      {
        path: '/organizer/events/:id/participants',
        element: (
          <RequireAuth role="organizer">
            <ParticipantsPage />
          </RequireAuth>
        ),
      },
      {
        path: '/organizer/events/:id/scan',
        element: (
          <RequireAuth role="organizer">
            <ScanTicketsPage />
          </RequireAuth>
        ),
      },
      {
        path: '/organizer/statistici',
        element: (
          <RequireAuth role="organizer">
            <StatsPage />
          </RequireAuth>
        ),
      },
      {
        path: '/admin',
        element: (
          <RequireAuth role="admin">
            <AdminPage />
          </RequireAuth>
        ),
      },
      {
        path: '/admin/cereri',
        element: (
          <RequireAuth role="admin">
            <AdminRequestsPage />
          </RequireAuth>
        ),
      },
      {
        path: '/admin/utilizatori',
        element: (
          <RequireAuth role="admin">
            <AdminUsersPage />
          </RequireAuth>
        ),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);

export default function App() {
  return (
    <AuthProvider>
      <FavoritesProvider>
        <RouterProvider router={router} />
      </FavoritesProvider>
    </AuthProvider>
  );
}
