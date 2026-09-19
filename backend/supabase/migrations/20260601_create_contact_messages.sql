-- Migration: Create public.contact_messages (public contact-form submissions)
-- Date: 2026-06-01
--
-- WHY THIS FILE EXISTS
-- The contact endpoint (app/api/v1/endpoints/contact.py -> ContactService ->
-- SupabaseContactMessagesRepository) has written to this table since the
-- contact form shipped, but no migration ever created it, so a fresh
-- `supabase db reset` left the form failing with "relation contact_messages
-- does not exist". Column sizes mirror the request validation in
-- app/api/v1/schemas/contact_schemas.py (name <= 100, subject <= 200,
-- message <= 5000) and the read model in app/models/contact_message_model.py.
--
-- The table holds personal data (submitter name and email); RLS is enabled on
-- it by 20260919_enable_rls_all_tables.sql so only the backend's service role
-- can read it.

CREATE TABLE IF NOT EXISTS public.contact_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    subject VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_contact_messages_created_at
    ON public.contact_messages (created_at);
