# Database Initialization and Seeding

A working EcoLoop database is produced by several mechanisms with different triggers. This page lists all of them, the order to run them on a fresh clone, and what changes for a hosted project. Schema details are in [database.md](database.md).

## Mechanisms

| Mechanism | When it runs | What it creates | Needed for |
| --- | --- | --- | --- |
| **SQL migrations** — `backend/supabase/migrations/*.sql` | `supabase start` (first run of the local stack), `supabase db reset`, or `supabase db push` against a hosted project | Every table, enum, index, trigger and RLS setting, including `auth_users` (`20260312`), `contact_messages` (`20260601`) and RLS on all tables (`20260919`). | Every environment. |
| **Dev seed** — `backend/supabase/seed.sql` | Automatically after the migrations on `supabase db reset` (`[db.seed]` in `config.toml`) | Six `whale_species` rows, the dev account `dev@ecoloop.local` / `local-dev-only-changeme` (`auth_users` plus its `users` profile row), and the unused `tags` rows. | Local development only. Never apply it to a hosted project: it creates a verified, approved login with a public password. |
| **SQLAlchemy safety net** — `Base.metadata.create_all` in `app/main.py` lifespan | API startup when `ENVIRONMENT=development` | `auth_users` if it does not exist yet (databases that predate its migration). Never alters an existing table. | Nothing on a database built from the migrations; harmless otherwise. |
| **Admin seed** — `app/db/seed.py::seed_admin_user` | API startup when `ENVIRONMENT=development` and both `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD` are set | One `auth_users` row with `role = admin`, verified and approved. Skipped when the email already exists. | Getting a first admin account without touching the database by hand. |
| **Local bootstrap** — `app/services/bootstrap_service.py::bootstrap_local_stack` | API startup when `ENVIRONMENT=development`; the database part only when the `DATABASE_URL` host is `localhost` or `127.0.0.1` | The `Images` and `training-files` storage buckets, and the dev user (same id, email and password hash as `seed.sql`) in `auth_users` with its `users` profile row. Inserts use `ON CONFLICT`, so an existing dev user is never overwritten. | Local stacks where `seed.sql` was not applied. It logs a warning and skips if `auth_users` is missing. |
| **Lazy bucket creation** — `SupabaseStorageService` | First upload or training-ZIP write in any environment | The `Images` or `training-files` bucket if absent (created public). | Hosted projects, where the bootstrap does not run. |

The dev user id `155f77ff-b1f2-40d4-9b7d-d37884f04b8d` is shared by `seed.sql`, `bootstrap_service.py`, `DEFAULT_USER_ID` in `app/api/dependencies.py` (the identity used by the `DEV_AUTH_BYPASS_ENABLED` convenience) and `frontend/e2e/helpers.ts`. Change all four together or not at all.

## Recommended order on a fresh clone

Run from `backend/`:

1. `cp .env.example .env` and fill in the values.
2. `supabase start` — starts the local stack and applies the migrations and `seed.sql` on the first run. Copy the printed API URL, anon key, service-role key and DB URL into `.env`.
3. `supabase db reset` — only needed when the stack already existed, when migrations changed, or to return to a clean seeded state. It drops the local database and replays migrations plus `seed.sql`.
4. `python scripts/preflight_check.py` — confirms `.env`, the Supabase API, the `Images` bucket and that `whale_species` has rows.
5. Start the API (`python -m uvicorn app.main:app --reload --port 8000`). Startup runs the bootstrap (buckets, dev user), the `create_all` safety net and, if configured, the admin seed.

After this you can log in as `dev@ecoloop.local` / `local-dev-only-changeme`, or register a new account (the verification link is printed in the API log when no email backend is configured).

## Hosted projects

- Apply the migrations with `supabase db push` (after `supabase link --project-ref <ref>`) or by running the files in order through the SQL editor. **Do not run `seed.sql`.**
- Set `ENVIRONMENT=production`; the bootstrap, `create_all` and admin seed then never run.
- To create the first admin, either run the API once with `ENVIRONMENT=development`, `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD` set against the hosted `DATABASE_URL` (the bootstrap's dev-user insert skips because the host is not localhost; it will still create the two storage buckets if they are missing), then unset them; or insert the row yourself with a bcrypt hash produced by `app.core.security.hash_password`. Later admins can be invited with `POST /api/v1/admin/users/invite`.
- Insert your own `whale_species` rows; the frontend's selectable species (`frontend/src/data/species.tsx`) must match the `common_name` values exactly. The six rows in `seed.sql` are a reasonable starting set and contain no credentials, so copying just that `INSERT` is safe.
- Create the `Images` (public) and `training-files` buckets in the Supabase dashboard, or let the backend create them on first use.

See [Deployment.md](../../app_maintenance/Deployment.md) for the rest of the hosted setup.

## Regenerating the CLIP centroid

`backend/whale_species_centroid.pt` is not database data, but it is the other piece of reference data the app cannot run without. It is a 1x512 tensor: the mean of the L2-normalised CLIP ViT-B/32 (`openai/clip-vit-base-patch32`) image embeddings of a private set of drone/aerial humpback whale photographs. `ClipService` compares every image with it and marks images below the threshold `clip_failed`.

To rebuild it for a different species or imagery:

```bash
cd backend
python scripts/create_whale_centroid.py /path/to/reference/images            # overwrites whale_species_centroid.pt
python scripts/create_whale_centroid.py /path/to/images --output /tmp/c.pt   # write elsewhere
python scripts/check_whale_centroid.py                                       # print shape and statistics
```

Only `.jpg`, `.jpeg` and `.png` files are used; `--device` forces `cpu`, `mps` or `cuda`. The CLIP model (about 600 MB) is downloaded on first run.
