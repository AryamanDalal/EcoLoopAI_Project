# Database Schema

The database supports user accounts, a clear distinction between uploaded, generated and training images, community ratings, and the LoRA models and training jobs that produce new generators. It runs on PostgreSQL provided by Supabase (the CLI's local stack in development, a hosted project in production).

Images and other binary assets are stored in Supabase Storage; see [ROADMAP.md](../../../ROADMAP.md) for the planned move to Cloudflare R2.

## Where the schema lives

`backend/supabase/migrations/*.sql` is the single source of truth. The Supabase CLI applies the files in filename order on `supabase start` (first run) and `supabase db reset`; a hosted project receives them with `supabase db push`. There is no Alembic or other migration tool. `backend/supabase/seed.sql` holds local development data only. The full initialization story, including what the backend creates at startup, is in [seeding.md](seeding.md); adding a migration is described in [`backend/supabase/README.md`](../../../backend/supabase/README.md).

Two migrations deserve a mention because they are easy to miss:

- **`20260312_create_auth_users.sql`** creates `public.auth_users`, the app's own account table. It mirrors the SQLAlchemy model in `backend/app/db/models.py`; the two must be changed together.
- **`20260919_enable_rls_all_tables.sql`** enables Row Level Security on every public table and drops the earlier `auth.uid()`-based policies, which could never match because the app does not issue Supabase Auth tokens. No `anon`/`authenticated` policies are created: the backend uses the service-role key, which bypasses RLS, and enforces authorization itself. The effect is that the anon key cannot read or write any table through Supabase's REST endpoint.

## Schema

![DB Schema (compact)](Schema_Compact.png)

A more detailed version is available at [Schema_Complete.png](Schema_Complete.png). The diagrams predate `auth_users`, `training_images`, `lora_models`, `training_jobs` and `contact_messages`; the migrations are authoritative.

## Core tables (wired into the API today)

| Table | Purpose | Accessed through |
| --- | --- | --- |
| `auth_users` | Accounts: email, bcrypt password hash, `email_status`, `admin_approval`, `role`, profile fields. | SQLAlchemy (`app/db/models.py`, `app/services/user_service.py`) |
| `users` | Legacy profile table kept for foreign-key compatibility. A row is created automatically by the `on_auth_user_created` trigger whenever an `auth_users` row is inserted. | Trigger; `UserService.register()` has a non-fatal fallback insert |
| `whale_species` | Species reference data (scientific and common name, family, genus, description, characteristics JSON). | `sb_whale_species_repo.py` |
| `images` | Base row for every image with its storage URL (`file_path`), `status` (`pending_clip`, `clip_passed`, `clip_failed`, `in_rating`, `approved`, `rejected`), CLIP score and rating aggregates. | `sb_images_repo.py` |
| `uploaded_images` | Metadata specific to community uploads (original filename, optional capture details, `extra_metadata` JSON). | `sb_uploaded_images_repo.py` |
| `generated_images` | Provider parameters of AI-generated images (model, seed, LoRA model id when one was applied). | `sb_generated_images_repo.py` |
| `training_images` | Image/caption pairs uploaded for LoRA training. | `sb_training_images_repo.py` |
| `prompts` | Prompt text and parameters linked to generated images. | `sb_prompts_repo.py` |
| `ratings` | One 1 to 5 star rating per (user, image); a trigger recomputes the image's average. | `sb_ratings_repo.py` |
| `lora_models` | Imported and trained LoRA adapters: `source_type` (`replicate_trained`, `huggingface`, `system_default`), `model_type` (`flux`/`sdxl`), trigger word, `external_url` (HuggingFace repo id) or `replicate_model_version`. | `sb_lora_models_repo.py` |
| `training_jobs` | Lifecycle of Replicate training runs (status, error, cost, output model). | `sb_training_jobs_repo.py` |
| `contact_messages` | Contact-form submissions; contains personal data (name, email). Created by `20260601_create_contact_messages.sql`. | `sb_contact_messages_repo.py` |

The `image_status` Postgres enum is mirrored by `app/models/enum_types.py::PublicImageStatusEnum`; it is the only database enum the code uses.

## Tables defined but not yet wired into the API

A few tables from the original schema design (`20251020_db_schema.sql`) exist in the migrations but have no service or endpoint code. They represent designed-but-not-built features rather than active functionality, and RLS is enabled on them like everything else:

- **`model_checkpoints`** — fine-tuned model versions/checkpoints, for comparing performance across training runs.
- **`training_datasets`** / **`training_dataset_images`** — batching images by quality criteria for fine-tuning.
- **`tags`** — structured labels (behavior, environment, quality) for filtering and search. `seed.sql` populates it for local development, but nothing reads it; the generation tool's preset tags are a frontend constant.
- **`activity_log`** — a log of significant platform events.

See [ROADMAP.md](../../../ROADMAP.md) for the social-features and dataset-builder plans these would support.

## Seed data

Local development data (six whale species, the dev account `dev@ecoloop.local`, and the unused `tags` rows) lives in `backend/supabase/seed.sql` and is applied by `supabase db reset`. It must never be applied to a hosted project. Everything else that populates a database, and the recommended order for a fresh clone, is in [seeding.md](seeding.md).
