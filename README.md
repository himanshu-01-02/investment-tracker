# Investment Tracker

[![CI](https://github.com/himanshu-01-02/investment-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/himanshu-01-02/investment-tracker/actions/workflows/ci.yml)

Self-hosted, multi-user portfolio tracker for Indian + US markets, with an LLM portfolio advisor.

**Stack:** FastAPI (Python 3.12) · SQLModel + Alembic · Postgres 16 · Next.js 15 / React 19 (TypeScript + Tailwind) · APScheduler · Docker + Caddy.

## Features

**Portfolio and analytics**
- FIFO engine for BUY / SIP / SELL / BONUS / SPLIT / DIVIDEND / INTEREST, with realized P&L per lot (all money in `Decimal`)
- Portfolio-wide and per-asset XIRR, allocation by asset class or account
- STCG/LTCG capital-gains split by Indian financial year (gain totals only; no tax rates applied)
- Goals with progress tracking and asset-class filters
- PPF ledger (deposits + interest credits) and physical gold (grams, purity, GST, making charges)
- Multi-currency: INR base, USD holdings converted at the latest USD/INR rate
- Per-user "exclude from portfolio" for delisted or mispriced assets

**Imports** (idempotent per user via SHA-256 of the file, with per-row dedupe and one-click revert)
- Zerodha / Coin tradebook CSV, Zerodha dividends (Console Tax P&L XLSX or CSV), Vested CSV (trades + dividends)
- MF Central detailed CAS report (Excel): every fund on the PAN, matched to AMFI by name (NAV used to break ties)
- CAMS/KFintech detailed CAS PDF (password-protected supported), via `casparser`
- All mutual funds land in one "Mutual Funds" account; the same transaction arriving from two statements (e.g. a Coin SIP in both the Coin tradebook and the MF Central report) is detected and counted once
- Reminder banner for any account not imported in 15+ days

**Prices** (APScheduler, Asia/Kolkata; retries with exponential backoff; stale sources refresh on dashboard load)
- NSE/BSE/US equities via yfinance every 30 min in market hours
- AMFI mutual-fund NAVs daily, USD/INR hourly (frankfurter.app, yfinance fallback), gold hourly
- Live index ticker (Nifty, Sensex, USD/INR, gold, crude) with a 60 s cache

**Auth and security**
- 15-minute JWT access tokens; 30-day refresh tokens in an httpOnly cookie, stored hashed, rotated on every use, with reuse detection that revokes all of the user's sessions
- Argon2 password hashing, account lockout after 5 failed logins, IP rate limiting on auth routes
- Google sign-in (ID token verified server-side; links to an existing account only when Google has verified the email)
- Per-user data isolation; admin-only changes to shared data (asset catalog, stored prices, provider refreshes)
- Security headers (HSTS, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy)

**LLM advisor** (optional; any OpenAI-compatible provider)
- Four intents: review weak holdings, allocation advice, market movers, ideas to watch
- Portfolio context computed in Python from the database (no PII), so the model never has to invent numbers
- Guardrail system prompt, JSON output validated with Pydantic (one repair retry), per-user daily quota
- Market intents use Tavily news; only headlines published within the freshness window are passed to the model, otherwise it refuses

## Status

Backend: 140+ pytest tests (in-memory SQLite, external APIs mocked). CI runs pytest, the TypeScript type-check and a production build on every push; ruff lint runs too (advisory while older migration files are cleaned up).

**Roadmap**
- RAG over market news and company filings (embeddings + vector search) to ground live stock suggestions
- Historical FX for USD cash flows (more accurate XIRR on US holdings)
- Domestic gold price feed, PPF interest calculation
- Telegram/email delivery for goal alerts, nightly `pg_dump` backups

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
#
# Optional: set ADVISOR_LLM_API_KEY to enable the advisor bot (see the
# "Advisor bot" section in .env.example).

docker compose up --build
```

The backend refuses to start if any required value is missing or if `JWT_SECRET`
is shorter than 32 characters — there are **no hardcoded fallbacks anywhere** in
the codebase or compose file.

- Backend (FastAPI): http://localhost:8000 — Swagger UI at `/docs`
- Frontend (Next.js): http://localhost:3000
- Postgres: `localhost:5432`

## Production deployment

For free-tier multi-user hosting on Render (backend) + Neon (Postgres) + Vercel (frontend), see [DEPLOY.md](DEPLOY.md). For a single VM:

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
                                services (FIFO, analytics, tax, prices, scheduler, advisor),
                                importers (Zerodha, Vested, CAS, MF Central), tests
frontend/                       Next.js 15 App Router, Tailwind
.github/workflows/ci.yml        CI: ruff, pytest, type-check, production build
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
