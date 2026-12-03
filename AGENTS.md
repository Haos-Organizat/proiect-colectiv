# Project Context & Agent Memory (AGENTS.md)

This file serves as the shared memory and context for AI coding agents (Antigravity, Claude Code, OpenAI Codex, GitHub Copilot, Cursor, etc.) and human developers working on **Proiect Colectiv**.

---

## 1. High-Level Overview
A full-stack application composed of:
- **Frontend**: React 19, TypeScript, Vite, ESLint, Prettier.
- **Backend**: Python 3.12, Flask, Supabase Client, managed with `uv`.
- **Database & Auth**: Supabase (PostgreSQL + GoTrue Auth) running locally via Docker.
- **Production Target**: Vercel (Vite frontend + Serverless Python backend) + Supabase Cloud.
- **Task Runner**: `just` (recipes defined in `Justfile`).

---

## 2. Developer Environment & Onboarding
- **Dev Container First**: The project uses `.devcontainer/devcontainer.json` containing Python 3.12, Node 20, `uv`, `just`, Docker-outside-of-docker, and Supabase CLI.
- **Auto-setup**: On container launch, `postCreateCommand` automatically executes `just setup`.
- **Windows Users**: Must install Docker Desktop on Windows with WSL 2 backend and enable WSL integration. Always clone the repository inside the WSL Linux filesystem (e.g., `~/proiect-colectiv`) to prevent slow 9p cross-OS file I/O.
- **Daily Dev Commands**:
  - `just dev` spins up local Docker Supabase, Flask (`:5000`), and Vite (`:5173`) concurrently using `.env`.
  - `just dev-cloud` skips Docker and runs Flask + Vite directly against Supabase Cloud using `.env.cloud`.

---

## 3. Frontend Architecture (`frontend/`)

### Directory Layout
```text
frontend/src/
├── api/             # API client calls & backend services (e.g. authApi.ts, usersApi.ts)
├── components/      # Reusable UI components (buttons, dialogs, forms)
├── hooks/           # Custom React hooks (useAuth, useFetch)
├── pages/           # Route views / screens (Dashboard, Login, Settings)
├── types/           # TypeScript types, schemas, and interfaces
├── assets/          # Static assets (images, icons, SVGs)
├── App.tsx          # Main application view & router setup
├── App.css / index.css
└── main.tsx         # React root mounting
```

### Key Frontend Rules & Conventions
1. **Zero-CORS API Calls**: Vite's dev server (`vite.config.ts`) proxies `/api` requests to `http://localhost:5000`. In production, Vercel routes `/api/*` to root `api/index.py` (which re-exports `backend/api/index.py`). Always make API requests using relative paths:
   ```ts
   // ALWAYS DO THIS:
   const res = await fetch('/api/health');
   // NEVER HARDCODE http://localhost:5000 or production domains in fetch calls!
   ```
2. **React 19 & Composition**:
   - Avoid boolean prop explosion (e.g., `<Card isHeader isSmall isBlue />`).
   - Use compound components, children composition, and explicit variants.
   - Do not use `forwardRef` in React 19 (`ref` is a standard prop).
3. **Strict TypeScript**:
   - Avoid `any`. Use strict interfaces, type unions, and type guards.
   - Keep types shared in `frontend/src/types/`.
4. **Brand & UI**: All visual design (colors, type, components, forms, motion, icons) follows [`brand_guidelines.md`](./brand_guidelines.md). Read its "Hard rules" section before building any UI.

---

## 4. Backend Architecture (`backend/`)

### Directory Layout
```text
api/
└── index.py             # Root Vercel serverless entrypoint (re-exports backend/api/index.py)
requirements.txt         # Root production-only Python deps exported for Vercel
backend/
├── api/
│   └── index.py         # Main Flask app init, Supabase client & blueprint registration
├── domain/              # Domain entities (user.py, eveniment.py, bilet.py)
├── application/         # Use-case services & validators (auth/, evenimente/, tickets/, etc.)
├── infrastructure/      # External I/O: Supabase repositories & email_service.py
├── server/
│   └── routes/          # Modular Flask blueprints (auth.py, evenimente.py, tickets.py, etc.)
├── scripts/             # Manual local CLI utilities (e.g. test_email.py)
├── tests/               # Pytest unit & integration test suites
├── pyproject.toml       # Package configuration managed by uv
├── uv.lock              # Locked Python dependency tree
└── requirements.txt     # Pinned production-only export kept in sync with root requirements.txt
```

