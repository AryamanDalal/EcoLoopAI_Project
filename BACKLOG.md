# BACKLOG

Near-term work, known issues and open decisions. Longer-term architecture direction lives in [ROADMAP.md](ROADMAP.md). Items are grouped by area; checkboxes mark discrete tasks, plain bullets are ideas.

## Auth

- [x] **Email delivery** — `SmtpEmailService` (SMTP_EMAIL/SMTP_PASSWORD, SMTP_HOST/SMTP_PORT) and `ResendEmailService` (RESEND_API_KEY, EMAIL_FROM) in `app/services/email_service.py` both send real mail; with neither configured, links are logged (full link in development only).
- [ ] **Forgot-password flow** — reset token generation, reset email, `POST /users/reset-password` endpoint, frontend reset form.
- [ ] **Rate limiting / bot protection** — add `slowapi` or similar to the login, register and contact endpoints to prevent brute-force and spam. Nothing rate-limits today.
- [ ] **Refresh tokens** — token rotation so users are not forced to log in again when the 24-hour JWT expires.
- [ ] **Decide on the admin approval gate** — `UserService.register` sets `admin_approval="approved"` because a fresh install has no admin to approve anyone, which makes `POST /admin/users/approve` unreachable for self-registered users. Options: remove the endpoint, make registration pending behind a `REQUIRE_ADMIN_APPROVAL` setting, or keep both paths and document them. Owner decision.

## Backend

- [ ] **Repository get-by-status methods** — `clip_service.reconcile_pending_clip_images` and the reconcile helpers in `training_service.py` query Supabase directly because the repository ABCs in `app/db/repositories/` have no "list by status" methods. Add them and route the reconcilers through the repositories.
- [ ] **Training succeeded but LoRA record missing** — when the `lora_models` insert fails after Replicate reports success, the job is left `SUCCEEDED` with `output_lora_model_id` null and an ERROR log. Decide whether to mark the job `FAILED`, retry the insert, or surface it in the UI.
- [ ] **Replicate training hardware is hardcoded** — destination models are created with `"hardware": "gpu-l40s"` in `TrainingService`; move it to a setting.
- [ ] **CLIP scoring constants** — `CLIP_MODEL_NAME`, `CLIP_THRESHOLD`, `CLIP_CENTROID_PATH`, `CLIP_DEVICE` and `RECONCILE_MAX_AGE` are module constants in `app/services/clip_service.py`, not settings.
- [ ] **Storage bucket names** — `Images` and `training-files` are hardcoded in `SupabaseStorageService`; consider `Settings` fields.
- [ ] **`DEFAULT_USER_ID` is defined in more than one place** — the dev user UUID `155f77ff-b1f2-40d4-9b7d-d37884f04b8d` appears in `app/api/dependencies.py`, `app/services/bootstrap_service.py`, `supabase/seed.sql` and the migrations; centralise it in one constants module.
- [ ] **`database.py` pooler fallback is DNS-only** — `DATABASE_POOL_URL` is used only when the `DATABASE_URL` host fails DNS resolution at import time. Consider preferring the pooler whenever it is set, or making the choice explicit.
- [ ] **Unused / duplicated settings** — `api_v1_prefix` is never read (`app/main.py` hardcodes `/api/v1`), and `replicate_model` and `sdxl_dev_lora_model` carry the same default but are read by different services.
- [ ] **`contact_messages` holds PII** — there is no retention policy or export path outside the Supabase dashboard. Add a retention window or an admin export/delete endpoint.
- [ ] **Training cost estimates** — `flux_training_cost_estimate` / `sdxl_training_cost_estimate` exist in settings but no endpoint returns them, so `frontend/src/app/tool/train/page.tsx` hardcodes matching `TRAINING_COST_LABEL` strings. Add `GET /lora/training/cost-estimates` and drop the frontend constants.
- [ ] **Startup reconciliation blocks the event loop** — the training-job and CLIP reconcilers run as background tasks but still issue synchronous Supabase queries on the loop; move them off with `asyncio.to_thread`.
- [ ] **Replicate destination-model creation treats HTTP 422 as "already exists"** — the REST call in `TrainingService` was kept as-is; confirm against the current Replicate API and consider switching to the SDK.

## Replicate model

