# Investment Tracker

Self-hosted, Dockerized portfolio tracker for Indian + US markets.

**Stack:** FastAPI (Python 3.12) · Postgres 16 · Next.js 15 (TypeScript + Tailwind + shadcn/ui-style components) · APScheduler.

**Coverage**

- Zerodha stocks/ETFs/GOLDBEES (CSV import)
- External MFs (manual entry; CAS PDF import is on the roadmap)
- PPF deposits + interest credits
- Physical gold (form, grams, purity, GST, making charges)
- REITs and Indian ETFs
- Vested US holdings (CSV import)
- Multi-currency: INR base, USD positions normalized via FX
- FIFO realized P&L, dividend tracking, money-weighted XIRR
- Allocation by asset class, per-asset XIRR
- STCG/LTCG capital gains by Indian financial year
- Goals with progress tracking and asset-class filters
- Background AMFI NAV + USD/INR FX refresh (cron, IST)
- Manual-import reminders (any account untouched for >15 days surfaces a banner)

## Status

Phases 1–7 (Foundation, Domain CRUD, Importers, Price feeds, Analytics, Goals/Tax, Production deployment) are implemented. Backend has 38 passing tests; frontend type-checks clean.

Roadmap items intentionally out of scope today (and easy to add later): yfinance ticker prices, CAS PDF parsing, Telegram/email alert delivery, nightly pg_dump backups, brute-force lockout.

## Quick start (local dev)

```bash
cp .env.example .env
# Open .env and fill in the REQUIRED values:
#   POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB
#   JWT_SECRET   (>= 32 chars; generate with the snippet below)
# All other variables are optional and have safe non-secret defaults.
#
# Generate a strong JWT_SECRET:
#   python -c "import secrets; print(secrets.token_urlsafe(48))"
#
# Optional: set FIRST_ADMIN_EMAIL + FIRST_ADMIN_PASSWORD to auto-create the
# admin on first start. Leave both blank to instead create it via the
# /register page in the UI.

docker compose up --build
```

The backend refuses to start if any required value is missing or if `JWT_SECRET`
is shorter than 32 characters — there are **no hardcoded fallbacks anywhere** in
the codebase or compose file.

- Backend (FastAPI): http://localhost:8000 — Swagger UI at `/docs`
- Frontend (Next.js): http://localhost:3000
- Postgres: `localhost:5432`

## Production deployment

The production stack adds a Caddy reverse proxy that terminates TLS automatically (Let's Encrypt) and removes host-port exposure for the database, backend, and frontend.

1. Provision a small VM (1 vCPU / 2 GB RAM is enough), point a DNS A record at it, and open ports 80 and 443.
2. Clone this repo and create `.env` as in dev. Then add the production-only required vars:

   ```env
   PUBLIC_DOMAIN=invest.example.com
   ACME_EMAIL=you@example.com
   ```

3. One command:

   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```

   Caddy will obtain a certificate on first start, route `/api/*` to the FastAPI backend, and everything else to the Next.js frontend.

### Behind Cloudflare Tunnel (optional)

If you don't want to expose 80/443 on the VM directly, use the included overlay:

```bash
# In .env:
#   CF_TUNNEL_TOKEN=<token from `cloudflared tunnel token <name>` or dashboard>
docker compose -f docker-compose.prod.yml -f docker-compose.cloudflared.yml up -d --build
```

Map your hostname → `http://caddy:80` in the Cloudflare Tunnel dashboard. You can also drop the `ports:` block on the `caddy` service in `docker-compose.prod.yml` if you want all ingress to go through Cloudflare.

### Background price refresh

When `SCHEDULER_ENABLED=true` (the default in prod), the backend runs:

- AMFI NAV refresh every day at 22:30 IST
- USD/INR FX refresh every day at 06:00 IST

Both can also be triggered manually from the dashboard ("Refresh AMFI NAVs" / "Refresh FX" buttons) or via `POST /api/v1/admin/refresh/{source}`.

## Project layout

```
backend/                        FastAPI app, SQLModel models, Alembic migrations,
                                services (FIFO, analytics, tax, prices, scheduler),
                                importers (Zerodha, Vested), tests
frontend/                       Next.js 15 App Router, Tailwind, shadcn/ui-style components
docker-compose.yml              Dev stack (postgres + backend + frontend with bind mounts)
docker-compose.prod.yml         Prod stack (immutable images + Caddy reverse proxy + TLS)
docker-compose.cloudflared.yml  Optional overlay to route ingress via Cloudflare Tunnel
Caddyfile                       Reverse proxy config (HTTPS, gzip, security headers)
.env.example                    All configuration knobs
```

## Common commands

```bash
# Run only the database (e.g., when developing backend on the host)
docker compose up db

# Backend tests
docker compose run --rm backend pytest
# or, on the host inside backend/.venv:
pytest -q

# Apply migrations (auto-runs on backend startup, but you can do it manually)
docker compose run --rm backend alembic upgrade head

# Create a new migration after editing models
docker compose run --rm backend alembic revision --autogenerate -m "describe change"

# Frontend type-check
cd frontend && npx tsc --noEmit
```

## License

Personal use.
