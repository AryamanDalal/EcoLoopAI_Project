# Deployment Guide

How the pieces are hosted and what a fork must configure. Variable meanings are in [Configuration.md](Configuration.md); local development is covered by the README Quick Start and [Installation.md](Installation.md).

## Topology

| Tier | Hosting used by the project | Alternatives shipped in the repo |
| --- | --- | --- |
| Frontend (Next.js) | Vercel | `frontend/Dockerfile` (standalone server), Docker Compose |
| Backend (FastAPI) | Railway (`backend/railway.toml`, `backend/Procfile`) | `backend/Dockerfile`, Docker Compose |
| Postgres + Storage | Hosted Supabase project | Supabase CLI local stack (development only) |
| GPU work | Replicate (generation, training) and the project's own Cog model | — |
| Email | SMTP or Resend | Console logging (development only) |

Deploy in this order: Supabase project, Replicate model (optional), backend, frontend.

## 1. Supabase project

1. Create a project and note, from Project Settings, the API URL, anon key, service-role key and the database connection string (direct host `db.<ref>.supabase.co`; the session-pooler string is optional for `DATABASE_POOL_URL`).
2. Apply the schema from `backend/`:

   ```bash
   supabase login
   supabase link --project-ref <project-ref>
   supabase db push          # applies backend/supabase/migrations/*.sql in order
   ```

   Do **not** run `backend/supabase/seed.sql` against the project; it creates a login with a public password. See [database/seeding.md](../technical_docs/database/seeding.md) for what to insert instead (species rows, first admin).
3. Storage: create a public bucket named `Images` and a bucket named `training-files`, or let the backend create them on first use. `Images` must be public because image URLs are served straight to the browser.
4. Row Level Security is enabled on every table by the migrations with no anon policies, so the anon key exposes nothing. Keep it that way; the backend only ever uses the service-role key.

## 2. Replicate model (optional)

Image generation and training use public Replicate models plus one model of the project's own: `replicate_model/` (SDXL base with LoRA loading by HuggingFace repo id). The defaults in `settings.py` point at the original author's push of that model, which works for anyone with a Replicate token but is outside your control. To deploy your own copy follow [`replicate_model/README.md`](../../replicate_model/README.md), then set `SDXL_DEV_LORA_MODEL` and `REPLICATE_MODEL` to the new `owner/name:version`.

Training always requires `REPLICATE_USERNAME` to be the account that owns `REPLICATE_API_TOKEN`; destination models are created under that account with `REPLICATE_MODEL_VISIBILITY` (default `private`).

## 3. Backend on Railway

`backend/railway.toml` selects the Nixpacks builder (Python version from `backend/.python-version`, 3.11), installs `requirements.txt`, starts `uvicorn app.main:app` on `$PORT`, and health-checks `GET /health`. `backend/Procfile` mirrors the start command for Heroku-style platforms. Set the service root to `backend/`.

Required variables:

| Variable | Value |
| --- | --- |
| `ENVIRONMENT` | `production` — switches CORS to the allow-list, disables the local bootstrap, `create_all`, admin seed and full email links in logs, and makes unsigned webhooks fail. |
| `ALLOWED_ORIGINS` | The frontend origin(s), comma-separated, e.g. `https://app.example.com`. |
| `AUTH_SECRET_KEY` | A random value. The app refuses to start in production with the placeholder. |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL` | From step 1. Add `DATABASE_POOL_URL` if the direct host does not resolve from the platform. |
| `REPLICATE_API_TOKEN`, `REPLICATE_USERNAME` | Your Replicate account. |
| `REPLICATE_WEBHOOK_BASE_URL` | The backend's public URL, e.g. `https://api.example.com`. The app registers `<base>/api/v1/webhooks/replicate/training` with each training job. |
| `REPLICATE_WEBHOOK_SECRET` | The signing secret from the Replicate dashboard. Without it every webhook is rejected in production and status updates rely on the poller alone. |
| `FRONTEND_URL` | The frontend's public URL, used in emailed links. |
| `SMTP_EMAIL` + `SMTP_PASSWORD` (+ `SMTP_HOST`, `SMTP_PORT`) or `RESEND_API_KEY` + `EMAIL_FROM` | An email backend. Without one, users cannot receive verification links and cannot log in. |

