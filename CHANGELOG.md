# Changelog

All notable changes to this project are documented here. Format loosely follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.0] - 2026-09-19 — Initial Public Release

EcoLoop began as a Duke University capstone project (CompSci 408, "app_whales") and has continued as an independent study. This is its first public release, cleaned up and reorganized from the private development history.

### Added

- FastAPI backend with JWT-based auth, Supabase/Postgres persistence, and a provider abstraction over Replicate and HuggingFace for image generation.
- LoRA fine-tuning pipeline: import a HuggingFace-hosted adapter or train a new one on Replicate from an uploaded, captioned image set, tracked through to completion via Server-Sent Events.
- CLIP-based automated scoring of uploaded and generated images against a whale-species reference embedding.
- Next.js/TypeScript frontend: image generation tool, rating queue, dataset upload, LoRA training page, and a from-scratch MSE-based streaming background video player.
- A standalone Cog/Replicate deployment (`replicate_model/`) for a generic SDXL-plus-dynamic-LoRA inference model.
- End-to-end test coverage (Playwright) across auth, generation, rating, upload, and accessibility flows; a backend pytest suite.

### Changed (since the private capstone/independent-study history)

- Removed the demo login account from the application code. The only remaining seeded account is the local-development `dev@ecoloop.local` user in `backend/supabase/seed.sql`, whose placeholder password is documented in that file; never load `seed.sql` into a hosted database.
- Fixed a password-hashing bug that crashed registration for long passwords.
- Fixed an image-asset case-sensitivity bug that would have broken image loading on case-sensitive (Linux/Docker) deployments.
- Removed the unused service, repository and API code for several scaffolded features (activity log, model checkpoints, tags, dataset batching). Their tables, and the legacy `public.users` profile table that the `on_auth_user_created` trigger still populates, remain in the migrations and seed data so they can be picked back up later; see `doc/technical_docs/database/database.md` ("Tables defined but not yet wired into the API") and [ROADMAP.md](ROADMAP.md).

### Pre-release polish (2026-09-19)

A final pass over every part of the repository before publication.

#### Security

- `POST /api/v1/clip/evaluate` now requires a bearer token and only fetches `image_url` values whose host matches `SUPABASE_URL` (SSRF guard); unknown images return 404 and download failures 400.
- `POST /api/v1/webhooks/replicate/training` fails closed: without `REPLICATE_WEBHOOK_SECRET` it returns 401 unless `ENVIRONMENT=development`.
- Settings refuse to start outside development while `AUTH_SECRET_KEY` is still one of the shipped placeholder values, and warn when it is shorter than 32 characters.
- Row Level Security is enabled on every public table by `20260919_enable_rls_all_tables.sql`, with no `anon`/`authenticated` policies; the anon key shipped to browsers can no longer read or write tables directly.
- Fixed an open-redirect bypass in the frontend's post-login `redirect` handling (`//host` and `/\host` are rejected).
- Upload validation checks the image bytes (JPEG/PNG/WebP/GIF), not only the declared content type; non-images return 415 and files above `MAX_UPLOAD_BYTES` (default 10 MiB) return 413.
- The hero videos and photos under `frontend/public/` had GPS and camera metadata stripped before publication.
- Login runs a dummy bcrypt check for unknown emails to remove the timing oracle; success logs record user ids instead of email addresses.
- `INITIAL_ADMIN_EMAIL` no longer has a default; an admin is seeded only when both `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD` are set.
- Next.js responses carry `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy` and a restrictive `Permissions-Policy`. The app can no longer be embedded in an iframe.
- `torch.load` uses `weights_only=True`; the CLIP downloader identifies itself as `EcoLoop-CLIP/1.0` instead of spoofing a browser.

#### Onboarding fixes

- `20260312_create_auth_users.sql` creates `public.auth_users` from the Supabase migrations, so `supabase start` works on a fresh clone. Alembic and the SQLAlchemy `create_all` dependency for schema creation are gone (`create_all` remains only as a development safety net).
- `20260323_fix_auth_users_fk_constraints.sql` was renamed to `20260324_...` because it shared the `20260323` version prefix with another migration; the Supabase CLI keys `schema_migrations` on that prefix, and CI now fails on duplicates.
- `20260601_create_contact_messages.sql` creates the contact form's table, which previously existed only when the dev bootstrap created it.
- `backend/Dockerfile` uses `python:3.11-slim`, a non-root user with a writable HuggingFace cache, and a `/health` healthcheck; `docker-compose.yaml` passes `NEXT_PUBLIC_API_URL=/api/v1` and `API_PROXY_TARGET=http://backend:8000` as frontend build args, fixing the 404 on every API call in the Compose stack.
- `backend/.env.example` and `frontend/.env.example` were rewritten with the exact `supabase status` mapping, the `host.docker.internal` note for Compose, and every variable the settings actually read.
- `python scripts/preflight_check.py` validates the backend configuration before the first start.
- The frontend no longer hardcodes the original author's hosted backend as a fallback; set `NEXT_PUBLIC_API_URL` or the new optional `NEXT_PUBLIC_FALLBACK_API_URL` at build time.

