# Proiect Colectiv

Full-stack application built with:
- **Backend**: Python 3.12, Flask, Supabase Client (managed via `uv`)
- **Frontend**: React 19, TypeScript, Vite, Prettier, ESLint
- **Database & Auth**: Supabase (PostgreSQL via Docker)
- **Task Runner**: `just`
- **Deployment**: Vercel ready (Serverless Python + Vite frontend)
- **AI Agent Skills**: Pre-configured guidelines for Codex, Claude Code, Copilot, and Antigravity

---

## Getting Started

### Option A: VS Code Dev Containers (Recommended for Team)
The repository includes a ready-to-use Dev Container with all runtimes pre-installed (Python 3.12, Node.js 20, `uv`, `just`, Supabase CLI, Docker-in-Docker).

1. **Docker**: Ensure [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine on Linux) is installed and running.
   > **Windows users**: Install Docker Desktop on Windows (with WSL 2 engine and WSL integration enabled for your distro) and clone the repo inside WSL (`~/proiect-colectiv`) for maximum filesystem performance.
2. **VS Code**: Install [VS Code](https://code.visualstudio.com/) and the [Dev Containers Extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers).
3. Open this folder in VS Code.
4. When prompted, click **Reopen in Container** (or press `Ctrl+Shift+P` / `Cmd+Shift+P` -> `Dev Containers: Reopen in Container`).
5. The container will build and automatically run `just setup` via `postCreateCommand`.
6. In the integrated terminal, simply run:
   ```bash
   just dev
   ```

---

### Option B: Native Host (Neovim / CLI Users)
If running directly on your host machine without containers:

1. **Prerequisites**:
   - `docker` (running, for local Supabase database)
   - `just` (`sudo apt install just` or `cargo install just`)
   - `node` & `npm` (Node 20+)
   - `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
2. **Setup**:
   ```bash
   just setup
   ```
3. **Start Development**:
   ```bash
   just dev
   ```

---

### Option C: Windows without containers

1. **Install** (once), from PowerShell:
   ```bash
   winget install Docker.DockerDesktop
   winget install astral-sh.uv
   winget install Casey.Just
   ```
   Start Docker Desktop, accept its terms and wait for "Engine running". Node 20+ and Git for Windows must already be installed.
2. **Open Git Bash** (the `just` recipes use `sh`) in the project folder and run:
   ```bash
   just setup
   just start-db
   ```
   The first `start-db` downloads the Supabase images (2 to 3 GB) and applies every migration.
3. **Fill in `.env`** with the values from `npx supabase status`:
   - `SUPABASE_KEY` and `SUPABASE_SERVICE_ROLE_KEY`: the **Secret** (service_role) key. It bypasses row-level security, so it stays in `.env` only.
   - `SUPABASE_ANON_KEY`: the **Publishable** (anon) key.
   - `SECRET_KEY`: any long random string (signs the login cookie).
4. **Pick the frontend mode** in `frontend/.env.local`: `VITE_USE_MOCKS=false` to use the real backend, `true` for mock data (see `frontend/README.md`).
5. **Start everything**:
   ```bash
   just dev
   ```
   App at http://localhost:5173, Supabase Studio at http://localhost:54323.

---

## Project Structure & Architecture

```text
├── .agents/skills/        # AI agent skills for Codex, Copilot, Antigravity
├── .claude/skills/        # AI agent skills for Claude Code
├── .devcontainer/         # VS Code Dev Container setup (Dockerfile & settings)
├── api/
│   └── index.py           # Vercel serverless entrypoint (re-exports backend/api/index.py)
├── backend/
│   ├── api/
│   │   └── index.py       # Main Flask app & blueprint registration
│   ├── domain/            # Domain entities (User, Eveniment, Bilet)
│   ├── application/       # Use-case services & validators (auth, evenimente, tickets, etc.)
│   ├── infrastructure/    # Repositories (Supabase) & reusable services (email_service.py)
│   ├── server/routes/     # Flask blueprints (/api/*)
│   ├── scripts/           # Manual CLI utilities (test_email.py)
│   ├── tests/             # Pytest unit & integration tests
│   ├── pyproject.toml     # Python package definitions managed by uv
│   ├── requirements.txt   # Pinned production-only export
│   └── uv.lock            # Reproducible lockfile
├── frontend/
│   ├── src/
│   │   ├── api/           # Frontend API calls, Flask adapters & mock server
│   │   ├── components/    # Reusable UI components
│   │   ├── hooks/         # Custom React hooks
│   │   ├── pages/         # Page views / screens
│   │   ├── types/         # TypeScript types & Zod schemas
│   │   ├── assets/        # Static assets (images, logos)
│   │   ├── App.tsx        # Main application component
│   │   └── main.tsx       # React DOM entrypoint
│   ├── package.json
│   └── vite.config.ts     # Configured with /api proxy to Flask backend
├── supabase/              # Supabase local config & SQL database migrations
├── requirements.txt       # Root production-only Python export for Vercel
├── Justfile               # Project task runner recipes
└── vercel.json            # Production deployment routing & serverless build config
```

---

## API Communication (Zero CORS)

- **Local Development**: Vite proxies any frontend request starting with `/api` directly to `http://localhost:5000` (Flask).
- **Production (Vercel)**: `vercel.json` rewrites `/api/(.*)` directly to `api/index.py` (which re-exports `backend/api/index.py`) as a serverless function.
- **Frontend Code**: Always fetch from relative URLs without hardcoding host or port:
  ```ts
  const res = await fetch('/api/health');
  const data = await res.json();
  ```

---

## Database Management & Migrations

Database migrations live in `supabase/migrations/` and optional seed data lives in `supabase/seed.sql`.

- **Reset / Apply Migrations locally**: Run `just reset-db` (or `just db-reset`). This resets your local Docker database, executes all SQL migration files in timestamp order, and populates `seed.sql` if present.
- **Create a new migration**:
  ```bash
  npx supabase migration new <migration_name>
  ```
- **Sync migrations to Supabase Cloud**:
  1. Log in and link your local repo once:
     ```bash
     npx supabase login
     npx supabase link --project-ref <project-ref>
     ```
  2. Push all pending migrations to the remote cloud database:
     ```bash
     just push-db    # alias: just db-push (runs `supabase db push --remote`)
     ```
  *(Note: newer Supabase CLI versions default `supabase db push` to the local Docker stack unless `--remote` is passed; `just push-db` passes `--remote` automatically.)*

---

## Local DB vs. Supabase Cloud Development

The repo supports switching between your local Docker database and the shared Supabase Cloud database without editing `.env` back and forth:

| Mode | Command | Env File | Requires Docker? |
| :--- | :--- | :--- | :--- |
| **Local Docker DB** | `just dev` | `.env` (from `.env.example`) | Yes |
| **Supabase Cloud DB** | `just dev-cloud` | `.env.cloud` (from `.env.cloud.example`) | **No** |
| **Frontend Mock Mode** | `cd frontend && npm run dev` | `frontend/.env.local` (`VITE_USE_MOCKS=true`) | **No** |

### Running against Supabase Cloud (`just dev-cloud`)
1. Copy `.env.cloud.example` to `.env.cloud` (never commit `.env.cloud` to Git!).
2. Fill in `.env.cloud` with your cloud project's **Project URL** (`https://<project-ref>.supabase.co`), a strong `SECRET_KEY` (`openssl rand -hex 32`), and the **Secret key** (`sb_secret_...` or legacy `service_role` key — **not** the `sb_publishable_...` / `anon` key, because Row Level Security blocks anon access).
3. Ensure `frontend/.env.local` has `VITE_USE_MOCKS=false`.
4. Start Flask + Vite directly against the cloud database:
   ```bash
   just dev-cloud
   ```

### Vercel Deployment Environment Variables
When deploying to Vercel, configure these in **Project Settings → Environment Variables** (never commit secrets to Git):
- `SUPABASE_URL` — your Supabase Cloud Project URL
- `SUPABASE_KEY` & `SUPABASE_SERVICE_ROLE_KEY` — your Supabase Cloud **Secret** (`sb_secret_...` / `service_role`) key
- `SECRET_KEY` — a strong random string (`openssl rand -hex 32`)
- `VITE_USE_MOCKS` — `false` for Production (optional `true` for Preview deployments)
- `SMTP_HOST` (`smtp.gmail.com`), `SMTP_PORT` (`587`), `SMTP_USER`, `SMTP_PASS` (Google App Password), `SMTP_FROM_NAME` (`UniConnect`), `SMTP_FROM_EMAIL` (optional)

---

## Email Service (Gmail SMTP)

The backend provides a reusable, decoupled SMTP email service in `backend/infrastructure/email_service.py` using Python's standard library (`smtplib`, `email.message.EmailMessage`, `ssl`) over STARTTLS on port `587` — zero external email SDKs required.

### Environment Variables
Configured in `.env` / `.env.cloud` (gitignored; templates in `.env.example` / `.env.cloud.example`):

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `SMTP_HOST` | No | `smtp.gmail.com` | SMTP server hostname |
| `SMTP_PORT` | No | `587` | STARTTLS port |
| `SMTP_USER` | **Yes** | — | Dedicated project Gmail address |
| `SMTP_PASS` | **Yes** | — | 16-character Google App Password (no spaces; requires 2-Step Verification on the Gmail account) |
| `SMTP_FROM_NAME` | No | `UniConnect` | Display name in the `From` header |
| `SMTP_FROM_EMAIL` | No | `SMTP_USER` | Sender email address |

### Usage Example
```python
from backend.infrastructure.email_service import EmailError, send_email

try:
    send_email(
        to=user.email,
        subject="Confirm your UniConnect registration",
        html=(
            f"<p>Hi {user.first_name},</p>"
            f"<p>Confirm your account here: <a href='{verify_url}'>Verify email</a></p>"
        ),
        text=f"Hi {user.first_name}, confirm your account here: {verify_url}",
    )
except EmailError as exc:
    # Subclasses: EmailConfigError, EmailValidationError, EmailDeliveryError
    # Handle or log failure according to the caller's policy (SMTP_PASS is never exposed)
    ...
```

### Testing Live Email Delivery Locally
1. Fill in `SMTP_USER` (project Gmail address) and `SMTP_PASS` (16-character Google App Password, not your regular Gmail password) in `.env` (or `.env.cloud`).
2. Run:
   ```bash
   just test-email your-email@example.com
   # Or with .env.cloud:
   uv run --project backend python backend/scripts/test_email.py your-email@example.com --env-file .env.cloud
   ```

---

## Ports & Local URLs

| Service | Local URL | Port |
| :--- | :--- | :--- |
| **Frontend (Vite + React)** | http://localhost:5173 | `5173` |
| **Backend API (Flask)** | http://localhost:5000 | `5000` |
| **Supabase Studio (DB UI)** | http://localhost:54323 | `54323` |
| **Supabase API Gateway** | http://localhost:54321 | `54321` |
| **PostgreSQL Database** | `postgresql://postgres:postgres@127.0.0.1:54322/postgres` | `54322` |

---

## Available Commands (`just`)

| Command | Description | When to use |
| :--- | :--- | :--- |
| `just dev` | Starts local Docker Supabase, Flask backend, and Vite frontend concurrently (uses `.env`). | Every day when developing locally with Docker. |
| `just dev-cloud` | Starts Flask backend and Vite frontend directly against Supabase Cloud (uses `.env.cloud`, skips Docker). | When testing against the shared cloud database without Docker. |
| `just setup` | Copies `.env.example` $\rightarrow$ `.env`, runs `npm install`, runs `uv sync`, exports `requirements.txt`, and initializes Supabase. | Runs automatically in Dev Container; run manually after `git pull` if dependencies change. |
| `just start-db` | Starts local Supabase Docker containers only. | When you only need the local database running. |
| `just reset-db` | Resets local database, runs all migration files from scratch, and loads `seed.sql`. (Alias: `just db-reset`) | When database migrations change, or to reset local state to a clean slate. |
| `just push-db` | Pushes all local migrations to the linked Supabase Cloud project (`supabase db push --remote`). (Alias: `just db-push`) | After pulling or creating new migrations to update the cloud database. |
| `just lint` | Runs Ruff on Python and ESLint + Prettier check on React/TypeScript. | Before committing code. |
| `just format` | Auto-formats code with Ruff (Python) and Prettier (TypeScript/React). | To fix formatting automatically. |
| `just export-reqs` | Exports pinned `requirements.txt` from `uv` for Vercel deployment. | After adding backend packages via `uv add`. |
| `just test-email <email>` | Sends a manual test email using SMTP settings from `.env`. | After configuring Gmail SMTP credentials locally. |