Optional: `HF_TOKEN` (only for `MODEL_PROVIDER=huggingface` or private LoRA repos), `MAX_UPLOAD_BYTES`, model identifier overrides. Never set `DEV_AUTH_BYPASS_ENABLED` or `INITIAL_ADMIN_*` on the deployed service.

Operational notes:

- The first request that needs CLIP (an upload, a generation, or startup reconciliation of unscored images) downloads `openai/clip-vit-base-patch32` (about 600 MB) into the HuggingFace cache. On a platform with an ephemeral filesystem this repeats on every deploy; budget for it in the health-check start period (the Dockerfile uses 90 s).
- `backend/whale_species_centroid.pt` must be present in the deployed tree; it is committed and included in the Docker image on purpose.
- Image generation state and SSE subscriptions are process-local, so run a single uvicorn worker.
- Nothing in the app rate-limits requests; put the service behind your platform's or a proxy's limits.

### Backend with Docker instead

`backend/Dockerfile` builds a `python:3.11-slim` image with CPU-only torch, runs as a non-root user with a writable `HF_HOME`, exposes 8000 and includes a `/health` HEALTHCHECK. Supply the same variables through `--env-file` or your orchestrator.

## 4. Frontend on Vercel

Import the repository with the root directory set to `frontend/` (Next.js is auto-detected; `npm run build`, Node 20 or newer per `package.json`'s `engines`). Set the environment variables before the first build, because they are inlined at build time:

| Variable | Value |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | The backend origin plus prefix, e.g. `https://api.example.com/api/v1`. Required when the API is on another origin; without it the browser only tries same-origin `/api/v1`, which does not exist on Vercel. |
| `NEXT_PUBLIC_VIDEO_CDN_BASE_URL` | Your bucket for the background-player media (optional; the page falls back to the original project's bucket). |

Add the Vercel domain to the backend's `ALLOWED_ORIGINS`. The Next.js proxy rewrite is not used on Vercel (no `API_PROXY_TARGET`), so CORS on the backend must allow the frontend origin. Every response carries the security headers from `next.config.ts` (`X-Frame-Options: DENY` among them, so the app cannot be embedded in an iframe).

## 5. Docker Compose (whole stack on one host)

`docker-compose.yaml` at the repository root builds both images and wires the frontend's `/api/v1` to the backend container:

```bash
docker compose up --build      # then open http://localhost:3000
```

- The frontend image is built with `NEXT_PUBLIC_API_URL=/api/v1` and `API_PROXY_TARGET=http://backend:8000` as build args, so the browser talks to the frontend's own origin and the Next server forwards to the backend. Both values are fixed at build time; changing them means rebuilding.
- The backend reads `backend/.env`. Supabase is not part of the stack: run `supabase start` on the host and set `SUPABASE_URL=http://host.docker.internal:54321` and `DATABASE_URL=postgresql://postgres:postgres@host.docker.internal:54322/postgres` (not `127.0.0.1`, which inside the container is the container itself). `extra_hosts` makes that name resolve on Linux.
- `frontend/.env.local` is loaded if present for server-side values only; `NEXT_PUBLIC_*` entries in it are ignored at runtime.
- The network enables IPv6 and the backend image prefers IPv4 in `gai.conf`, so hosted Supabase (dual-stack) is reachable either way.

## 6. After deploying

1. `GET https://<backend>/health` returns `{"status": "healthy", "message": "EcoLoop API is running"}`; `/docs` shows the OpenAPI UI.
2. Register an account from the frontend and confirm the verification email arrives (or check the backend logs for a redacted warning, which means no email backend is configured).
3. Create the first admin as described in [seeding.md](../technical_docs/database/seeding.md), then use `POST /api/v1/admin/users/invite` for further users.
4. Start one training job and confirm the Replicate dashboard shows the webhook delivered; a 401 in the backend logs means `REPLICATE_WEBHOOK_SECRET` does not match.
