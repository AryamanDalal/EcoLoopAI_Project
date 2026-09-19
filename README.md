# EcoLoop

[![CI](https://github.com/AryamanDalal/EcoLoopAI_Project/actions/workflows/ci.yml/badge.svg)](https://github.com/AryamanDalal/EcoLoopAI_Project/actions/workflows/ci.yml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

EcoLoop generates AI images of whales and turns user feedback on them into a growing, labeled dataset for training real whale-detection computer vision models. It started as a Duke University capstone project (CompSci 408, with the Duke MaRRS Lab) and is now maintained as an independent research tool.

## Why

Training a computer vision model to spot whales from drone or aerial footage takes a large, labeled image dataset, and real whale imagery is scarce and expensive to collect. EcoLoop lets users generate synthetic whale images with fine-tuned diffusion models, rate them for quality and accuracy, and feeds the highest-rated results into a dataset researchers can use to train detection models.

## Features

- **Image generation** — prompt-driven whale image generation via Replicate (FLUX.1 [dev] and SDXL 1.0) or HuggingFace-hosted models, including LoRA adapters fine-tuned per species.
- **LoRA training** — import an existing HuggingFace LoRA, or train a new one on Replicate from an uploaded, captioned image set, with live progress over Server-Sent Events.
- **Automated quality scoring** — every uploaded or generated image is scored with CLIP (`openai/clip-vit-base-patch32`) against a whale-species reference embedding before it enters the rating pool.
- **Community rating** — users rate generated images 1–5 stars; high-rated images are prioritized for the research dataset.
- **Ambient background video player** — a from-scratch Media Source Extensions (MSE) streaming player (`/background-player`) built to solve connection-exhaustion issues with the native `<video>` element under fragmented-MP4 playback.
- **Standalone Replicate deployment** — `replicate_model/` packages a generic SDXL + dynamic-LoRA-loading model deployable to Replicate independently of the main app.

## Tech Stack

| Layer              | Technology                                                                  |
| ------------------ | --------------------------------------------------------------------------- |
| Frontend           | Next.js 15, React 19, TypeScript, Tailwind CSS 4                            |
| Backend            | FastAPI, Python 3.11, Pydantic                                              |
| Database / Storage | Supabase (PostgreSQL + Storage); schema in `backend/supabase/migrations`    |
| Auth               | Self-built JWT (`python-jose`, `bcrypt`)                                    |
| AI / Inference     | Replicate (FLUX.1 [dev], SDXL 1.0, LoRA trainers), HuggingFace Hub, Cog     |
| Scoring            | CLIP ViT-B/32 via `transformers` + CPU-only `torch`                         |
| Testing            | pytest (backend), Playwright (frontend end-to-end)                          |

See [ROADMAP.md](ROADMAP.md) for where the architecture is headed (self-hosted Postgres, Cloudflare R2, a formal job queue) versus what is implemented today.

## Architecture

```mermaid
graph TD
    User[End User] -->|HTTP/Browser| Frontend[Next.js Frontend]
    Frontend -->|REST + SSE, JWT bearer| Backend[FastAPI Backend]
    Backend -->|Generate / Train| Replicate[Replicate / HuggingFace]
    Replicate -->|Image URL, webhook| Backend
    Backend -->|Supabase client / SQLAlchemy| DB[(PostgreSQL)]
    Backend -->|Image files| Storage[Supabase Storage]
    Backend -->|CLIP scoring, local CPU| CLIP[CLIP ViT-B/32]
```

Full write-ups: [Architecture](doc/technical_docs/Architecture.md) · [Backend](doc/technical_docs/backend.md) · [Frontend](doc/technical_docs/frontend.md) · [Database](doc/technical_docs/database/database.md)

## Model Training

The per-species SDXL LoRA adapters used for image generation (blue whale, minke whale) are trained offline, not by the app itself. [`training/`](training/README.md) has the vendored DreamBooth-LoRA training script and the Colab notebooks used to produce and evaluate them, along with notes on how that offline work connects to `replicate_model/` and the backend's LoRA-inference path at request time. Trained weights are not committed to this repo; see that README for reproduction steps.

### Model licenses

The default generation models are hosted on Replicate and are **not** part of this repository's GPLv3 license:

- **FLUX.1 [dev]** (`black-forest-labs/flux-dev-lora`, the `flux` model type) is released under the FLUX.1 [dev] Non-Commercial License. Commercial use of its outputs requires a separate license from Black Forest Labs.
- **Stable Diffusion XL 1.0** (`stabilityai/stable-diffusion-xl-base-1.0`, the `sdxl` model type and the base of `replicate_model/`) is released under the CreativeML Open RAIL++-M license, which carries use-based restrictions.
- **CLIP ViT-B/32** (`openai/clip-vit-base-patch32`, used for scoring) is MIT licensed.

Check those licenses before using generated images outside research. Details and links are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Quick Start

### Prerequisites

- **Node.js 20+** (CI and the Docker image use Node 22; `frontend/package.json` declares `engines.node >= 20`).
- **Python 3.11** (pinned in `backend/.python-version`; CI, Railway and the Docker image all use it).
- **Docker** — required: the Supabase CLI runs the local database, API and storage in Docker. Docker Compose 2.24 or newer (`docker compose`) is additionally needed for Option B below.
- **[Supabase CLI](https://supabase.com/docs/guides/cli)** for the local database stack.
- A **[Replicate](https://replicate.com/) API token** for image generation and LoRA training.
- Windows: use WSL2. The scripts and commands below assume a POSIX shell.

### 1. Configure environment variables

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

`backend/.env.example` explains every variable and where to get it. The frontend defaults work as-is for local development. The full reference is [doc/app_maintenance/Configuration.md](doc/app_maintenance/Configuration.md).

### 2. Start the local database

```bash
cd backend
supabase start     # first run: pulls images, applies migrations/*.sql and seed.sql
supabase status    # prints the values you need again at any time
```

Copy the printed values into `backend/.env`, line for line:

| `supabase status` line | `backend/.env` key           |
| ---------------------- | ---------------------------- |
| `API URL`              | `SUPABASE_URL`               |
| `anon key`             | `SUPABASE_ANON_KEY`          |
| `service_role key`     | `SUPABASE_SERVICE_ROLE_KEY`  |
| `DB URL`               | `DATABASE_URL`               |

Then set `REPLICATE_API_TOKEN` and, if you plan to train LoRAs, `REPLICATE_USERNAME` (the account that owns the token).

The schema lives entirely in `backend/supabase/migrations/*.sql`; `seed.sql` adds six whale species, prompt tags and a local dev account. `supabase db reset` drops and rebuilds the local database from those files whenever you need a clean slate. See [backend/supabase/README.md](backend/supabase/README.md) and [doc/technical_docs/database/seeding.md](doc/technical_docs/database/seeding.md).

### 3. Run it

**Option A — local dev (best for editing code):**

```bash
# Terminal 1: backend
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt      # runtime deps plus black, pylint, pytest
python scripts/preflight_check.py        # validates .env, Supabase reachability, migrations, buckets
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2: frontend
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>. The API runs at <http://localhost:8000>; interactive OpenAPI docs are at <http://localhost:8000/docs> (ReDoc at `/redoc`, liveness at `/health`). In development `next dev` proxies `/api/v1/*` to the backend (`API_PROXY_TARGET`, default `http://127.0.0.1:8000`), so the browser only talks to port 3000.

First-run notes:

- The first upload or generation (or the first startup with unscored images) downloads the CLIP model `openai/clip-vit-base-patch32` (about 600 MB) into `~/.cache/huggingface`. No HuggingFace token is needed for it; `HF_TOKEN` is only required for `MODEL_PROVIDER=huggingface` or private LoRA repos.
- Scoring compares each image to `backend/whale_species_centroid.pt`, a committed CLIP ViT-B/32 centroid of reference humpback photos. Regenerate it with `python scripts/create_whale_centroid.py <images_dir>` if you change the reference set.
- Torch is installed CPU-only (`requirements.txt` adds the PyTorch CPU wheel index); no GPU is needed locally. GPU work runs on Replicate.

### 4. Log in

- **Seeded dev account (local Supabase only):** `seed.sql` creates `dev@ecoloop.local` with password `local-dev-only-changeme` (role `researcher`, verified and approved). Never load `seed.sql` into a hosted database.
- **Registering a new account:** submit the form at `/register`. Self-registration is auto-approved, but the email address must be verified before login works. With no email backend configured and `ENVIRONMENT=development`, the backend prints the link to its terminal as `[EMAIL] Verification link: http://localhost:3000/verify-email?token=...`; open it to activate the account. Outside development the token is redacted from the log, so configure SMTP (`SMTP_EMAIL`/`SMTP_PASSWORD`, plus `SMTP_HOST`/`SMTP_PORT`) or Resend (`RESEND_API_KEY`, `EMAIL_FROM`) for real delivery.
- **Admin account:** admin-only endpoints (`/api/v1/admin/*`: list users, approve, invite) need a user with role `admin`. Set **both** `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD` in `backend/.env` before the first start in development; the account is created at startup and the variables can be removed afterwards. Invited users receive a link to `/accept-invite?token=...` where they choose a password.
- The landing page (`/`), `/contact` and `/background-player` are public; everything under `/tool` and `/profile` redirects to `/login`.

**Option B — Docker Compose:**

```bash
docker compose up --build
```

Compose builds and runs the backend and frontend only; Supabase still runs on the host via `supabase start`. Inside a container `127.0.0.1` is the container itself, so in `backend/.env` use `SUPABASE_URL=http://host.docker.internal:54321` and `DATABASE_URL=postgresql://postgres:postgres@host.docker.internal:54322/postgres`. The backend rewrites `host.docker.internal` back to `localhost` in image URLs it returns to the browser. The frontend image is built with `NEXT_PUBLIC_API_URL=/api/v1` and `API_PROXY_TARGET=http://backend:8000` as **build args**: Next.js writes the `/api/v1` rewrite into the build, so these cannot be changed at container start. `frontend/.env.local` is optional for Compose. Log in with the `seed.sql` account (`dev@ecoloop.local`): the in-app dev-user bootstrap is skipped when the database host is not `localhost`, so it does not run inside the container.

## Testing

```bash
# Backend: activates .venv (creating it and installing requirements-dev.txt on first run), runs pytest with TESTING=true
cd backend && ./run_tests.sh
# equivalent by hand
cd backend && pip install -r requirements-dev.txt && TESTING=true python -m pytest tests/ -v
cd backend && black --check .

# Frontend: lint, type-check, formatting, production build
cd frontend && npm run lint && npm run typecheck && npm run format:check && npm run build

# Frontend end-to-end (Playwright). Runs against the production build from `npm run build`,
# on port 3100. Every /api/v1 call is mocked inside the specs, so no backend or database is needed.
cd frontend && npx playwright install chromium   # add --with-deps on Linux
npm run build && npx playwright test --project=chromium
npm run test:e2e                                 # all four projects: chromium, firefox, webkit, mobile-chrome
```

`TESTING=true` makes the backend load `backend/.env.test` (placeholder values, no real credentials) instead of `.env`.

CI (`.github/workflows/ci.yml`) runs three jobs on every push and pull request to `main`: `backend-tests` (`black --check .` and pytest on Python 3.11), `frontend-checks` (`prettier --check`, `eslint`, `next build`, then `tsc --noEmit` on Node 22) and `frontend-e2e` (production build plus the Playwright suite in Chromium). Dependabot opens weekly grouped update PRs for GitHub Actions, pip and npm.

## Project Layout

```text
.github/          CI workflow, Dependabot, issue and PR templates
backend/          FastAPI application, tests, Supabase migrations and seed, utility scripts
frontend/         Next.js application and Playwright end-to-end tests
replicate_model/  Standalone Cog/Replicate deployment (SDXL + dynamic LoRA)
training/         Offline LoRA training script and notebooks (produces the adapters replicate_model/ loads)
doc/              Architecture, maintenance, and user-facing documentation
docker-compose.yaml  Backend + frontend containers for a local full-stack run
```

Values a fork must change: `REPLICATE_USERNAME`, `REPLICATE_MODEL` / `SDXL_DEV_LORA_MODEL` (and the other model identifiers in `backend/app/core/settings.py`, which default to the original author's Replicate deployments), `NEXT_PUBLIC_API_URL` or `NEXT_PUBLIC_FALLBACK_API_URL` for a hosted frontend, `NEXT_PUBLIC_VIDEO_CDN_BASE_URL` if you host your own video library, and `image:` in `replicate_model/cog.yaml`.

## Documentation

- [doc/technical_docs/](doc/technical_docs/) — [Architecture](doc/technical_docs/Architecture.md), [Backend](doc/technical_docs/backend.md), [Frontend](doc/technical_docs/frontend.md), [Database](doc/technical_docs/database/database.md), [Seeding and bootstrap](doc/technical_docs/database/seeding.md)
- [doc/app_maintenance/](doc/app_maintenance/) — [Installation](doc/app_maintenance/Installation.md), [Configuration (environment variables)](doc/app_maintenance/Configuration.md), [Deployment](doc/app_maintenance/Deployment.md), [Dependencies](doc/app_maintenance/Dependencies.md), [Data management](doc/app_maintenance/DataManagement.md)
- [doc/user_docs/](doc/user_docs/) — [User guide](doc/user_docs/UserGuide.md) and [FAQ](doc/user_docs/FAQ.md)
- [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md) — per-package orientation, scripts and conventions
- [backend/supabase/README.md](backend/supabase/README.md) — migrations versus seed data
- [replicate_model/README.md](replicate_model/README.md) and [training/README.md](training/README.md) — the inference deployment and the offline training work
- [ROADMAP.md](ROADMAP.md) — architecture direction and current-versus-planned status
- [BACKLOG.md](BACKLOG.md) — near-term work and known issues
- [CHANGELOG.md](CHANGELOG.md) — release history
- [SECURITY.md](SECURITY.md) — reporting vulnerabilities and security-relevant settings

## Contributing

Bug reports, feature requests, and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Copyright (C) 2025-2026 Aryaman Dalal

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the [LICENSE](LICENSE) file for the full text.

Third-party code, fonts and models with their own licenses (the vendored Apache-2.0 training script, the Aileron and Caveat fonts, and the FLUX.1 [dev], SDXL and CLIP models) are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The Duke University and Duke MaRRS Lab names are used only to describe the project's origin; they are not licensed by this project, and the logo and media under `frontend/public/` are not covered by the GPL. Do not use them to imply endorsement of a fork. The hero videos and photos were stripped of location and camera metadata before publication.

## Acknowledgments

EcoLoop began as a capstone project for Duke University's CompSci 408 with the Duke Marine Robotics & Remote Sensing (MaRRS) Lab, and has continued as an independent study.
