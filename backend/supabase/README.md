# Database schema and seed data

This directory is the Supabase CLI project for the backend (`config.toml`).
It is the **single source of truth for the database schema**.

| Path | Role |
| --- | --- |
| `migrations/*.sql` | Schema. Applied in filename order by `supabase start` (first run) and `supabase db reset`. Every table the app touches, including the custom `public.auth_users` account table, is created here. |
| `seed.sql` | Local development data: six whale species, the prompt tags and a dev account (`dev@ecoloop.local` / `local-dev-only-changeme`). Applied automatically after the migrations on `supabase db reset` (see `[db.seed]` in `config.toml`). **Never apply it to a hosted project.** |
| `config.toml` | Local stack ports and options (API 54321, Postgres 54322, Studio 54323). |

There is no other seeding path: the app does not read JSON seed files, and
there is no Alembic setup. In development the API additionally runs
SQLAlchemy `create_all` at startup as a safety net for `auth_users` on
databases that predate `20260312_create_auth_users.sql`; it never alters
existing tables.

## Typical commands (from `backend/`)

```bash
supabase start        # start the local stack and apply migrations + seed
supabase status       # re-print the URL and keys for backend/.env
supabase db reset     # drop and rebuild the local database from scratch
```

## Adding a migration

Create `migrations/YYYYMMDD_short_description.sql` with a header comment
explaining *why* the change exists, make it idempotent where practical
(`IF NOT EXISTS`, `DROP ... IF EXISTS`, `to_regclass()` guards), and run
`supabase db reset` to confirm the whole chain still applies cleanly. If the
change touches `auth_users`, update `app/db/models.py` to match.

## Row Level Security

`20260919_enable_rls_all_tables.sql` enables RLS on every public table and
creates no `anon`/`authenticated` policies. The backend connects with the
service-role key (which bypasses RLS) and enforces authorization itself, so
the anon key exposed to browsers cannot read or write tables directly.
