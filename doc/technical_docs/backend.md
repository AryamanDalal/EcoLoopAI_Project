# Backend Technical Design

## Overview

The backend is a FastAPI application that sits between the frontend, the data store (Postgres and object storage on Supabase) and the external AI providers (Replicate, HuggingFace Hub). It is the only component that holds provider credentials or talks to the database.

**Key responsibilities:**

- Validating every request with Pydantic schemas (`app/api/v1/schemas/`).
- Owning authentication and authorization (its own JWT system; see [Authentication](#authentication)).
- Managing persistent state through the repository layer.
- Proxying long-running work (image generation, LoRA training) to the providers, tracking progress, and pushing updates to clients over Server-Sent Events.
- Screening every image with a CLIP model before it reaches human raters.

Interactive API documentation is served by the app itself: Swagger UI at `/docs`, ReDoc at `/redoc`, and the OpenAPI document at `/openapi.json`. They are enabled in every environment because the schema is the primary reference for this owner-facing research tool. `GET /health` is an unauthenticated liveness probe.

See [`backend/README.md`](../../backend/README.md) for commands and [Configuration.md](../app_maintenance/Configuration.md) for every setting.

## Design Decisions & Justifications

### REST, not GraphQL

**Decision:** standard REST endpoints over GraphQL.
**Justification:** the data model is relatively flat (species, images, ratings, models, jobs) and does not need nested queries yet. REST gives predictable performance, simpler debugging and free OpenAPI docs. See [ROADMAP.md](../../ROADMAP.md) for when this might change.

### Repository pattern

**Decision:** database access is isolated behind abstract interfaces in `app/db/repositories/`, with Supabase implementations in `app/db/supabase/`. Services take a repository through an optional constructor argument (`repository: Optional[...] = None`) and default to the Supabase implementation.
**Justification:** business logic in `app/services/` and the endpoint handlers never see the Supabase client, so tests inject fakes and a future move off Supabase (see ROADMAP.md) stays inside one layer.

### Pydantic everywhere

**Decision:** Pydantic models for request/response schemas (`app/api/v1/schemas/`), for the rows read from Postgres (`app/models/`), and for settings (`app/core/settings.py`).
**Justification:** validation at the boundary, one source of truth for each shape, and automatic OpenAPI generation.

### Background work without a queue

**Decision:** long-running work runs as asyncio tasks in the API process, created through `app/core/background.py::spawn`, which keeps a strong reference to each task so it cannot be garbage-collected mid-flight. Image generation returns `202 Accepted` with a `generation_id` and reports progress over SSE; the polling endpoint `GET /images/generation/{id}/status` is the fallback when the stream drops. Generation state lives in an in-memory `GenerationTracker` and expires five minutes after the last status change.
**Justification:** one process, no Redis, no worker fleet. The cost is that state does not survive a restart and a multi-worker deployment would need a shared store; ROADMAP.md tracks the move to a real job queue.

### Three paths to a training-job status

Training jobs run on Replicate. Their status is kept in sync through three overlapping mechanisms, because any one of them can miss an update: the Replicate webhook (`POST /webhooks/replicate/training`, the primary path when `REPLICATE_WEBHOOK_BASE_URL` is set), a per-job background poller spawned when the job starts (so local development works without a public URL), and `reconcile_pending_jobs()` at startup for jobs that were in flight during a restart. All three funnel into `TrainingService.handle_webhook()` so the update logic exists once.

## Tech Stack

- **FastAPI** with uvicorn; a lifespan handler runs startup work.
- **Supabase** — Postgres, Storage, and the PostgREST client used by every repository. Supabase Auth is not used.
- **SQLAlchemy 2 (async) over psycopg 3** — only for the `auth_users` table.
- **python-jose** (HS256 JWTs) and **bcrypt** (password hashing).
- **transformers + torch (CPU)** — the CLIP scorer, `openai/clip-vit-base-patch32`.
- **replicate** SDK and **huggingface_hub** — image generation, LoRA training and LoRA imports.
- **pytest / pytest-asyncio**, **black**, **pylint** — see `requirements-dev.txt`.

## Project Structure

```text
backend/
├── app/
│   ├── main.py                 # FastAPI app, lifespan, CORS, request-ID middleware, /health
│   ├── config.py               # BASE_DIR (the backend/ directory)
│   ├── api/
│   │   ├── dependencies.py     # Service factories, bearer-token parsing, require_admin, dev bypass
│   │   └── v1/
│   │       ├── router.py       # Mounts every endpoint router (prefix /api/v1 is added in main.py)
│   │       ├── endpoints/      # auth, users, admin, images, uploads, ratings, clip, lora, sse, webhooks, contact
│   │       └── schemas/        # Request/response models, one module per resource (incl. contact_schemas.py, uploads_schemas.py)
│   ├── core/
│   │   ├── settings.py         # pydantic-settings model; .env or .env.test (TESTING=true)
│   │   ├── security.py         # JWT create/decode, bcrypt hash/verify, email-verification tokens
│   │   ├── background.py       # spawn(): fire-and-forget asyncio tasks that stay referenced
│   │   └── request_context.py  # ContextVar carrying the X-Request-ID into service logs
│   ├── db/
│   │   ├── database.py         # Async SQLAlchemy engine/session (auth_users only), pooler fallback
│   │   ├── models.py           # SQLAlchemy AuthUser model
│   │   ├── seed.py             # seed_admin_user (opt-in, development startup)
│   │   ├── session.py          # Process-wide Supabase client (service-role key)
│   │   ├── repositories/       # Abstract repository interfaces
│   │   └── supabase/           # Supabase/PostgREST implementations (sb_*_repo.py)
│   ├── models/                 # Pydantic row models mirroring the Postgres tables, enum_types.py
│   └── services/               # Business logic: generation, training, CLIP, uploads, ratings, users, email, SSE broker, bootstrap
├── scripts/                    # preflight_check.py, create_whale_centroid.py, check_whale_centroid.py
├── supabase/                   # Supabase CLI project: config.toml, migrations/*.sql, seed.sql (see its README)
├── tests/                      # pytest suite: test_api/, test_core/, test_services/, test_settings.py
├── whale_species_centroid.pt   # CLIP reference embedding loaded by ClipService (committed on purpose)
├── Dockerfile, .dockerignore   # Container image (python:3.11-slim, CPU torch)
├── Procfile, railway.toml      # Railway / Heroku-style start command
├── requirements.txt            # Runtime dependencies (pinned)
├── requirements-dev.txt        # + black, pylint, pytest
├── pyproject.toml, pytest.ini  # Formatter/linter and test configuration
├── run_tests.sh                # Creates .venv if needed and runs pytest with TESTING=true
├── .env.example, .env.test     # Configuration template; values used by the test suite
└── .python-version             # 3.11 (read by CI and Nixpacks)
```

Every module carries a docstring or header comment explaining its purpose, and non-obvious logic (why training status is reconciled through three paths, why the dev auth bypass exists, why unknown-email logins still run bcrypt) has an explanatory comment at the relevant code.

## API Overview

All routes are mounted under `/api/v1`. Each endpoint module owns its prefix and OpenAPI tag.

| Prefix | Purpose | Auth |
| --- | --- | --- |
| `/auth` | `POST /login` issues the JWT; `GET /me` decodes it into a session. | login: none; me: bearer |
| `/users` | `POST /register`, `POST /verify-email`, `POST /accept-invite`, `GET`/`PUT /profile`. | register/verify/accept-invite: none; profile: bearer |
| `/admin` | `GET /users`, `POST /users/approve`, `POST /users/invite`. | admin role (checked in the database) |
| `/images` | `GET /species` (images for a species, filterable by status), `POST /generate` (202 + SSE), `GET /generation/{id}/status` (owner only). | species: none; others: bearer |
| `/uploads` | `POST` multipart upload; rejects non-images with 415 and files over `MAX_UPLOAD_BYTES` with 413. | bearer |
| `/ratings` | `POST` create/update a rating; `POST /mine` returns the caller's ratings for a set of images. | bearer |
| `/clip` | `POST /evaluate` re-scores a stored image; `image_url` must be on the `SUPABASE_URL` host (SSRF guard). | bearer |
| `/lora` | List/get models, validate and import HuggingFace LoRAs, upload training images, start/list/get/cancel training jobs. Invalid `model_type` is a 422. | bearer |
| `/sse` | `GET /events`: one authenticated stream carrying generation and training events, with 15 s heartbeats. | bearer |
| `/webhooks` | `POST /replicate/training`: signed Replicate callbacks; rejected with 401 when `REPLICATE_WEBHOOK_SECRET` is unset unless `ENVIRONMENT=development`. | HMAC signature |
| `/contact` | `POST` stores a contact-form message. | none |

Error responses use FastAPI's `{"detail": ...}` shape. Every response carries an `X-Request-ID` header (generated or echoed from the request), which is also bound into the service-layer logs through `app/core/request_context.py`, and unhandled exceptions are converted to a generic 500 by the middleware in `main.py`.

## Authentication

### Two data-access stacks, and why

The project started on Supabase Auth and later moved to its own account system. Accounts now live in `public.auth_users`, defined by `app/db/models.py::AuthUser` and created by the SQL migration `backend/supabase/migrations/20260312_create_auth_users.sql` (the two must stay in sync). This one table is read and written through SQLAlchemy over psycopg (`app/db/database.py`) because the auth flow wants transactional row access; every other table goes through the Supabase PostgREST client (`app/db/session.py`, `app/db/supabase/`). `DATABASE_URL` is therefore required alongside the Supabase URL and keys. If the `DATABASE_URL` host fails DNS resolution at startup and `DATABASE_POOL_URL` is set, the engine falls back to the session pooler; this is a DNS-only check.

The original `public.users` profile table still exists for foreign-key compatibility. The `on_auth_user_created` trigger (migration `20260324_fix_auth_users_fk_constraints.sql`) inserts a matching `users` row whenever an `auth_users` row is created, and `UserService.register()` keeps a non-fatal fallback insert for databases without the trigger.

### Tokens

`app/core/security.py` signs HS256 JWTs with `AUTH_SECRET_KEY` (`AUTH_ALGORITHM` is configurable). Two token kinds exist:

- **Access tokens** — issued by `POST /auth/login` with claims `sub` (user id), `email`, `role` and `auth_source`, expiring after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 1440, one day). The frontend sends them as `Authorization: Bearer <token>`; `app/api/dependencies.py` (`get_current_session`, `get_current_user_id`) parses the header and rejects missing claims.
- **Email-verification tokens** — carry `purpose: "email_verification"` and expire after `EMAIL_VERIFICATION_EXPIRE_HOURS` (default 48). The `purpose` claim stops a leaked verification link from doubling as an access token, and vice versa. The same token type is used for admin invitations.

Passwords are hashed with bcrypt, truncated to bcrypt's 72-byte input limit first so very long passwords do not crash registration. Logins for unknown emails still run a bcrypt comparison against a dummy hash so response time does not reveal whether an address is registered.

Outside `ENVIRONMENT=development`, `Settings` refuses to start while `AUTH_SECRET_KEY` is one of the shipped placeholder values, and it logs a warning when the key is shorter than 32 characters.

### Account lifecycle

1. **Register** — `POST /users/register` creates the row with `email_status = pending` and `admin_approval = approved`, then emails a verification link to `{FRONTEND_URL}/verify-email?token=...`. Self-registration is auto-approved because a fresh install has no admin to approve anyone; the `admin_approval` column and `POST /admin/users/approve` remain for manual moderation (for example after setting a row back to `pending`).
2. **Verify** — `POST /users/verify-email` sets `email_status = verified`.
3. **Login** — `POST /auth/login` checks the password, then requires `email_status = verified` and `admin_approval = approved` (403 otherwise) before minting the access token.
4. **Invite** (admin) — `POST /admin/users/invite {email, role}` creates a pre-approved account with a random password and emails `{FRONTEND_URL}/accept-invite?token=...`. `POST /users/accept-invite {token, password}` sets the password and marks the address verified, since only the mailbox owner holds the token.

### Authorization

- `get_current_user_id` is the dependency for every user-facing protected route.
- `require_admin` reads the caller's `role` from the database on every call rather than trusting the JWT claim, so demotions take effect immediately rather than at token expiry.
- Ownership checks live in the services and endpoints: `GET /images/generation/{id}/status` answers 404 for another user's generation, training jobs are fetched, listed and cancelled only for the user who started them, and LoRA models are readable by every user (with `is_owner` reported per viewer) while `LoraService.update_model`/`delete_model` refuse non-owners.
- Row Level Security is enabled on every table with no `anon`/`authenticated` policies; the backend connects with the service-role key, which bypasses RLS, so all authorization is enforced here. See [database/database.md](database/database.md).

### Development bypass

`DEV_AUTH_BYPASS_ENABLED=true` makes `get_current_user_id` treat requests *without* an `Authorization` header as the fixed dev user `155f77ff-b1f2-40d4-9b7d-d37884f04b8d` (the account created by `seed.sql` and `bootstrap_service`). It defaults to `False`, is independent of `ENVIRONMENT`, is not set in any shipped configuration, and must never be enabled on a reachable deployment. Requests that do send a token are still validated normally.

### Email delivery

`app/services/email_service.py::get_email_service` selects a backend from settings:

| Backend | Selected when | Notes |
| --- | --- | --- |
| `SmtpEmailService` | `SMTP_EMAIL` and `SMTP_PASSWORD` are set | Implicit-TLS SMTP to `SMTP_HOST:SMTP_PORT` (default `smtp.gmail.com:465`, e.g. a Gmail app password); `PROJECT_NAME` is the From display name. |
| `ResendEmailService` | `RESEND_API_KEY` is set (and SMTP is not) | `POST https://api.resend.com/emails` from `EMAIL_FROM`, which must be a verified sender. |
| `ConsoleEmailService` | neither | Logs instead of sending. In development the full link is logged at INFO; elsewhere the token is redacted and a WARNING says no backend is configured. |

Transport failures are logged but never fail the request: the account already exists at that point, so a 500 would leave the user unable to retry.

## Image pipeline

Every image, whether uploaded (`POST /uploads`), generated (`POST /images/generate`) or added as training data, gets an `images` row that starts in `pending_clip`. `app/services/clip_service.py` embeds it with CLIP ViT-B/32, compares the embedding with the committed `whale_species_centroid.pt` (a mean embedding of reference humpback photographs; see `scripts/create_whale_centroid.py`) and sets `clip_passed` or `clip_failed`. A first rating moves a passed image to `in_rating`; `approved` and `rejected` are terminal moderation states. The CLIP model (about 600 MB) is downloaded from the HuggingFace Hub into `~/.cache/huggingface` on first use and loaded once per process; startup reconciliation re-scores only unscored `pending_clip` rows younger than seven days.

Generation goes through `app/services/image_generation_provider.py`, chosen by `MODEL_PROVIDER` (`replicate` by default, `huggingface` optional). Flux LoRAs run through `FLUX_DEV_LORA_MODEL` with the adapter passed as `hf_lora`; SDXL LoRAs run through `SDXL_DEV_LORA_MODEL`, the project's own Cog deployment in `replicate_model/`, which loads the adapter by HuggingFace repo id at inference time. Provider failures surface as `ModelInferenceError`; there is no silent fallback to a base model.

## Startup sequence

`main.py`'s lifespan runs, in order:

1. `bootstrap_local_stack()` (development only, localhost database only): ensures the `Images` and `training-files` storage buckets and the dev user exist.
2. In development: SQLAlchemy `create_all` as a safety net for `auth_users` on databases that predate its migration, then `seed_admin_user()` when both `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD` are set.
3. `reconcile_pending_jobs()` and `reconcile_pending_clip_images()` are spawned as background tasks so a slow Replicate call or model load never delays the first request.

Details of what each step creates are in [database/seeding.md](database/seeding.md).
