import { ArrowLeft } from '@phosphor-icons/react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import {
  flaskAdminUsers,
  type AdminUser,
  type AdminUserRole,
  type AdminUserStatus,
} from '@/api/flask';
import { ErrorState, FormAlert, LoadingText } from '@/components/PageState';
import { Pagination } from '@/components/Pagination';
import { Seo } from '@/components/Seo';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Field, FieldLabel, Input } from '@/components/ui/field';
import { useAuth } from '@/hooks/useAuth';
import { useFetch } from '@/hooks/useFetch';
import { cn } from '@/lib/utils';

const PER_PAGE = 20;

const ROLE_FILTERS: { value: AdminUserRole | ''; label: string }[] = [
  { value: '', label: 'Toți' },
  { value: 'participant', label: 'Participanți' },
  { value: 'organizator', label: 'Organizatori' },
  { value: 'admin', label: 'Admini' },
];

const ROLE_LABELS: Record<AdminUserRole, string> = {
  participant: 'Participant',
  organizator: 'Organizator',
  admin: 'Admin',
};

const DATE_FORMAT = new Intl.DateTimeFormat('ro-RO', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: 'Europe/Bucharest',
});

/** #41 Lista utilizatori: căutare, filtru după rol, dezactivare și reactivare. */
export function AdminUsersPage() {
  const { user: me } = useAuth();
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [role, setRole] = useState<AdminUserRole | ''>('');
  const [page, setPage] = useState(1);
  // Statusurile schimbate pe pagină, ca rândul să se actualizeze fără reîncărcarea listei.
  const [changed, setChanged] = useState<Record<string, AdminUserStatus>>({});

  // Căutăm abia după ce utilizatorul s-a oprit din scris.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const trimmed = search.trim();
      if (trimmed !== query) {
        setQuery(trimmed);
        setPage(1);
      }
    }, 300);
    return () => window.clearTimeout(timer);
  }, [search, query]);

  const users = useFetch(() => flaskAdminUsers.list(query, role), `admin-users-${role}-${query}`);

  const totalPages =
    users.status === 'success' ? Math.max(1, Math.ceil(users.data.length / PER_PAGE)) : 1;
  const currentPage = Math.min(page, totalPages);
  const paginatedUsers =
    users.status === 'success'
      ? users.data.slice((currentPage - 1) * PER_PAGE, currentPage * PER_PAGE)
      : [];

  return (
    <div className="mx-auto grid max-w-[1200px] gap-6 px-4 py-16 md:px-8">
      <Seo title="Utilizatori" noindex />
      <Link
        to="/admin"
        className="flex items-center gap-1.5 text-sm font-semibold underline-offset-4 hover:underline"
      >
        <ArrowLeft aria-hidden /> Înapoi la panou
      </Link>
      <h1 className="type-h2">Utilizatori</h1>

      <div className="grid gap-4 md:grid-cols-[minmax(0,420px)_1fr] md:items-end">
        <Field>
          <FieldLabel>Caută după nume sau email</FieldLabel>
          <Input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="ex. Popescu sau ana@student.ro"
          />
        </Field>
        <div role="group" aria-label="Filtrează după rol" className="flex flex-wrap gap-2">
          {ROLE_FILTERS.map((f) => (
            <Button
              key={f.value || 'toti'}
              type="button"
              size="sm"
              variant={f.value === role ? 'primary' : 'outline'}
              aria-pressed={f.value === role}
              onClick={() => {
                setRole(f.value);
                setPage(1);
              }}
            >
              {f.label}
            </Button>
          ))}
        </div>
      </div>

      {users.status === 'loading' ? (
        <LoadingText>Se încarcă utilizatorii</LoadingText>
      ) : users.status === 'error' ? (
        <ErrorState error={users.error} onRetry={users.retry} />
      ) : users.data.length === 0 ? (
        <p className="rounded-[16px] border border-border bg-card p-6 text-muted-foreground">
          Nu am găsit niciun utilizator.
        </p>
      ) : (
        <>
          <div className="overflow-x-auto rounded-[16px] border border-border bg-card">
            <table className="w-full min-w-[900px] border-collapse text-left text-sm">
              <thead className="text-muted-foreground">
                <tr className="border-b border-border">
                  <th scope="col" className="p-4 font-semibold">
                    Nume și prenume
                  </th>
                  <th scope="col" className="p-4 font-semibold">
                    Email
                  </th>
                  <th scope="col" className="p-4 font-semibold">
                    Rol
                  </th>
                  <th scope="col" className="p-4 font-semibold">
                    Status
                  </th>
                  <th scope="col" className="p-4 font-semibold">
                    Data înregistrării
                  </th>
                  <th scope="col" className="p-4 font-semibold">
                    Acțiune
                  </th>
                </tr>
              </thead>
              <tbody>
                {paginatedUsers.map((u) => (
                  <UserRow
                    key={u.id}
                    user={{ ...u, status: changed[u.id] ?? u.status }}
                    isMe={u.id === me?.id}
                    onChanged={(status) => setChanged((c) => ({ ...c, [u.id]: status }))}
                  />
                ))}
              </tbody>
            </table>
          </div>

          <Pagination
            currentPage={currentPage}
            totalPages={totalPages}
            onPageChange={setPage}
            ariaLabel="Paginare utilizatori"
          />
        </>
      )}
    </div>
  );
}

function UserRow({
  user: u,
  isMe,
  onChanged,
}: {
  user: AdminUser;
  isMe: boolean;
  onChanged: (status: AdminUserStatus) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');

  const save = async (status: AdminUserStatus) => {
    setSending(true);
    setError('');
    try {
      const updated = await flaskAdminUsers.setStatus(u.id, status);
      onChanged(updated.status);
      setConfirming(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'A apărut o eroare, încearcă din nou.');
    } finally {
      setSending(false);
    }
  };

  const active = u.status === 'activ';
  const cell = 'p-4 align-top';

  return (
    <tr className="border-b border-border last:border-b-0">
      <td className={cn(cell, 'font-semibold')}>
        {u.name || '—'}
        {isMe && <span className="ml-2 font-normal text-muted-foreground">(tu)</span>}
      </td>
      <td className={cell}>{u.email}</td>
      <td className={cell}>{ROLE_LABELS[u.role]}</td>
      <td className={cell}>
        <Badge variant={active ? 'success' : 'muted'}>{active ? 'Activ' : 'Inactiv'}</Badge>
      </td>
      <td className={cn(cell, 'whitespace-nowrap')}>
        {u.createdAt ? DATE_FORMAT.format(new Date(u.createdAt)) : '—'}
      </td>
      <td className={cn(cell, 'min-w-[240px]')}>
        {u.role === 'admin' ? (
          <span className="text-muted-foreground">—</span>
        ) : (
          <div className="grid gap-2">
            {!active ? (
              <div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={sending}
                  onClick={() => save('activ')}
                >
                  {sending ? 'Se reactivează...' : 'Reactivează'}
                </Button>
              </div>
            ) : confirming ? (
              <div className="grid gap-2">
                <p className="font-medium">
                  Dezactivezi contul? {u.name || 'Utilizatorul'} nu se va mai putea loga.
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="destructive"
                    disabled={sending}
                    onClick={() => save('inactiv')}
                  >
                    {sending ? 'Se dezactivează...' : 'Da, dezactivează'}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setConfirming(false)}
                  >
                    Renunță
                  </Button>
                </div>
              </div>
            ) : (
              <div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setConfirming(true)}
                >
                  Dezactivează
                </Button>
              </div>
            )}
            {error && <FormAlert>{error}</FormAlert>}
          </div>
        )}
      </td>
    </tr>
  );
}
