# Configuration Reference

Every setting the application reads, in one place. The backend loads its values with pydantic-settings from the environment and `backend/.env` (`backend/.env.test` when `TESTING=true`); the frontend reads a handful of `NEXT_PUBLIC_*` variables at build time. Templates with comments live in `backend/.env.example` and `frontend/.env.example`; deployment-specific combinations are in [Deployment.md](Deployment.md).

"Secret" marks values that must never be committed or shipped to a browser. "Fork" marks identifiers that point at the original author's accounts or deployments and must be replaced when you run your own copy.

## Backend

Field names in `backend/app/core/settings.py` map to environment variables case-insensitively (`supabase_url` reads `SUPABASE_URL`). Unknown variables are ignored.

### Supabase and database

| Variable | Required | Default | Secret | Purpose |
| --- | --- | --- | --- | --- |
| `SUPABASE_URL` | Yes | — | No | Supabase API URL (`http://127.0.0.1:54321` locally, `https://<ref>.supabase.co` hosted). Also the only host `POST /clip/evaluate` will fetch images from. |
| `SUPABASE_ANON_KEY` | Yes | — | No | Required by settings validation but not used by the backend, which only uses the service-role key. RLS with no anon policies makes it harmless. |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | — | **Yes** | Key for the PostgREST client and Storage. Bypasses RLS; full database access. |
| `DATABASE_URL` | Yes | — | **Yes** | Direct Postgres URL, used by SQLAlchemy for `auth_users`. Contains the database password. |
| `DATABASE_POOL_URL` | No | unset | **Yes** | Supabase session-pooler URL, used only when the `DATABASE_URL` host fails DNS resolution at startup. |

### Application

| Variable | Required | Default | Secret | Purpose |
| --- | --- | --- | --- | --- |
| `PROJECT_NAME` | No | `ecoLoop` | No | Display name: API title (`<name> API`), email subjects and From display name. |
| `DEBUG` | No | `False` | No | Debug-level logging and SQLAlchemy echo. |
| `ENVIRONMENT` | No | `development` | No | `development` enables permissive CORS, the local bootstrap, the `auth_users` `create_all` safety net, the admin seed, full verification links in the console email backend, and unsigned Replicate webhooks. Use `production` when deployed. Does not control the auth bypass. |
| `ALLOWED_ORIGINS` | Outside development | `http://localhost:3000` | No | Comma-separated CORS allow-list, used only when `ENVIRONMENT` is not `development`. Set to the frontend origin(s). |
| `API_V1_PREFIX` | No | `/api/v1` | No | Declared but unused; `app/main.py` mounts the router at the literal `/api/v1`. |
| `MAX_UPLOAD_BYTES` | No | `10485760` (10 MiB) | No | Maximum size of one uploaded image; larger files get 413. |
| `TESTING` | No | unset | No | Not a settings field: when `true`, settings are read from `.env.test` instead of `.env`. Set by `run_tests.sh`, CI and `tests/conftest.py`. |

### Authentication

| Variable | Required | Default | Secret | Purpose |
| --- | --- | --- | --- | --- |
| `AUTH_SECRET_KEY` | Outside development | `change-me-in-env` | **Yes** | Signs and verifies every JWT. The default is accepted only in development; outside development the app refuses to start while the value is a shipped placeholder; shorter than 32 characters logs a warning. Rotating it signs every user out. Generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. |
| `AUTH_ALGORITHM` | No | `HS256` | No | JWT signing algorithm. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `1440` | No | Access-token lifetime (one day). |
| `EMAIL_VERIFICATION_EXPIRE_HOURS` | No | `48` | No | Lifetime of verification and invitation links. |
| `DEV_AUTH_BYPASS_ENABLED` | No | `False` | No | When `true`, requests without an `Authorization` header are treated as the fixed dev user. Local convenience only; never enable on a reachable deployment. |
| `INITIAL_ADMIN_EMAIL` | No | unset | No | With `INITIAL_ADMIN_PASSWORD`, seeds one admin account at development startup. Both must be set; there is no default. |
| `INITIAL_ADMIN_PASSWORD` | No | unset | **Yes** | Password for the seeded admin. Unset it once the account exists. |

### Replicate and models

