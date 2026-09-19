# Data & Configuration Management

## Database

All persistent data lives in PostgreSQL provided by **Supabase**: the CLI's local stack in development, a hosted project in production. The backend connects in two ways, both privileged:

- a direct Postgres connection (`DATABASE_URL`, optionally `DATABASE_POOL_URL`) used by SQLAlchemy for the `auth_users` table, and
- the Supabase REST (PostgREST) and Storage APIs, authenticated with `SUPABASE_SERVICE_ROLE_KEY`, for every other table and for files.

The schema is managed by `backend/supabase/migrations/` (see [database/database.md](../technical_docs/database/database.md) and [database/seeding.md](../technical_docs/database/seeding.md)).

### Row Level Security

Migration `20260919_enable_rls_all_tables.sql` enables RLS on every public table and defines no policies for the `anon` or `authenticated` roles. Consequences:

- The anon key, although required by settings, is not used by this application and can read or write nothing through Supabase's REST endpoint.
- The service-role key bypasses RLS entirely; all authorization is enforced in the FastAPI layer. Treat that key, and the direct database credentials, as full database access.
- Supabase Studio and `psql` connect as `postgres` and are unaffected.

### Backup and recovery

- Hosted projects: backups are provided by the Supabase platform according to the project's plan; check the plan's backup frequency and retention and whether point-in-time recovery is included before relying on them.
- Local or self-managed instances: schedule `pg_dump` against `DATABASE_URL` and restore with `psql`. Storage buckets are not included in a database dump; copy `Images` and `training-files` separately.
- A restore into a fresh project needs the migrations applied first (`supabase db push`), then the data, then the buckets.

### Personal data

`auth_users` (emails, bcrypt password hashes, profile fields) and `contact_messages` (name, email, free text) hold personal data. There is no automated retention or export; deletion requests are handled manually in the database. Request and service logs record user ids rather than emails; the email backends log the recipient address when a message is sent, and the admin seed logs the configured admin email.

## External services

### Replicate

- **Account**: required, with billing enabled. Generation and training are charged per GPU-second.
- **Rotation**: create a new token in the Replicate dashboard, update `REPLICATE_API_TOKEN`, restart the backend, then revoke the old token. `REPLICATE_USERNAME` must remain the owner of the new token.
- **Webhook secret**: `REPLICATE_WEBHOOK_SECRET` must match the signing secret shown in the Replicate dashboard; change both together. Jobs in flight during a rotation are still picked up by the status poller.

### HuggingFace Hub

Only needed (`HF_TOKEN`) for the optional HuggingFace generation provider or private LoRA repositories. The CLIP model is public. Rotate in the HuggingFace settings and update the variable.

### Email (SMTP or Resend)

Rotate the SMTP app password or Resend API key at the provider, update `SMTP_PASSWORD` or `RESEND_API_KEY`, restart. Verification and invitation links already sent remain valid until they expire (48 hours by default); they are signed with `AUTH_SECRET_KEY`, not with the email credentials.

## Configuration secrets

The following environment variables are sensitive. Full descriptions are in [Configuration.md](Configuration.md).

| Variable | Description | Sensitivity |
| --- | --- | --- |
| `AUTH_SECRET_KEY` | Signs and verifies every JWT and email link. Anyone holding it can forge admin sessions. Rotating it logs every user out and invalidates unused verification/invite links. | **CRITICAL** |
| `SUPABASE_SERVICE_ROLE_KEY` | Bypasses RLS; full read/write on every table and bucket. | **CRITICAL** |
| `DATABASE_URL` / `DATABASE_POOL_URL` | Contain the Postgres password; full database access. | **CRITICAL** |
| `INITIAL_ADMIN_PASSWORD` | Seeds an admin login at development startup. Unset it after first use. | **CRITICAL** |
| `REPLICATE_API_TOKEN` | Generates billing charges and can create or delete models under your account. | **HIGH** |
| `HF_TOKEN` | Acts as your HuggingFace account (private repos, uploads). | **HIGH** |
| `SMTP_PASSWORD` / `RESEND_API_KEY` | Send mail as your account or domain. | **HIGH** |
| `REPLICATE_WEBHOOK_SECRET` | Verifies Replicate webhook signatures; a leak lets an attacker forge training-status updates. | **MEDIUM** |
| `SUPABASE_ANON_KEY` | Public by design; required by settings validation but unused by the backend, and RLS denies it everything. | Low (public) |

`DEV_AUTH_BYPASS_ENABLED` is not a secret but is security-relevant: it must stay `False` anywhere reachable from the internet.

### Rotation checklist

1. `AUTH_SECRET_KEY`: generate a new value, deploy, and expect every user to log in again. Do this immediately if the key was ever committed or shared.
2. `SUPABASE_SERVICE_ROLE_KEY`: regenerate in Project Settings > API, update the backend, restart. The anon key is unaffected.
3. Database password: change it in Project Settings > Database, update `DATABASE_URL` (and `DATABASE_POOL_URL`), restart.
4. `REPLICATE_WEBHOOK_SECRET`: update the Replicate dashboard and the backend together.
5. Provider tokens (`REPLICATE_API_TOKEN`, `HF_TOKEN`, email): issue new, deploy, revoke old.

## Handling in source control

`.gitignore` excludes every `.env*` file except the checked-in templates (`backend/.env.example`, `backend/.env.test`, `frontend/.env.example`). `backend/.env.test` deliberately contains only placeholder values. Never commit real values for CRITICAL or HIGH variables; if one is committed, rotate it rather than rewriting history alone, since forks and CI logs may already hold it.
