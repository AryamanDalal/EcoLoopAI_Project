-- Migration: Enable Row Level Security on every public table
-- Date: 2026-09-19
--
-- WHY
-- Supabase exposes every table in the public schema through PostgREST, and
-- the anon and authenticated roles have full table privileges by default.
-- Anyone holding the (public, shipped-to-the-browser) anon key could
-- therefore read and write tables directly -- including public.auth_users,
-- which stores emails and bcrypt password hashes -- unless RLS is enabled.
-- Until now RLS was only enabled on a handful of tables, and only by
-- seed.sql (which runs solely on a local `supabase db reset`), so a hosted
-- project that had just the migrations applied was wide open.
--
-- HOW AUTHORIZATION ACTUALLY WORKS HERE
-- The FastAPI backend is the only intended client of the database. It
-- connects with the service_role key, which bypasses RLS entirely, and
-- enforces authorization itself (app/api/dependencies.py, the services).
-- Enabling RLS with NO policies for anon/authenticated therefore locks the
-- REST API down to "backend only" without changing what the backend can do.
--
-- The auth.uid()-based policies created in
-- 20251201_add_lora_models_and_training_jobs.sql are dropped below: the app
-- issues its own JWTs from public.auth_users, never Supabase Auth tokens, so
-- auth.uid() is always NULL and those policies could never match. Leaving
-- them in place would only suggest a level of direct-access support that
-- does not exist. The "Service role full access" policies are dropped too;
-- service_role bypasses RLS regardless, so they were no-ops.
--
-- Every statement is guarded with to_regclass() so the migration also runs
-- cleanly against databases where some tables were never created.

DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'auth_users',
        'users',
        'whale_species',
        'images',
        'uploaded_images',
        'generated_images',
        'training_images',
        'prompts',
        'tags',
        'ratings',
        'lora_models',
        'training_jobs',
        'contact_messages',
        'model_checkpoints',
        'training_datasets',
        'training_dataset_images',
        'activity_log'
    ]
    LOOP
        IF to_regclass('public.' || t) IS NOT NULL THEN
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
        END IF;
    END LOOP;
END;
$$;

-- Drop the never-matching auth.uid() policies (and the redundant service_role
-- ones) from 20251201_add_lora_models_and_training_jobs.sql.
DO $$
BEGIN
    IF to_regclass('public.lora_models') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Users can view public active lora models" ON public.lora_models;
        DROP POLICY IF EXISTS "Users can view own lora models" ON public.lora_models;
        DROP POLICY IF EXISTS "Users can insert own lora models" ON public.lora_models;
        DROP POLICY IF EXISTS "Users can update own lora models" ON public.lora_models;
        DROP POLICY IF EXISTS "Service role full access to lora_models" ON public.lora_models;
    END IF;

    IF to_regclass('public.training_jobs') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Users can view own training jobs" ON public.training_jobs;
        DROP POLICY IF EXISTS "Users can insert own training jobs" ON public.training_jobs;
        DROP POLICY IF EXISTS "Users can update own training jobs" ON public.training_jobs;
        DROP POLICY IF EXISTS "Service role full access to training_jobs" ON public.training_jobs;
    END IF;
END;
$$;

-- Policies previously created by seed.sql on local databases (removed from
-- seed.sql in the same change). Harmless if absent.
DO $$
BEGIN
    IF to_regclass('public.whale_species') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Allow public read access on whale_species" ON public.whale_species;
    END IF;
    IF to_regclass('public.prompts') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Users can read all prompts" ON public.prompts;
        DROP POLICY IF EXISTS "Users can create prompts" ON public.prompts;
    END IF;
    IF to_regclass('public.images') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Users can read approved images" ON public.images;
        DROP POLICY IF EXISTS "Users can create images" ON public.images;
    END IF;
    IF to_regclass('public.generated_images') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Users can read all generated_images" ON public.generated_images;
        DROP POLICY IF EXISTS "Users can create generated_images" ON public.generated_images;
    END IF;
    IF to_regclass('public.uploaded_images') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Users can read all uploaded_images" ON public.uploaded_images;
    END IF;
    IF to_regclass('public.tags') IS NOT NULL THEN
        DROP POLICY IF EXISTS "Allow public read access on tags" ON public.tags;
    END IF;
END;
$$;

-- No anon/authenticated policies are created on purpose. If direct
-- browser-to-Supabase access is ever wanted, add narrowly scoped policies
-- here (or in a later migration) rather than disabling RLS.

-- Housekeeping: public.handle_new_user() was the auth.users trigger function from the
-- Supabase-Auth era (20251102). 20260324 re-pointed the trigger at public.auth_users
-- through handle_new_auth_user(), leaving the old function orphaned.
DROP FUNCTION IF EXISTS public.handle_new_user();