| Variable | Required | Default | Secret | Purpose |
| --- | --- | --- | --- | --- |
| `REPLICATE_API_TOKEN` | For generation and training | unset | **Yes** | Replicate API token. `REPLICATE_TOKEN` is accepted as an alias. Generates billing charges. |
| `REPLICATE_USERNAME` | For training | `aryamandalal` | No (**Fork**) | Account that owns training destinations (`<username>/<model>`). Must own `REPLICATE_API_TOKEN`; otherwise every training job fails with a permissions error. |
| `REPLICATE_MODEL_VISIBILITY` | No | `private` | No | Visibility (`private` or `public`) of destination models created for training jobs. |
| `MODEL_PROVIDER` | No | `replicate` | No | Generation provider: `replicate` or `huggingface` (the latter needs `HF_TOKEN`). |
| `REPLICATE_MODEL` | No | `aryamandalal/sdxl_base_for_adapters:<version>` | No (**Fork**) | Model used for plain (no-LoRA) generation on the Replicate provider. |
| `SDXL_DEV_LORA_MODEL` | No | same as `REPLICATE_MODEL` | No (**Fork**) | SDXL-with-LoRA generation; the project's own Cog deployment (`replicate_model/`). Point it at your own push after deploying. |
| `FLUX_DEV_LORA_MODEL` | No | `black-forest-labs/flux-dev-lora` | No | Flux-with-LoRA generation (public Replicate model; FLUX.1 [dev] is non-commercial). |
| `FLUX_TRAINER_MODEL` | No | `replicate/fast-flux-trainer:<version>` | No | Replicate trainer used for Flux training jobs. |
| `SDXL_TRAINER_MODEL` | No | `stability-ai/sdxl:<version>` | No | Replicate trainer used for SDXL training jobs. |
| `FLUX_TRAINING_COST_ESTIMATE` | No | `1.50` | No | Display-only cost estimate (USD) for a Flux training run. |
| `SDXL_TRAINING_COST_ESTIMATE` | No | `0.70` | No | Display-only cost estimate (USD) for an SDXL training run. |
| `REPLICATE_WEBHOOK_BASE_URL` | Deployed only | unset | No | Public base URL of this backend; when set, `<base>/api/v1/webhooks/replicate/training` is registered as the training webhook. Leave unset locally (the poller covers it). |
| `REPLICATE_WEBHOOK_SECRET` | Outside development | unset | **Yes** | Signing secret from the Replicate dashboard. Outside development every webhook is rejected with 401 while this is unset. |
| `HF_TOKEN` | No | unset | **Yes** | HuggingFace token. Only needed for `MODEL_PROVIDER=huggingface` or private LoRA repositories; the CLIP model is public. |

### Email

| Variable | Required | Default | Secret | Purpose |
| --- | --- | --- | --- | --- |
| `SMTP_EMAIL` | For SMTP | unset | No | Sender address; with `SMTP_PASSWORD` selects the SMTP backend (takes precedence over Resend). |
| `SMTP_PASSWORD` | For SMTP | unset | **Yes** | SMTP password or app password. |
| `SMTP_HOST` | No | `smtp.gmail.com` | No | SMTP server (implicit TLS). |
| `SMTP_PORT` | No | `465` | No | SMTP port. |
| `RESEND_API_KEY` | For Resend | unset | **Yes** | Selects the Resend backend when SMTP is not configured. |
| `EMAIL_FROM` | For Resend | `EcoLoop <onboarding@resend.dev>` | No | Resend sender; must be a verified sender for delivery to arbitrary recipients. |
| `FRONTEND_URL` | Yes when emailing | `http://localhost:3000` | No | Base URL used in verification (`/verify-email?token=`), invitation (`/accept-invite?token=`) and login links. |

With neither SMTP nor Resend configured, emails are logged: full links at INFO in development, token-redacted warnings elsewhere.

## Frontend

All `NEXT_PUBLIC_*` values are inlined into the browser bundle by `next build`; `API_PROXY_TARGET` is read by `next build` and `next dev`. Changing any of them requires a rebuild. Locally they live in `frontend/.env.local`; in Docker they are build args; on Vercel they are project environment variables.

| Variable | Required | Default | Secret | Purpose |
| --- | --- | --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | No | unset (same-origin `/api/v1`) | No | Absolute API base URL including `/api/v1`. When set it is used verbatim and no probing happens. Set it whenever the backend is on another origin than the frontend (for example Vercel + Railway). |
| `NEXT_PUBLIC_FALLBACK_API_URL` | No | unset | No | Optional second origin probed only when the page is not on localhost and same-origin `/api/v1` does not answer. There is no baked-in default. |
| `NEXT_PUBLIC_VIDEO_CDN_BASE_URL` | For `/background-player` | unset (the page falls back to the original project's public R2 bucket) | No | Base URL of the bucket holding the fragmented-MP4 manifest and segments for the background video player. Host your own for a production fork. |
| `API_PROXY_TARGET` | No | `http://127.0.0.1:8000` in `next dev`, none in production builds | No | Backend origin that `next.config.ts` rewrites `/api/v1/*` to. Must be set at build time (Docker build arg) for the same-origin proxy to exist in a production build. |

`NODE_ENV` is managed by Next.js itself and only affects the development-only error details in `ErrorBoundary` and the default proxy target above.
