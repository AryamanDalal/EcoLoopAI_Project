-- NOTE: this file was originally named 20260323_fix_auth_users_fk_constraints.sql.
-- It shares that version prefix with 20260323_add_model_id_to_generated_images.sql,
-- and the Supabase CLI keys schema_migrations on the numeric prefix, so a fresh
-- `supabase db reset` failed on whichever file ran second. Renamed to 20260324 (its
-- position in the chain is unchanged). Hosted projects that already recorded
-- version 20260323 for this file: run
--   supabase migration repair --status reverted 20260323 && \
--   supabase migration repair --status applied 20260324
-- before the next `supabase db push`. Every statement is idempotent.

-- Migration: Fix FK constraints to reference public.auth_users instead of auth.users
-- The app uses public.auth_users for authentication, not Supabase's built-in auth.users.
-- This migration realigns all FK references and adds a trigger to auto-create public.users rows.

-- 1. Drop FKs pointing to auth.users (Supabase built-in)
ALTER TABLE public.users DROP CONSTRAINT IF EXISTS users_id_fkey;
ALTER TABLE public.training_jobs DROP CONSTRAINT IF EXISTS training_jobs_user_id_fkey;
ALTER TABLE public.lora_models DROP CONSTRAINT IF EXISTS lora_models_user_id_fkey;

-- 2. Clean up stale users rows before adding new FK
DELETE FROM public.users
WHERE id NOT IN (SELECT id FROM public.auth_users);

-- 3. Backfill: ensure all existing auth_users have a public.users row
INSERT INTO public.users (id, role, created_at)
SELECT au.id, 'authenticated', au.created_at
FROM public.auth_users au
WHERE NOT EXISTS (SELECT 1 FROM public.users u WHERE u.id = au.id)
ON CONFLICT (id) DO NOTHING;

-- 4. Add FKs pointing to public.auth_users (our custom table)
ALTER TABLE public.users ADD CONSTRAINT users_id_fkey
    FOREIGN KEY (id) REFERENCES public.auth_users(id) ON DELETE CASCADE;
ALTER TABLE public.training_jobs ADD CONSTRAINT training_jobs_user_id_fkey
    FOREIGN KEY (user_id) REFERENCES public.auth_users(id) ON DELETE CASCADE;
ALTER TABLE public.lora_models ADD CONSTRAINT lora_models_user_id_fkey
    FOREIGN KEY (user_id) REFERENCES public.auth_users(id) ON DELETE SET NULL;

-- 5. Drop old trigger on auth.users (was for Supabase Auth, no longer needed)
DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;

-- 6. Create trigger on public.auth_users to auto-create public.users row
CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.users (id, role, created_at)
    VALUES (NEW.id, 'authenticated', NOW())
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS on_auth_user_created ON public.auth_users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON public.auth_users
    FOR EACH ROW
    EXECUTE FUNCTION public.handle_new_auth_user();
