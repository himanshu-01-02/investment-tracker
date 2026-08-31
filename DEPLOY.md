# Deployment guide — free-tier multi-user hosting

This app is designed to run for free on **Neon** (Postgres) + **Fly.io** (FastAPI
backend) + **Vercel** (Next.js frontend). All three providers offer permanent
free tiers; no credit card is required for Neon or Vercel, and Fly's free
allowance comfortably fits a single 256 MB machine.

Anyone you share the frontend URL with can register their own account and their
data is isolated from every other user. Set `ALLOW_REGISTRATION=false` after
your trusted users have signed up to lock the instance.

---

## 1. Neon (Postgres)

1. Sign up at <https://neon.tech> with GitHub.
2. Create a project (region: pick one close to Fly's `bom`, e.g. Singapore).
3. From the dashboard, copy the connection string. It looks like:

   ```text
   postgresql://neondb_owner:PASSWORD@ep-cool-name-123456.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
   ```

4. Extract these pieces — you'll feed them to Fly as secrets:
   - `POSTGRES_USER` → `neondb_owner`
   - `POSTGRES_PASSWORD` → `PASSWORD`
   - `POSTGRES_HOST` → `ep-cool-name-123456.ap-southeast-1.aws.neon.tech`
   - `POSTGRES_PORT` → `5432`
   - `POSTGRES_DB` → `neondb`
   - `POSTGRES_SSLMODE` → `require`

> Neon's free tier auto-suspends idle databases. The first request after a long
> idle wakes it in ~1 s. The backend's startup migration handles this fine.

---

## 2. Fly.io (FastAPI backend)

1. Install flyctl: <https://fly.io/docs/hands-on/install-flyctl/>.
2. `fly auth signup` (or `fly auth login` if you already have an account).
3. From the repo root:

   ```powershell
   cd backend
   fly launch --no-deploy --copy-config
   ```

   When prompted, accept the existing `fly.toml`. Pick an app name (lowercase,
   unique across Fly).
4. Set secrets (one shot):

   ```powershell
   fly secrets set `
     JWT_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(48))") `
     POSTGRES_USER=neondb_owner `
     POSTGRES_PASSWORD='your-neon-password' `
     POSTGRES_DB=neondb `
     POSTGRES_HOST=ep-cool-name-123456.ap-southeast-1.aws.neon.tech `
     POSTGRES_PORT=5432 `
     POSTGRES_SSLMODE=require `
     BACKEND_CORS_ORIGINS='[\"https://your-frontend.vercel.app\"]' `
     ALLOW_REGISTRATION=true
   ```

5. Deploy:

   ```powershell
   fly deploy
   ```

6. Copy your backend URL (`fly status` → `Hostname`). You'll use it as
   `NEXT_PUBLIC_API_BASE_URL` for the frontend.

> The first deploy also runs `alembic upgrade head`, creating all tables and
> applying the multi-user migration.

### After deploy: register your users

Open `https://<your-fly-app>.fly.dev/docs` (or use the frontend) and register
via the **Sign up** page (or POST `/api/v1/auth/register`). The very first
registration becomes the admin; anyone can self-register while
`ALLOW_REGISTRATION` is `true` (the default). To lock the instance to existing
users afterwards:

```powershell
fly secrets set ALLOW_REGISTRATION=false
```

### Cross-site auth cookie (REQUIRED in production)

The refresh token is delivered in an httpOnly cookie. When the frontend
(Vercel) and backend (Fly) are on different domains, the browser treats the
cookie as cross-site, so it is only sent when marked `SameSite=None; Secure`:

```powershell
fly secrets set AUTH_COOKIE_SAMESITE=none AUTH_COOKIE_SECURE=true
```

For a same-site local setup (both on `localhost`) the defaults
(`lax` / not-secure) work as-is.

### Google sign-in (optional)

1. In the [Google Cloud Console](https://console.cloud.google.com/apis/credentials),
   create an **OAuth 2.0 Client ID** of type **Web application**.
2. Add your frontend origin(s) under **Authorized JavaScript origins**
   (e.g. `http://localhost:3000` and `https://your-frontend.vercel.app`).
3. Copy the Client ID and set it on **both** sides (they must match):

   ```powershell
   fly secrets set GOOGLE_CLIENT_ID=<client-id>.apps.googleusercontent.com
   ```

   In Vercel, set `NEXT_PUBLIC_GOOGLE_CLIENT_ID` to the same value.

If `GOOGLE_CLIENT_ID` / `NEXT_PUBLIC_GOOGLE_CLIENT_ID` are left blank, the
Google button is hidden and only email/password sign-in is available.

---

## 3. Vercel (Next.js frontend)

1. Push the repo to GitHub.
2. Go to <https://vercel.com/new>, import the repo, and set the **Root
   Directory** to `frontend`.
3. Set the environment variable:
   - `NEXT_PUBLIC_API_BASE_URL` = `https://<your-fly-app>.fly.dev`
   - `NEXT_PUBLIC_GOOGLE_CLIENT_ID` = your Google OAuth Web client ID (optional;
     leave unset to hide the Google button)
4. Click Deploy.

> The CORS allow-list on the backend must include the Vercel URL. If you set it
> in step 2.4 above you're done; otherwise update via
> `fly secrets set BACKEND_CORS_ORIGINS='["https://your-frontend.vercel.app"]'`.

---

## Updating the deployment

| Change            | What to run                                           |
| ----------------- | ----------------------------------------------------- |
| Backend code      | `cd backend && fly deploy`                            |
| Backend DB schema | Same — migrations run on container start              |
| Frontend code     | `git push` (Vercel auto-deploys)                      |
| Backend env var   | `fly secrets set KEY=VALUE` then `fly deploy --strategy immediate` |
| Frontend env var  | Update in Vercel UI → redeploy                        |

---

## Cost & free-tier limits

| Service | Free allowance                                          |
| ------- | ------------------------------------------------------- |
| Neon    | 0.5 GB storage, unlimited reads, auto-suspend           |
| Fly.io  | 3 shared-cpu-1x / 256 MB machines + 160 GB egress/month |
| Vercel  | 100 GB bandwidth, unlimited static deploys              |

Far more than enough for a personal/small-group portfolio tracker. If Fly
prompts for a card to verify, it's only used for *paid* usage above the free
allowance — you stay free as long as you keep `min_machines_running = 1` and
the single 256 MB machine.