- [ ] **Split `lora_url` into granular inputs** — replace the single `lora_url` with `lora_repo_id`, `lora_weight_name` and `lora_subfolder` in `replicate_model/predict.py` so a specific safetensors file can be chosen when a HuggingFace repo contains several adapters. Requires updating the SDXL branch of `ReplicateHostService._run_lora_inference_sync` in `backend/app/services/host_model_service.py` and `LoraGenerationConfig` in `image_generation_provider.py`, then pushing a new model version.
- [ ] **Bake the SDXL weights into the image** — `setup()` downloads `stabilityai/stable-diffusion-xl-base-1.0` on every cold start. A `cog.yaml` build step that pre-populates `model-cache/` would cut cold starts from minutes to seconds.

## Frontend

- [ ] **ESLint versus Prettier** — `eslint.config.mjs` sets `quotes: ["error", "double"]` without `avoidEscape` and an `indent` rule that disagrees with Prettier on nested ternaries, so `npm run format` can produce lint errors. Adopt `eslint-config-prettier` (or add `avoidEscape: true`) and drop the hand-written formatting rules.
- [ ] **Adopt `formatApiError`** — `lib/api.ts` exports `formatApiError` (message plus request ID) but `profile/page.tsx`, `tool/rating/page.tsx` and `components/molecules/UploadForm.tsx` still format errors inline.
- [ ] **Upload size limit in the UI** — the backend rejects uploads above `MAX_UPLOAD_BYTES` (10 MiB) with 413, but `UploadForm` shows no limit; mirror the number in the dropzone copy.
- [ ] **Responsive `/tool/landing`** — the tool cards and title use fixed desktop positions that break on narrow viewports.
- [ ] **Show the community average after rating** — decide whether the rating page reveals the average rating once a user has rated an image.
- [ ] **Offline builds need a self-hosted Caveat** — `next/font/google` fetches Caveat at build time; a build without network access must self-host the font instead.
- [ ] **`/background-player` falls back to the original author's public R2 bucket** — when `NEXT_PUBLIC_VIDEO_CDN_BASE_URL` is unset, the demo streams from the project's own bucket (the fork pays nothing, the author pays egress). Decide whether to keep the working demo or require the variable.
- [ ] **`npm audit --omit=dev`** after the Next 15.5.25 bump reports advisories for `nanoid` and `sharp` (fixable with `npm audit fix`) and one for `postcss` that is only reachable through Next 16 (breaking).
- [ ] **Media weight** — `public/tool-hero/landing.mp4` is 7.5 MB (its WebM sibling is 1.6 MB) and four hero JPGs exceed 600 KB; re-encode. `public/` also mixes camera-style `.JPG`/`.JPEG` extensions with lowercase `.jpg`; renaming needs the 18 exact-case references in `src/` and `e2e/` updated together.
- [ ] **Hero media in git** — `public/` carries about 20 MB of hero videos and photos in the repository itself; consider Git LFS or external hosting so clones stay small.

## Features

- Fine-tune newer open-weight models, and on more whale species (a Flux-base LoRA training recipe would pair with the existing Flux inference path; only SDXL training is documented in `training/`).
- A more gamified rating experience.
- Dataset browsing, selection and export.
- An admin UI for the existing approve/invite endpoints.

## Code cleanup

- Move the remaining `app/db/supabase/*` repositories to SQLAlchemy models and bring Alembic back as the single migration tool when the self-hosted Postgres move in ROADMAP.md happens (Alembic was removed for the public release so the Supabase CLI migrations are the only schema source).
- Deduplicate the "score with CLIP or mark `CLIP_FAILED`" block that `upload_service.py`, `generated_images_service.py` and `training_service.py` each carry, without breaking the per-service injection seams the tests rely on.
- Continue splitting the frontend pages (`tool/train/page.tsx` in particular) into reusable components.

## Resolved

- **CLIP reconciliation flooded the log with 400s on every restart.** The cause was not expired signed URLs: images never stored signed URLs. `reconcile_pending_clip_images` re-fetched every `CLIP_FAILED` image (a final verdict) and the third-party stock photos that the old JSON seed hotlinked. Reconciliation now re-scores only `PENDING_CLIP` rows with no `clip_scored_at` that are younger than 7 days, the hotlinked seed images were removed, and the CLIP model is loaded only when there is something to score.
