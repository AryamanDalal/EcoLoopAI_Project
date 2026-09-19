# Roadmap & Architecture Vision

This document captures longer-term architecture thinking for EcoLoop — where the system is headed, and why certain design decisions were made ahead of implementing them. It is **forward-looking**, not a description of what's deployed today. For the current architecture, see [doc/technical_docs/](doc/technical_docs/). For near-term, smaller-scope items, see [BACKLOG.md](BACKLOG.md).

## Current State vs. This Vision

The table below tracks which pieces of this roadmap are actually implemented as of the public release, versus still aspirational.

| Area | Status | Notes |
| --- | --- | --- |
| Core API (FastAPI, REST) | ✅ Implemented | |
| Auth (JWT, email verification, admin approval/invite) | 🟡 Partially implemented | Register/verify/login and admin invite (`/accept-invite`) work end-to-end; SMTP and Resend email delivery work when configured. Self-registration is currently auto-approved, so the approval gate only applies to invited/manual accounts. Forgot-password, rate limiting, and refresh tokens are still open — see BACKLOG.md |
| Replicate/HuggingFace compute provider abstraction | ✅ Implemented | |
| Image generation + LoRA training pipeline | ✅ Implemented | Status tracking currently uses a Replicate webhook plus a background poller and startup reconciliation, rather than a dedicated job queue (see "Job Scheduling" below) |
| CLIP-based image scoring | ✅ Implemented | |
| Background video streaming system (MSE) | ✅ Implemented | |
| Self-hosted Postgres + pgvector (replacing Supabase) | ⬜ Not started | Still on Supabase today |
| Object storage migration to Cloudflare R2 | 🟡 Partial | R2 is used for the background-video asset pipeline; general app storage (images, uploads) is still Supabase Storage |
| Job queue (arq + Redis) | ⬜ Not started | Long-running jobs currently rely on webhooks + polling instead of a formal queue |
| Social features (ratings, comments, labels, search) | 🟡 Partial | Ratings exist; comments, labels, and full-text search are not yet built |
| Dataset builder (search/select/export) | ⬜ Not started | |
| Annotation tool, detection models, admin dashboard | ⬜ Not started | Basic admin user-approval endpoints exist; a full dashboard UI does not |

## Why This Document Exists

EcoLoop is a unified platform concept for media management, ML model hosting/retraining, collaborative dataset creation, and social features (ratings, comments, sharing) around whale imagery, intended to scale to large volumes of image/video data across multiple compute backends without technology migrations. The sections below record the reasoning behind major technology choices so future contributors (including future-me) don't have to re-derive it.

## Technology Direction

| Component | Direction |
| --- | --- |
| Database | Move to self-hosted PostgreSQL + pgvector |
| Storage | Cloudflare R2 (S3-compatible, zero egress) |
| Auth | Self-built in FastAPI (JWT, bcrypt, transactional email) |
| API | FastAPI REST with Server-Sent Events for real-time updates |
| Compute | Replicate now, with a provider abstraction for future backends |
| Job Queue | `arq` + Redis |
| Search | Postgres full-text search + pgvector for future similarity search |

## Component Decisions

### Storage — Cloudflare R2

**Direction:** move all binary assets (images, video, model weights, dataset exports, database backups) to Cloudflare R2.

**Why:** ~$0.015/GB/month with zero egress fees, a built-in CDN via Cloudflare's edge network, and an S3-compatible API that works with existing tooling (including Replicate, which can pull training data directly via URL). One storage backend covers frontend delivery, backend reads/writes, and external service access.

**What would live there:** user-uploaded and generated images/video, trained model weights (LoRA checkpoints, detection/rating models), on-demand dataset export bundles, and daily database backups.

### Database — Self-hosted PostgreSQL + pgvector

**Direction:** move off Supabase to a self-hosted Postgres instance with the `pgvector` extension installed from day one.

**Where things stand:** the schema is owned by the Supabase CLI migrations in `backend/supabase/migrations/`, and the app reaches the database through the Supabase client for every table except `auth_users`, which goes through SQLAlchemy. An Alembic setup existed briefly for that one table and was removed before the public release so there is a single migration tool; Alembic is planned to return as *the* migration tool when the remaining repositories move to SQLAlchemy models as part of this self-hosting move.

**Why:** all of EcoLoop's data is relational (users, images, labels, ratings, comments, datasets, models, jobs), and Postgres handles that natively with strong integrity guarantees. `pgvector` adds a path to future embedding-based features (image similarity, learned ranking) without introducing a second database system. Self-hosting avoids the storage caps of free-tier managed Postgres and builds real infrastructure experience; the migration path if ever needed is a standard `pg_dump`/`pg_restore`, since Postgres has no real lock-in risk.

**Automated backups are treated as a launch requirement, not optional**, for any self-hosted deployment: a daily `pg_dump`, compressed and uploaded to object storage, bounding worst-case data loss to 24 hours.

### Auth — Self-built JWT in FastAPI

**Direction (already substantially implemented):** custom authentication using `bcrypt` for password hashing, `python-jose` for JWT, and a transactional email service (SMTP or Resend, console logging in development) for verification/notifications.

**Why self-built:** full control and no external auth-service dependency, appropriate for a small, controlled user base.