### Key Backend Rules & Conventions
1. **Entrypoints (`api/index.py` & `backend/api/index.py`)**: Keep `backend/api/index.py` clean—use it to initialize Flask, configure session cookies (`SESSION_COOKIE_SECURE` auto-enables when `VERCEL=1`), initialize Supabase, and register blueprints. Root `api/index.py` simply re-exports `app` for Vercel's zero-config Python runtime.
2. **Layered Architecture**:
   - Place HTTP route blueprints in `backend/server/routes/<feature>.py`.
   - Place business logic & validation in `backend/application/<feature>/`.
   - Place external integrations (Supabase repositories, SMTP email transport) in `backend/infrastructure/`.
   - Place domain entities in `backend/domain/`.
3. **Reusable Email Service (`backend/infrastructure/email_service.py`)**:
   - Always send transactional emails through `send_email(to=..., subject=..., html=..., text=...)` or `EmailService` — never open raw `smtplib` connections in routes/services and never introduce paid third-party email SDKs.
   - Uses Python's standard library (`smtplib` + `EmailMessage` + STARTTLS on port `587`), configured strictly via `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM_NAME`, `SMTP_FROM_EMAIL` (never hardcode credentials or log `SMTP_PASS`).
   - Keep `email_service.py` generic; build feature-specific email templates (registration confirmation, event cancellation, etc.) in the calling application service.
   - Raises typed exceptions (`EmailError` base: `EmailConfigError`, `EmailValidationError`, `EmailDeliveryError`). Mock `smtplib.SMTP` or inject `smtp_factory` in unit tests; verify live delivery locally with `just test-email <email>`.
4. **Dependency Management with `uv`**:
   - To add a dependency: `cd backend && uv add <package>`
   - To sync: `just setup` (or `cd backend && uv sync`)
   - To export for Vercel: `just export-reqs` (exports `--no-dev` to both `backend/requirements.txt` and root `requirements.txt`)
5. **Code Quality**:
   - PEP 8 compliance checked with `ruff`. Line length: 100.
   - Run `just lint`, `just format`, and `uv run --project backend python -m pytest`.

---

## 5. Database & Authentication Architecture (Supabase)

### Local Dev vs. Cloud
- **Local Dev**: Supabase runs locally in Docker (`.env` + `just dev`).
  - Database: PostgreSQL on port `54322`.
  - Supabase Studio UI: `http://localhost:54323`.
  - Local API Gateway: `http://localhost:54321`.
  - Local Auth: Handled by local GoTrue. Emails captured locally by Mailpit/Inbucket at `http://localhost:54324` (and inside Studio).
- **Supabase Cloud (Production & Shared Testing)**: Hosted project at `supabase.com` (`.env.cloud` + `just dev-cloud`).
  - Linked locally via `npx supabase link --project-ref <id>`.
  - Migrations deployed via `just push-db` (alias `just db-push`, which runs `supabase db push --remote`).
  - Backend requires the **Secret / `service_role`** key (`sb_secret_...`), not the `sb_publishable_...` / `anon` key, because Row Level Security is enabled on all tables.

### Database Migrations Workflow
- All database schema changes must be written as migrations in `supabase/migrations/<timestamp>_<name>.sql`.
- To create a new migration: `npx supabase migration new <name>`
- To reset the local database from scratch (runs all migrations in timestamp order + loads `supabase/seed.sql`):
  ```bash
  just reset-db    # or: just db-reset
  ```
- To push migrations to Supabase Cloud:
  ```bash
  just push-db     # or: just db-push
  ```

---

## 6. Installed Agent Skills
Skills are installed from GitHub and configured for Codex, Claude Code, Antigravity, and Copilot:
- `.agents/skills/flask-python`: Flask application factory, blueprints, RESTful conventions.
- `.agents/skills/typescript`: Strict type safety, clean TypeScript patterns.
- `.agents/skills/vercel-react-best-practices`: Performance optimization, re-render avoidance, bundle sizing.
- `.agents/skills/vercel-composition-patterns`: Scalable React 19 component patterns.

---

## 7. Command Cheat Sheet (`just`)

| Command | Action |
| :--- | :--- |
| `just dev` | Starts full local stack (Supabase Docker + Flask Backend + Vite Frontend) using `.env` |
| `just dev-cloud` | Starts Flask Backend + Vite Frontend directly against Supabase Cloud using `.env.cloud` (no Docker) |
| `just setup` | Copies `.env.example` -> `.env`, installs npm packages, runs `uv sync`, exports requirements |
| `just start-db` | Starts local Supabase database only |
| `just reset-db` | Resets local database, runs all migrations from scratch, applies `seed.sql` |
| `just push-db` | Pushes local SQL migrations to the linked Supabase Cloud project (`supabase db push --remote`) |
| `just lint` | Runs Ruff on Python + ESLint & Prettier check on React/TS |
| `just format` | Automatically formats Python (Ruff) and React/TS (Prettier) |
| `just export-reqs`| Exports pinned production-only (`--no-dev`) `requirements.txt` (backend + root) for Vercel |
| `just test-email <email>` | Sends a manual test email via Gmail SMTP using credentials in `.env` |
