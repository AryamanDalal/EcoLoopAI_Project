# EcoLoop backend

FastAPI service for EcoLoop: authentication, image generation and LoRA training through Replicate, CLIP-based image screening, community ratings and uploads, and the Server-Sent Events stream the frontend listens to. Design notes are in [doc/technical_docs/backend.md](../doc/technical_docs/backend.md); every setting is described in [doc/app_maintenance/Configuration.md](../doc/app_maintenance/Configuration.md).

## Directory map

| Path | Contents |
| --- | --- |
| `app/main.py` | FastAPI app, lifespan (bootstrap, dev seeding, background reconciliation), CORS, request-ID middleware, `/health`. |
| `app/api/` | `dependencies.py` (auth, `require_admin`, service factories) and `v1/` with `router.py`, one endpoint module per resource and the Pydantic request/response schemas. |
| `app/core/` | `settings.py`, `security.py` (JWT, bcrypt), `background.py` (`spawn`), `request_context.py`. |
| `app/db/` | SQLAlchemy engine and `AuthUser` model (`auth_users` only), the Supabase client, abstract repositories and their Supabase implementations. |
| `app/models/` | Pydantic row models mirroring the Postgres tables. |
| `app/services/` | Business logic: generation, training, CLIP, uploads, ratings, users, email, SSE broker, bootstrap. |
| `supabase/` | Supabase CLI project: `config.toml`, `migrations/*.sql` (the schema authority), `seed.sql` (local dev data). See its [README](supabase/README.md). |
| `scripts/` | `preflight_check.py`, `create_whale_centroid.py`, `check_whale_centroid.py`. |
| `tests/` | pytest suite (`test_api/`, `test_core/`, `test_services/`, `test_settings.py`); Supabase is mocked, no services needed. |
| `whale_species_centroid.pt` | CLIP reference embedding loaded by `ClipService`; committed on purpose. |
| `Dockerfile`, `.dockerignore` | Container image (`python:3.11-slim`, CPU torch, non-root). |
| `Procfile`, `railway.toml` | Start command for Railway / Heroku-style hosts. |
| `requirements.txt`, `requirements-dev.txt` | Pinned runtime deps; dev adds black, pylint, pytest. |
| `pyproject.toml`, `pytest.ini`, `.python-version` | Formatter/linter settings, pytest settings, Python 3.11 pin. |
| `.env.example`, `.env.test` | Configuration template; placeholder values the tests run with. |

## Run locally

Requires Python 3.11, Docker and the [Supabase CLI](https://supabase.com/docs/guides/cli).

```bash
cp .env.example .env            # then fill in the values
supabase start                  # local Postgres + Storage; applies migrations and seed.sql
supabase status                 # re-print the URL and keys for .env
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # or requirements.txt for runtime only
python scripts/preflight_check.py     # checks .env, Supabase, bucket, migrations
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API is at <http://localhost:8000>, Swagger UI at `/docs`, ReDoc at `/redoc`, liveness at `/health`. `supabase db reset` rebuilds the local database from the migrations and `seed.sql` whenever you need a clean state. The seed creates a dev login, `dev@ecoloop.local` / `local-dev-only-changeme`; see [seeding.md](../doc/technical_docs/database/seeding.md) for everything else that initializes data.

The first upload or generation downloads the CLIP model (`openai/clip-vit-base-patch32`, about 600 MB) into `~/.cache/huggingface`. Generation and training need a `REPLICATE_API_TOKEN`; training additionally needs `REPLICATE_USERNAME` to be the token's owner.

## Tests

```bash
./run_tests.sh                       # creates .venv on first run, sets TESTING=true, runs pytest
TESTING=true python -m pytest tests/ # equivalent, inside an activated environment
```

`TESTING=true` makes settings read `.env.test` instead of `.env`, so the suite never touches real credentials. CI runs the same command plus `black --check .`.

## Formatting and linting

```bash
black .          # format (line length 88, target py311)
black --check .  # what CI enforces
pylint app       # optional; settings in pyproject.toml
```

## Conventions

- Every module starts with a docstring stating its purpose and any non-obvious decision; inline comments explain *why*, not *what*.
- Endpoints validate with Pydantic schemas in `app/api/v1/schemas/`, delegate to a service in `app/services/`, and return fixed client-facing error strings while logging the traceback.
- Services take repositories through optional constructor arguments and default to the Supabase implementations in `app/db/supabase/`; tests inject fakes.
- `auth_users` is the only table accessed through SQLAlchemy; everything else goes through the Supabase client with the service-role key. Authorization is enforced in the API layer, never delegated to RLS.
- Logging uses `%`-style lazy formatting and records user ids rather than emails.
- Background work is started with `app.core.background.spawn`, never a bare `asyncio.create_task`.
- Schema changes are SQL files in `supabase/migrations/`; a change to `auth_users` must also update `app/db/models.py`.

## Utility scripts

| Script | Purpose |
| --- | --- |
| `python scripts/preflight_check.py` | Validates `.env`, Supabase API reachability, the `Images` bucket and that migrations/seed are applied. |
| `python scripts/create_whale_centroid.py <images_dir> [--output PATH] [--device cpu\|mps\|cuda]` | Rebuilds `whale_species_centroid.pt` from a folder of reference photos. |
| `python scripts/check_whale_centroid.py` | Prints the shape and statistics of the committed centroid. |

## Deployment

`railway.toml` and `Procfile` start `uvicorn app.main:app`; the `Dockerfile` builds a standalone image. Required production variables and the hosted-Supabase steps are in [doc/app_maintenance/Deployment.md](../doc/app_maintenance/Deployment.md).