#### New in this pass

- Admin invite flow completes at `/accept-invite?token=...` (`POST /api/v1/users/accept-invite`), where the invited user sets a password.
- `ResendEmailService` sends real mail through the Resend API (`RESEND_API_KEY`, `EMAIL_FROM`); SMTP delivery reads `SMTP_HOST`/`SMTP_PORT` in addition to `SMTP_EMAIL`/`SMTP_PASSWORD`.
- `REPLICATE_MODEL_VISIBILITY` (default `private`) controls the visibility of destination models created for training jobs; they were previously always public.
- `GET /api/v1/images/generation/{id}/status` includes `clip_score` and `clip_status`, and is limited to the generation's owner.
- Training pairs accept an optional `original_filename`, preserved in `training_images`.
- Beluga and gray whale are selectable in the generation tool (species now carry a `toothed`/`baleen` group).
- `.github/dependabot.yml`, `backend/requirements-dev.txt`, `backend/.python-version` (3.11), `frontend/.prettierignore`, root `.gitattributes`, `THIRD_PARTY_NOTICES.md`, and an issue-template chooser with a private security-advisory link.

#### Behavior changes

- Startup no longer blocks on training-job and CLIP reconciliation; both run as background tasks. CLIP reconciliation re-scores only `PENDING_CLIP` images with no score that are younger than 7 days; `CLIP_FAILED` is final.
- Flux LoRAs trained on Replicate are now applied at generation time through `flux-dev-lora` (they were silently ignored before). The SDXL silent fallback to the base model is gone in both the backend and `replicate_model/predict.py`; a LoRA that fails to load fails the prediction.
- A training job whose ZIP build or submission fails is marked `FAILED` with an error message instead of staying `pending`.
- Invalid `model_type` values in the LoRA endpoints return 422 (schema validation) instead of 400.
- Email transport failures after register/invite/approve are logged and no longer fail the request.
- The dev bootstrap only ensures the storage buckets and the local dev user exist; JSON species/image seeding and runtime table creation were removed. `seed.sql` is the only local seed.
- Frontend SSE hooks report connected as soon as the stream opens, so the polling fallback no longer starts while SSE is healthy.
- The frontend footer credits the MaRRS Lab and links the GPLv3 license instead of an "all rights reserved" line.

#### Removed

- `POST /api/v1/users/login` (duplicate of `POST /api/v1/auth/login`) and the legacy `GET /api/v1/sse/training` alias (`/sse/events` is the only stream).
- The commercially licensed Plusquam Sans font; Aileron (CC0) and Caveat (SIL OFL, via `next/font/google`) remain.
- Hotlinked third-party stock photos from the seed data (`backend/supabase/data/`) and the seed scripts that loaded them.
- Alembic (`backend/alembic/`), the S3 credential settings (`S3_*`), `requirements-deploy.txt`, the unused `@huggingface/inference` npm package, `tailwind.config.ts` (Tailwind 4 reads `@theme` in `globals.css`), and several never-imported modules.

#### Dependencies

- Backend: `requirements.txt` is runtime-only and fully pinned (`torch==2.10.0` from the CPU wheel index, `python-jose[cryptography]==3.5.0`, `bcrypt==5.0.0` replacing passlib, `huggingface_hub==0.36.2`); `fal_client`, `scipy`, `asyncpg`, `boto3` and `alembic` were dropped. Dev tooling moved to `requirements-dev.txt`.
- Frontend: Next.js and `eslint-config-next` 15.5.25, `engines.node >= 20`, Prettier as a dev dependency, new `format:check` script; `package.json` version is 1.0.0 (previously the create-next-app default 0.1.0).
- CI enforces `black --check`, `prettier --check`, `eslint`, `tsc --noEmit`, `next build` and a Chromium Playwright job.

#### Documentation

- README rewritten around the real bootstrap order; new configuration, seeding and deployment guides; `backend/`, `frontend/` and `backend/supabase/` READMEs; corrected `training/` and `replicate_model/` READMEs; every module carries a header comment or docstring.

---

Earlier development history predates this changelog; see [BACKLOG.md](BACKLOG.md) and [ROADMAP.md](ROADMAP.md) for what's next.