**Schema shape:** users carry `email`, a nullable `password_hash` (to support future OAuth), `auth_provider`, a nullable `provider_id`, `email_status` (unverified/verified), `admin_approval` (pending/approved), and `role` (user/admin). Platform access requires both `email_status = verified` and `admin_approval = approved`, checked on every login. This shape supports adding an OAuth provider later with no migration.

**Two onboarding flows:** user-initiated (register → verify email → await admin approval) and admin-initiated (invite → set password at `/accept-invite` → immediate access, since approval is implicit in being invited). As shipped, self-registration is auto-approved because a fresh install has no admin to approve anyone; whether to reinstate the approval gate (or make it configurable) is an open decision tracked in BACKLOG.md.

**Roles:** `user` (browse, generate, rate, comment, build datasets) and `admin` (all user permissions plus user approval/invites, retraining, moderation, settings). The local dev account in `seed.sql` carries the legacy value `researcher`, which the code treats like `user`.

### API Layer — REST + Server-Sent Events

**Direction:** REST over GraphQL — the data model is relatively flat and doesn't yet need GraphQL's query composition machinery; REST maps directly onto FastAPI's routing with less overhead. FastAPI can run both side by side later if specific views need it.

**Real-time updates via SSE:** many operations are long-running (image generation: seconds; LoRA training: minutes to hours; video detection: hours). Server-Sent Events give one-directional, real-time progress updates to a connected client without the complexity of WebSockets.

**Notifications (two layers):** in-app (a `notifications` table, surfaced via a bell icon) and email (via the transactional email service), both written when a job completes or an account changes status.

### Compute / Inference — Provider Abstraction

**Direction (implemented):** Replicate as the current compute provider, behind a small interface (`submit_job()`, `get_status()`, `get_result()`) so a future backend (e.g., an institutional GPU cluster) can be added by implementing the same interface — no changes to calling code.

**Three workload shapes:** inference (seconds — generation, editing, per-image detection), batch processing (minutes to hours — video detection, bulk generation), and training (minutes to hours — LoRA fine-tuning, detection/rating model retraining). All three can share one job-lifecycle pipeline; only polling frequency and timeout differ.

### Job Scheduling — arq + Redis

**Direction (not yet implemented — current status tracking uses webhooks + polling instead):** `arq`, a lightweight Python job queue backed by Redis, to formalize queuing, retries, and worker management for long-running jobs. Considered and rejected: Celery (too heavy for this scale) and database-only polling (no retry logic, no concurrency control, manual crash recovery). `arq` is the middle ground.

**Planned job lifecycle:** request validated → job record written (`queued`) → task pushed to queue → worker calls the compute provider, updates status (`running`) → progress relayed via SSE → on completion, outputs stored, status updated (`completed`/`failed`), in-app + email notifications sent.

### Frontend — Next.js / React / TypeScript / Tailwind

Stack already in place, architecture unchanged: Next.js as a client for the FastAPI API. Today almost every page is a client component that calls FastAPI from the browser with a JWT from `localStorage` (uploads and SSE connections included); in development and in the Docker Compose stack `next.config.ts` rewrites `/api/v1/*` to the backend so the browser only talks to one origin. Server-side data fetching is a possible later optimization, not something the current pages rely on.

### Search Infrastructure

**Direction:** keep all search in Postgres rather than adding a separate search service at this scale — structured filtering (species, attributes, visibility, rating) via indexed columns, full-text search via `tsvector`/GIN indexes, and similarity search (future) via `pgvector` once an embedding pipeline exists.

## Background Video System

The site's ambient background video player (see `frontend/src/app/background-player/`) is a real, shipped subsystem, split into three independently-replaceable modules:

**1. Video Upload & Preparation** — raw footage is transcoded (optional, lossy quality reduction) and then losslessly remuxed into a fragmented MP4 (`-movflags +frag_keyframe+empty_moov+default_base_moof`), which produces a keyframe index and manifest describing available clips. The ffmpeg remux and upload-to-R2 helper scripts used to prepare the shipped library are not included in this repo. The expected output is a directory of fragmented-MP4 clips plus a JSON manifest consumed by `frontend/src/lib/streaming/`; the `Manifest` and `Video` interfaces in `frontend/src/lib/streaming/types.ts` define the exact shape. Bring your own footage and point `NEXT_PUBLIC_VIDEO_CDN_BASE_URL` at it.

**2. Streaming Algorithm** — a pure function maps a manifest and a timestamp to playback instructions (which clip, which 30-second window), computed independently and identically by every client with no server coordination needed. A dedicated Web Worker (`lib/streaming/timing-worker.ts`) owns the slot clock so it isn't affected by main-thread throttling.

**3. Video Player Component** — uses the Media Source Extensions (MSE) API with progressive fragment-by-fragment loading instead of the native `<video>` element's open-ended range requests, which were found to exhaust browser connections under real usage. The player fetches and appends only the first fragment before starting playback (sub-second start), then streams the rest in the background.

**Known limitation:** MSE isn't available on iOS Safari. `BackgroundVideoPlayer.tsx` detects this (`detectPlaybackStrategy`) and falls back to native `<video>` playback of whole clips, which is implemented; smoothing over the brief black frame on tab-switch recovery is still open.

## Contributing to This Roadmap

If you pick up one of the "not started" items above, please update the status table in this document as part of your PR — keeping this accurate is more valuable than keeping it aspirational.
