# Deployment guide — free-tier multi-user hosting

This app is designed to run for free on **Neon** (Postgres) + **Render** (FastAPI
backend) + **Vercel** (Next.js frontend). All three offer permanent free tiers
and none needs a credit card.

Anyone you share the frontend URL with can register their own account and their
data is isolated from every other user. Set `ALLOW_REGISTRATION=false` after
your trusted users have signed up to lock the instance.

---

## 1. Neon (Postgres)

1. Sign up at <https://neon.tech> with GitHub.
2. Create a project in **AWS Asia Pacific (Singapore)** — the same region
   `render.yaml` uses for the backend.
3. From the dashboard, copy the connection string. It looks like:

   ```text
   postgresql://neondb_owner:PASSWORD@ep-cool-name-123456.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require
   ```

4. Extract these pieces — you'll enter them in Render:
   - `POSTGRES_USER` → `neondb_owner`
   - `POSTGRES_PASSWORD` → `PASSWORD` (between `:` and `@`)
   - `POSTGRES_HOST` → `ep-cool-name-123456.ap-southeast-1.aws.neon.tech` (between `@` and `/`)
   - `POSTGRES_DB` → `neondb`
   - `POSTGRES_SSLMODE` → `require`

   Ignore `channel_binding=require`; TLS comes from `sslmode`. The default
   `POSTGRES_PORT` (5432) is correct.

> Neon's free tier auto-suspends idle databases. The first request after a long
> idle wakes it in ~1 s. The backend's startup migration handles this fine.

---

## 2. Render (FastAPI backend)

The repo ships a Render Blueprint (`render.yaml`) that creates the backend
service with the right settings.

1. Sign up at <https://render.com> with GitHub.
2. **New → Blueprint**, pick this repo. Render reads `render.yaml` and creates
   `investment-tracker-api` (Docker, `backend/Dockerfile.prod`, free plan,
   Singapore, health check `/api/v1/health`).
3. Fill in the values it prompts for:

   | Key                    | Value                                                          |
   | ---------------------- | -------------------------------------------------------------- |
   | `POSTGRES_USER`        | from the Neon string, e.g. `neondb_owner`                      |
   | `POSTGRES_PASSWORD`    | from the Neon string                                           |
   | `POSTGRES_HOST`        | from the Neon string, e.g. `ep-...ap-southeast-1.aws.neon.tech` |
   | `POSTGRES_DB`          | e.g. `neondb`                                                  |
   | `BACKEND_CORS_ORIGINS` | `["https://your-frontend.vercel.app"]` — JSON list, no trailing `/`. Use a placeholder until the frontend is deployed. |
   | `ADVISOR_LLM_API_KEY`  | Gemini key from <https://aistudio.google.com/apikey> (blank = advisor off) |

   Everything else is preset in `render.yaml`: `POSTGRES_SSLMODE=require`, the
   cross-site cookie flags, a generated `JWT_SECRET`, and the Gemini
   provider / base URL / model. Enter bare values — no quotes, no
   `postgresql://` prefix.

4. Deploy. Copy the service URL (`https://<name>.onrender.com`); you'll use it
   as `NEXT_PUBLIC_API_BASE_URL` for the frontend.

> Every deploy runs `alembic upgrade head` before starting uvicorn, so the
> first one creates all tables.

### Manual setup (without the Blueprint)

**New → Web Service**, pick the repo, then:

- **Language:** Docker · **Region:** Singapore (same as Neon) · **Instance type:** Free
- **Root Directory:** `backend` · **Dockerfile Path:** `./Dockerfile.prod`
- **Health Check Path:** `/api/v1/health`
- **Environment:** the keys from step 3 plus `POSTGRES_SSLMODE=require`,
  `JWT_SECRET` (`python -c "import secrets; print(secrets.token_urlsafe(48))"`),
  `AUTH_COOKIE_SAMESITE=none`, `AUTH_COOKIE_SECURE=true`, and for Gemini
  `ADVISOR_LLM_PROVIDER=openai-compatible`,
  `ADVISOR_LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`,
  `ADVISOR_LLM_MODEL=gemini-2.5-flash`.

Use plain environment variables, not Secret Files — the app reads env vars and
Render already encrypts them. Don't set `PORT`; Render and the Dockerfile
handle it.

