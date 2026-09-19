# System Architecture

## High-Level Overview

The system follows a classic 3-tier architecture:

1. **Presentation tier** (frontend): Next.js application.
2. **Application tier** (backend): FastAPI service.
3. **Data tier**: PostgreSQL and object storage, both provided by Supabase.

GPU work (image generation, LoRA training) is delegated to Replicate; the CLIP screening model runs on CPU inside the backend process.

## Data Flow Diagram (Conceptual)

```mermaid
graph TD
    User[End User] -->|HTTP / browser| Frontend[Next.js Frontend]

    Frontend -->|REST + Server-Sent Events, bearer JWT| Backend[FastAPI Backend]

    subgraph "External Services"
        Backend -->|generate / train| Replicate[Replicate]
        Replicate -->|image URL, training webhook| Backend
        Backend -->|LoRA metadata, CLIP model download| HF[HuggingFace Hub]
    end

    subgraph "Persistence (Supabase)"
        Backend -->|SQLAlchemy: auth_users| DB[(PostgreSQL)]
        Backend -->|PostgREST client, service role: all other tables| DB
        Backend -->|upload / public URL| Storage[Supabase Storage]
    end
```

## System Components

### 1. The client (Next.js)

- **Role**: renders the UI, handles user interaction, stores the session JWT and attaches it to every request.
- **Connectivity**: talks only to the backend. It never queries Postgres or Supabase Storage directly; image URLs it renders are public Storage URLs handed to it by the API. The Supabase anon key is not shipped to, or used by, the browser.
- **Real-time updates**: one authenticated Server-Sent Events stream (`GET /api/v1/sse/events`) carries image-generation progress and training-job updates; polling endpoints exist as a fallback when the stream drops.

### 2. The API layer (FastAPI)

- **Role**: validates all incoming data with Pydantic and enforces the business rules (ownership checks, admin-only endpoints, image status transitions, upload size and type limits). It does not trust the client. Request rate limiting is not implemented; it is tracked in [BACKLOG.md](../../BACKLOG.md).
- **Auth**: a self-built JWT system (bcrypt passwords, HS256 tokens) rather than Supabase Auth; see the Authentication section of [backend.md](backend.md).
- **Orchestration**: owns the integration with Replicate and HuggingFace, including credentials, webhook verification and the background tasks that poll and reconcile long-running jobs. The frontend only asks to "generate an image" or "train a model".
- **Screening**: every image is scored by a CLIP model against a reference whale embedding before it can be rated.

### 3. The database (PostgreSQL)

- **Core tables**: `whale_species`, `images` with `uploaded_images` / `generated_images` / `training_images`, `prompts`, `ratings`, `lora_models`, `training_jobs`, `auth_users` (accounts), `users` (legacy profile rows kept for foreign keys) and `contact_messages`. See [database/database.md](database/database.md).
- **Two access paths**: `auth_users` is read through SQLAlchemy over a direct Postgres connection; every other table goes through Supabase's PostgREST client. Both use privileged credentials.
- **Security**: Row Level Security is enabled on every public table by migration `20260919_enable_rls_all_tables.sql`, and no policies are defined for the `anon` or `authenticated` roles. The backend connects with the service-role key, which bypasses RLS, so RLS is not an authorization mechanism for API traffic; its purpose is to make the tables unreachable through Supabase's public REST endpoint with the anon key. All authorization lives in the API layer.

### 4. Object storage (Supabase Storage)

Two buckets: `Images` (uploads, generated images, cached LoRA weights, training images; served by public URL) and `training-files` (per-job ZIP archives handed to Replicate through signed URLs). The backend creates both on first use.

See [backend.md](backend.md), [frontend.md](frontend.md), and [database/database.md](database/database.md) for detail on each tier, [../app_maintenance/Deployment.md](../app_maintenance/Deployment.md) for how the tiers are hosted, and [../../ROADMAP.md](../../ROADMAP.md) for where the architecture is headed next.
