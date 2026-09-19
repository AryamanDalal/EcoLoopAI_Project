-- Migration: Refactor users table to use auth.users FK instead of standalone PK
-- This migration changes the users table from having its own UUID primary key
-- to having a foreign key reference to auth.users(id)

-- Step 1: Drop the account_migrated_from self-reference FK (no longer needed)
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_account_migrated_from_fkey;
ALTER TABLE users DROP COLUMN IF EXISTS account_migrated_from;

-- Step 2: Drop all foreign key constraints that reference users(id)
-- We'll recreate them after changing the users table structure

-- Activity log
ALTER TABLE activity_log DROP CONSTRAINT IF EXISTS activity_log_user_id_fkey;

-- Images (user_id and approved_by)
ALTER TABLE images DROP CONSTRAINT IF EXISTS images_user_id_fkey;
ALTER TABLE images DROP CONSTRAINT IF EXISTS images_approved_by_fkey;

-- Prompts
ALTER TABLE prompts DROP CONSTRAINT IF EXISTS prompts_user_id_fkey;

-- Ratings
ALTER TABLE ratings DROP CONSTRAINT IF EXISTS ratings_user_id_fkey;

-- Model checkpoints
ALTER TABLE model_checkpoints DROP CONSTRAINT IF EXISTS model_checkpoints_created_by_fkey;

-- Training datasets
ALTER TABLE training_datasets DROP CONSTRAINT IF EXISTS training_datasets_created_by_fkey;

-- Step 3: Drop the old primary key constraint on users
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_pkey;

-- Step 4: Remove the email column (now in auth.users)
ALTER TABLE users DROP COLUMN IF EXISTS email;

-- Step 5: Make id a foreign key to auth.users instead of a standalone PK
-- First, ensure the id column doesn't have DEFAULT gen_random_uuid()
ALTER TABLE users ALTER COLUMN id DROP DEFAULT;

-- Now add the primary key back
ALTER TABLE users ADD PRIMARY KEY (id);

-- Add foreign key constraint to auth.users
ALTER TABLE users ADD CONSTRAINT users_id_fkey 
    FOREIGN KEY (id) REFERENCES auth.users(id) ON DELETE CASCADE;

-- Step 6: Recreate all foreign key constraints for tables referencing users(id)

-- Activity log
ALTER TABLE activity_log ADD CONSTRAINT activity_log_user_id_fkey 
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL;

-- Images (user_id and approved_by)
ALTER TABLE images ADD CONSTRAINT images_user_id_fkey 
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;

ALTER TABLE images ADD CONSTRAINT images_approved_by_fkey 
    FOREIGN KEY (approved_by) REFERENCES users(id) ON DELETE SET NULL;

-- Prompts
ALTER TABLE prompts ADD CONSTRAINT prompts_user_id_fkey 
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;

-- Ratings
ALTER TABLE ratings ADD CONSTRAINT ratings_user_id_fkey 
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;

-- Model checkpoints
ALTER TABLE model_checkpoints ADD CONSTRAINT model_checkpoints_created_by_fkey 
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL;

-- Training datasets
ALTER TABLE training_datasets ADD CONSTRAINT training_datasets_created_by_fkey 
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL;

-- Step 7: Update the trigger function to handle new auth users
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.users (id, role, created_at)
    VALUES (NEW.id, 'authenticated', NOW())
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- Ensure trigger exists
DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW
    EXECUTE FUNCTION public.handle_new_user();