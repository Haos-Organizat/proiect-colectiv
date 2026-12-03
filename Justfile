set windows-shell := ["C:\\Program Files\\Git\\bin\\bash.exe", "-c"]

set dotenv-load

default:
    @just --list

# Setup monorepo dependencies
setup:
    @if [ ! -f .env ] && [ -f .env.example ]; then cp .env.example .env && echo "Created .env from .env.example"; fi
    @if [ -f frontend/package.json ]; then cd frontend && npm install; else echo "Note: frontend/package.json not initialized yet."; fi
    cd backend && uv sync
    cd backend && uv export --no-dev --format requirements-txt -o requirements.txt --no-hashes
    cd backend && uv export --no-dev --format requirements-txt -o ../requirements.txt --no-hashes
    @if [ ! -d supabase ]; then supabase init; fi

# Start local database
start-db:
    @if command -v supabase >/dev/null 2>&1; then supabase start; else npx -y supabase start; fi

# Reset local database (re-runs all migrations and seed.sql)
reset-db:
    @if command -v supabase >/dev/null 2>&1; then supabase db reset; else npx -y supabase db reset; fi

alias db-reset := reset-db

# Push local database migrations to the linked Supabase Cloud project
push-db:
    @if command -v supabase >/dev/null 2>&1; then supabase db push --remote; else npx -y supabase db push --remote; fi

alias db-push := push-db

# Export backend dependencies for Vercel deployment
export-reqs:
    cd backend && uv export --no-dev --format requirements-txt -o requirements.txt --no-hashes
    cd backend && uv export --no-dev --format requirements-txt -o ../requirements.txt --no-hashes

# Start the full stack locally (local Docker Supabase + Flask + Vite, uses .env)
dev: start-db
    @echo "Starting full local environment (Local DB)..."
    uv run --project backend python -m flask --app backend/api/index.py run --host=0.0.0.0 --port=5000 & \
    FLASK_PID=$!; \
    trap 'kill $FLASK_PID 2>/dev/null || true' EXIT INT TERM; \
    cd frontend && npm run dev -- --host 0.0.0.0

# Start Flask + Vite directly against Supabase Cloud (no Docker needed, uses .env.cloud)
dev-cloud:
    @if [ ! -f .env.cloud ]; then echo "Missing .env.cloud! Copy .env.cloud.example to .env.cloud and add your Supabase Cloud secret key."; exit 1; fi
    @echo "Starting full stack against Supabase Cloud (.env.cloud)..."
    set -a; . ./.env.cloud; set +a; \
    uv run --project backend python -m flask --app backend/api/index.py run --host=0.0.0.0 --port=5000 & \
    FLASK_PID=$!; \
    trap 'kill $FLASK_PID 2>/dev/null || true' EXIT INT TERM; \
    cd frontend && npm run dev -- --host 0.0.0.0

# Lint backend and frontend
lint:
    cd backend && uv run ruff check .
    @if [ -f frontend/package.json ]; then cd frontend && npm run lint && npm run format:check; fi

# Format backend and frontend
format:
    cd backend && uv run ruff format .
    @if [ -f frontend/package.json ]; then cd frontend && npm run format; fi

# Send a manual test email to verify local SMTP settings in .env
test-email recipient:
    uv run --project backend python backend/scripts/test_email.py {{recipient}}
