# Security Policy

EcoLoop is a small research project maintained by one person, but security reports are taken seriously and handled promptly.

## Reporting a Vulnerability

**Please do not open a public GitHub issue for security problems.**

Use GitHub's private vulnerability reporting: open the repository's **Security** tab and choose **Report a vulnerability** (<https://github.com/AryamanDalal/EcoLoopAI_Project/security/advisories/new>). That creates a private advisory that only the maintainer can see. If private reporting is unavailable to you, email the maintainer address shown on the GitHub profile of the repository owner instead. Include:

- what the issue is and where it lives (backend, frontend, `replicate_model/`, or a dependency),
- steps to reproduce or a proof of concept,
- what impact you think it has.

You should get an acknowledgement within a week. Fixes for confirmed issues are released on `main`, and you will be credited in the changelog unless you prefer otherwise.

## Scope

In scope: anything in this repository, including the FastAPI backend, the Next.js frontend, the Cog/Replicate model packaging, the database migrations, and the CI configuration.

Out of scope: third-party services the app talks to (Supabase, Replicate, HuggingFace, Resend). Report those to the vendor.

## How authorization works

The FastAPI backend is the only intended database client. It connects with the Supabase service-role key and a direct Postgres URL, both of which bypass Row Level Security, and enforces every ownership and role check itself (`app/api/dependencies.py`, the service layer). RLS is enabled on every public table with no `anon`/`authenticated` policies (`backend/supabase/migrations/20260919_enable_rls_all_tables.sql`), so the anon key that ships to browsers cannot read or write tables directly. The frontend never talks to Supabase; it only calls the backend with a bearer JWT stored in `localStorage`.

## Security-Relevant Configuration

A few settings matter more than the rest when you deploy your own instance. They are documented in `backend/.env.example`; the short version:

| Setting | Why it matters |
| --- | --- |
| `AUTH_SECRET_KEY` | Signs every JWT. `Settings` refuses to start when `ENVIRONMENT` is anything other than `development` and the value is still one of the shipped placeholders (`change-me-in-env`, `generate-a-random-secret-key`), and logs a warning when it is shorter than 32 characters. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Rotating it logs every user out. |
| `SUPABASE_SERVICE_ROLE_KEY` | Bypasses Row Level Security. Backend only; never ship it to a browser. |
| `DATABASE_URL` / `DATABASE_POOL_URL` | Contain the Postgres password. |
| `ENVIRONMENT` / `ALLOWED_ORIGINS` | Anything other than `development` switches CORS from permissive (`allow_origin_regex=".*"`) to the explicit `ALLOWED_ORIGINS` list, redacts tokens from the console email fallback, refuses placeholder `AUTH_SECRET_KEY` values (above) and requires `REPLICATE_WEBHOOK_SECRET` (below). |
| `REPLICATE_WEBHOOK_SECRET` | Required outside development. `POST /api/v1/webhooks/replicate/training` verifies the Replicate signature and timestamp and returns 401 when the secret is unset, unless `ENVIRONMENT=development`, where unsigned payloads are accepted for local testing with a logged warning. Change it in both the Replicate dashboard and `.env`. |
| `DEV_AUTH_BYPASS_ENABLED` | Local-development convenience that treats unauthenticated requests as the seeded dev user. Defaults to off, is off in `.env.test`, and must stay off anywhere reachable from the internet. |
| `INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD` | Seed an admin login at startup in development. Both must be set for anything to happen; there are no defaults. Remove them after the first start. |
| `MAX_UPLOAD_BYTES` | Upload size cap (default 10 MiB); the backend reads at most this many bytes plus one before returning 413. |
| `SMTP_PASSWORD` / `RESEND_API_KEY` / `HF_TOKEN` / `REPLICATE_API_TOKEN` | Send mail or spend money as your account. |

Other guards that are on by default: `POST /api/v1/clip/evaluate` requires a bearer token and only downloads images whose host matches `SUPABASE_URL`; uploads are rejected with 415 for non-image content types; the Next.js server sends `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` and a restrictive `Permissions-Policy` on every response; `torch.load` runs with `weights_only=True`.

## Files that are committed on purpose

The root `.gitignore` ignores every `.env*` file and then re-allows exactly two kinds of file: `*.env.example` (the templates `backend/.env.example` and `frontend/.env.example`) and `backend/.env.test`. `.env.test` is loaded only when `TESTING=true` and contains placeholder values (`test-anon-key`, `test-service-role-key`, a test-only `AUTH_SECRET_KEY`, the local Supabase URLs); nothing in it grants access to any real service. `backend/supabase/seed.sql` contains the local-development account `dev@ecoloop.local` with a documented password; it is for local `supabase db reset` only and must never be applied to a hosted project.

Real secrets belong in a local `.env` file or your host's secret store. The repository was scanned for credentials before publication.
