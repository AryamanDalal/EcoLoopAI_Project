# Installation & Maintenance Guide

This page lists what a machine needs and where the step-by-step instructions live. The commands themselves are kept in one place each so they cannot drift: local development in the README [Quick Start](../../README.md#quick-start), hosted deployment in [Deployment.md](Deployment.md), database initialization in [database/seeding.md](../technical_docs/database/seeding.md).

## Requirements

### Every environment

- Outbound HTTPS access to Supabase (local CLI stack or Supabase Cloud), Replicate, and the HuggingFace Hub (the CLIP model is downloaded on first use; about 600 MB).
- A [Replicate](https://replicate.com/) account with billing enabled and an API token.
- A Supabase project (hosted) or Docker for the Supabase CLI's local stack.

### Local development (Option A in the README)

- **Node.js** 20 or newer (CI and the Docker image use 22).
- **Python** 3.11, as pinned in `backend/.python-version`, the Dockerfile and CI. The code uses 3.10+ union syntax and is only tested on 3.11, so use the pinned version.
- **Supabase CLI** and Docker, for `supabase start`.
- About 3 GB of disk for the Python environment (CPU torch and transformers) plus the CLIP model cache.

Steps, in short: copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`; `supabase start` from `backend/` and copy its output into `.env`; `pip install -r requirements-dev.txt` (runtime dependencies plus black, pylint and pytest; `requirements.txt` is the runtime-only subset) in a virtualenv; `python scripts/preflight_check.py`; `python -m uvicorn app.main:app --reload --port 8000`; `npm install && npm run dev` in `frontend/`. The README has the exact commands. A plain PostgreSQL server is not sufficient: the backend uses Supabase's REST and Storage APIs, so it needs a Supabase stack, local or hosted.

### Docker Compose (Option B in the README)

- Docker Engine with the Compose v2 plugin, version 2.24 or newer (`docker compose`, not `docker-compose`); `docker-compose.yaml` uses the long `env_file` syntax added in 2.24.
- `backend/.env` must point at the host's Supabase stack through `host.docker.internal` (see [Deployment.md](Deployment.md#5-docker-compose-whole-stack-on-one-host)).

```bash
docker compose up --build
docker compose logs -f
```

The frontend is served on port 3000 and the backend on 8000, both bound to `127.0.0.1`.

### Production

See [Deployment.md](Deployment.md) for the Railway, Vercel, Docker and hosted-Supabase configuration, and [Configuration.md](Configuration.md) for every variable.

## Verifying an installation

- `python scripts/preflight_check.py` (from `backend/`) checks `.env`, the Supabase API, the `Images` bucket and that migrations and seed data are applied.
- `GET http://localhost:8000/health` returns `{"status": "healthy", ...}`; `http://localhost:8000/docs` shows the API.
- `cd backend && ./run_tests.sh` runs the backend suite against `.env.test` (no services needed).
- `cd frontend && npm run lint && npm run typecheck && npm run build` mirrors the CI checks; `npm run test:e2e` runs Playwright against that build with every API call mocked.

## Maintenance

- **Dependencies**: `backend/requirements.txt` is fully pinned and `frontend/package-lock.json` is committed; Dependabot (`.github/dependabot.yml`) opens weekly grouped update PRs for pip, npm and GitHub Actions. Versions in use are listed in [Dependencies.md](Dependencies.md).
- **Schema changes**: add a file under `backend/supabase/migrations/` (see `backend/supabase/README.md`), run `supabase db reset` locally, and `supabase db push` for hosted projects. If `auth_users` changes, update `backend/app/db/models.py` too.
- **Secrets**: rotation procedures and sensitivity levels are in [DataManagement.md](DataManagement.md).
- **CLIP reference**: regenerate `backend/whale_species_centroid.pt` with `scripts/create_whale_centroid.py` if the target species or imagery changes ([seeding.md](../technical_docs/database/seeding.md#regenerating-the-clip-centroid)).