### Free-tier sleep

The service spins down after 15 min without traffic; the next request takes
~30-60 s. The AMFI/FX scheduler only runs while it is awake — use the dashboard
refresh buttons, or point a free uptime monitor (e.g. UptimeRobot) at
`/api/v1/health` every 10 min. One always-on service fits within Render's 750
free instance-hours/month.

### After deploy: register your users

Open `https://<your-render-app>.onrender.com/docs` (or use the frontend) and
register via the **Sign up** page (or POST `/api/v1/auth/register`). The very
first registration becomes the admin; anyone can self-register while
`ALLOW_REGISTRATION` is `true` (the default). To lock the instance to existing
users afterwards, add `ALLOW_REGISTRATION=false` in the service's
**Environment** tab (Render redeploys on save).

### Cross-site auth cookie (REQUIRED in production)

The refresh token is delivered in an httpOnly cookie. When the frontend
(Vercel) and backend (Render) are on different domains, the browser treats the
cookie as cross-site, so it is only sent when marked `SameSite=None; Secure`.
`render.yaml` already sets `AUTH_COOKIE_SAMESITE=none` and
`AUTH_COOKIE_SECURE=true`; on a manual setup add them yourself.

For a same-site local setup (both on `localhost`) the defaults
(`lax` / not-secure) work as-is.

### Google sign-in (optional)

1. In the [Google Cloud Console](https://console.cloud.google.com/apis/credentials),
   create an **OAuth 2.0 Client ID** of type **Web application**.
2. Add your frontend origin(s) under **Authorized JavaScript origins**
   (e.g. `http://localhost:3000` and `https://your-frontend.vercel.app`).
3. Copy the Client ID and set it on **both** sides (they must match): add
   `GOOGLE_CLIENT_ID=<client-id>.apps.googleusercontent.com` in Render's
   **Environment** tab, and `NEXT_PUBLIC_GOOGLE_CLIENT_ID` to the same value
   in Vercel.

If `GOOGLE_CLIENT_ID` / `NEXT_PUBLIC_GOOGLE_CLIENT_ID` are left blank, the
Google button is hidden and only email/password sign-in is available.

---

## 3. Vercel (Next.js frontend)

1. Push the repo to GitHub.
2. Go to <https://vercel.com/new>, import the repo, and set the **Root
   Directory** to `frontend`.
3. Set the environment variable:
   - `NEXT_PUBLIC_API_BASE_URL` = `https://<your-render-app>.onrender.com`
   - `NEXT_PUBLIC_GOOGLE_CLIENT_ID` = your Google OAuth Web client ID (optional;
     leave unset to hide the Google button)
4. Click Deploy.

> The CORS allow-list on the backend must include the Vercel URL. Once Vercel
> gives you the URL, set `BACKEND_CORS_ORIGINS=["https://your-frontend.vercel.app"]`
> in Render's **Environment** tab (it redeploys on save).

---

## Updating the deployment

| Change            | What to do                                                    |
| ----------------- | ------------------------------------------------------------- |
| Backend code      | `git push` to `main` (Render auto-deploys `backend/**` changes) |
| Backend DB schema | Same — migrations run on container start                      |
| Frontend code     | `git push` (Vercel auto-deploys)                              |
| Backend env var   | Render → service → **Environment** → save (auto-redeploys)    |
| Frontend env var  | Update in Vercel UI → redeploy                                |

---

## Cost & free-tier limits

| Service | Free allowance                                                        |
| ------- | --------------------------------------------------------------------- |
| Neon    | 0.5 GB storage, unlimited reads, auto-suspend                         |
| Render  | 512 MB web service, 750 instance-hours/month, sleeps after 15 min idle |
| Vercel  | 100 GB bandwidth, unlimited static deploys                            |

Far more than enough for a personal/small-group portfolio tracker.

### Alternative: Fly.io (paid)

Fly.io no longer has a free allowance for new accounts — it asks for a card
and bills usage. If you prefer it anyway (no sleeping), `backend/fly.toml` is
ready: `cd backend && fly launch --no-deploy --copy-config`, set the same
variables with `fly secrets set KEY=VALUE ...`, then `fly deploy`.
