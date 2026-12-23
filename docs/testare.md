# Testare (#52)

## Teste automate

| Ce | Unde | Cum se rulează |
| :-- | :-- | :-- |
| Backend (servicii + rute HTTP, inclusiv erori și permisiuni) | `backend/tests/` | `uv run --project backend python -m pytest backend` |
| Frontend (validări, client API, fluxuri prin interfață) | `frontend/src/**/*.test.ts(x)` | `cd frontend && npm test` |

- Testele de backend nu au nevoie de Supabase: repository-urile sunt înlocuite cu variante în memorie.
  Singurul test care atinge o bază reală (`test_auth_integration.py`) se sare singur dacă Supabase local nu rulează.
- Testele de frontend rulează în jsdom, peste backend-ul simulat din `frontend/src/api/mock/`.
- Fixturile pentru conturi (admin, organizator, participant, cont inactiv) sunt în `backend/tests/conftest.py`:
  `client_factory()` dă un client anonim, `client_factory("email")` unul autentificat.

### Ce acoperă testele

| Cerință din ticket | Teste |
| :-- | :-- |
| Înregistrare, autentificare, roluri | `test_auth.py`, `test_permisiuni_rute.py` |
| Cerere de organizator, aprobare / respingere de către admin | `test_cereri_organizator.py` |
| Lista de utilizatori, dezactivare / reactivare conturi | `test_utilizatori.py` |
| Creare, editare, anulare evenimente | `test_evenimente.py`, `test_ciorne.py`, `test_incarcare_poza.py` |
| Listă, căutare, filtre, paginare | `test_evenimente.py` |
| Înscriere, locuri limitate, cod unic de bilet | `test_evenimente.py`, `test_bilet.py`, `test_blocare_inscriere_dubla.py` |
| Biletele mele, evenimentele organizatorului, renunțare, scanare | `test_tickets.py`, `test_participanti.py` |
| Statistici, favorite, emailuri | `test_statistici.py`, `test_favorite.py`, `test_email_service.py` |
| Permisiuni pe toate rutele (401 / 403) | `test_permisiuni_rute.py` |
| Fluxuri vizuale: autentificare, creare cont, înscriere | `frontend/src/test/flows.test.tsx`, `frontend/src/test/tickets-register.test.tsx` |
| Fluxuri vizuale: „Biletele mele" (listă, bilet cu QR și cod, renunțare) | `frontend/src/test/tickets-register.test.tsx` |
| Fluxuri vizuale: panoul de administrare (cereri, utilizatori) | `frontend/src/test/admin.test.tsx` |

> Regulă de echipă: o funcționalitate nouă (renunțare, scanare, emailuri, statistici etc.) vine cu testele ei în același PR.
> Pentru o rută nouă protejată, adaugă-o și în matricea din `test_permisiuni_rute.py`.

## CI

`.github/workflows/tests.yml` rulează la fiecare PR și la fiecare push pe `main`: Ruff + pytest pentru backend,
ESLint + build + Vitest pentru frontend.

**Blocarea merge-ului** se activează o singură dată din GitHub (o poate face doar un admin al repository-ului):
*Settings → Branches → Add branch protection rule → `main` → Require status checks to pass before merging* →
selectează **Teste backend** și **Teste frontend**.

## Listă de verificare manuală înainte de demo

Se parcurge pe mediul de demo (`just dev` sau `just dev-cloud`) de **cel puțin doi colegi**, fiecare cu conturi proaspete.
Problemele găsite se trec în Jira ca tickete separate (nu se repară pe loc în acest checklist).

| # | Pas | Rezultat așteptat | Coleg 1 | Coleg 2 |
| :-: | :-- | :-- | :-: | :-: |
| 1 | Creează cont nou (participant) cu un email valid | Contul se creează, ești autentificat | ☐ | ☐ |
| 2 | Deloghează-te și autentifică-te din nou; încearcă o parolă greșită | Parola greșită dă eroare, cea corectă te loghează | ☐ | ☐ |
| 3 | Din profil, trimite o cerere de cont de organizator | Cererea apare „în așteptare"; nu poți trimite a doua | ☐ | ☐ |
| 4 | Ca admin, deschide Panoul de administrare → Cereri și aprobă cererea | Cererea trece în „aprobate"; contorul scade | ☐ | ☐ |
| 5 | Ca admin, respinge o a doua cerere cu motiv | Solicitantul vede respingerea și motivul | ☐ | ☐ |
| 6 | Ca admin, dezactivează un cont, apoi reactivează-l | Contul dezactivat nu se poate loga; după reactivare, da | ☐ | ☐ |
| 7 | Ca organizator, creează un eveniment (cu poză) | Evenimentul apare în lista publică | ☐ | ☐ |
| 8 | Editează evenimentul (titlu, locuri) | Modificările se văd în pagina evenimentului | ☐ | ☐ |
| 9 | Ca participant, caută evenimentul după titlu și filtrează după categorie / dată | Apare în rezultate; paginarea funcționează | ☐ | ☐ |
| 10 | Înscrie-te la eveniment | Primești bilet cu cod unic și QR; „Biletele mele" îl listează | ☐ | ☐ |
| 11 | Încearcă să te înscrii a doua oară | Ești blocat („ești deja înscris") | ☐ | ☐ |
| 12 | Cu un eveniment cu 1 loc, înscrie-te cu alt cont | Al doilea cont vede „Sold out" | ☐ | ☐ |
| 13 | Renunță la înscriere | Biletul devine anulat, locul se eliberează | ☐ | ☐ |
| 14 | Ca organizator, deschide lista participanților și scanează biletul (cod sau QR) | Biletul este marcat folosit; a doua scanare e refuzată | ☐ | ☐ |
| 15 | Ca organizator, anulează evenimentul | Participanții văd evenimentul anulat; primesc email | ☐ | ☐ |
| 16 | Verifică statisticile organizatorului | Cifrele corespund cu înscrierile făcute | ☐ | ☐ |
| 17 | Ca participant, încearcă să deschizi direct `/admin` și `/organizer` | Ești blocat / redirecționat | ☐ | ☐ |

Notează la final: data, cine a parcurs lista, link-urile către ticketele Jira create.
