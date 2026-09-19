-- Migration: Add LoRA models and training jobs tables
-- Created: 2025-12-01
-- Purpose: Support custom LoRA model training and HuggingFace imports for image generation

-- =============================================================================
-- Table: lora_models
-- Stores all available LoRA models (user-trained, HuggingFace-imported, system defaults)
-- =============================================================================
CREATE TABLE IF NOT EXISTS public.lora_models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    trigger_word VARCHAR(100),

    -- Model classification
    source_type VARCHAR(50) NOT NULL CHECK (source_type IN ('replicate_trained', 'huggingface', 'system_default')),
    model_type VARCHAR(50) NOT NULL CHECK (model_type IN ('flux', 'sdxl')),

    -- Storage/reference URLs
    weights_url TEXT,                    -- Supabase storage URL for cached weights
    external_url TEXT,                   -- Original HuggingFace URL or Replicate model URL
    replicate_model_version TEXT,        -- Replicate model version if trained via Replicate

    -- Ownership and visibility
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    is_public BOOLEAN DEFAULT TRUE,
    is_active BOOLEAN DEFAULT TRUE,

    -- Metadata
    thumbnail_url TEXT,
    training_job_id UUID,                -- Reference to training_jobs table (added after table creation)
    sample_images JSONB,                 -- Array of sample image URLs
    metadata JSONB,                      -- Additional model info (steps, epochs, etc.)

    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes for lora_models
CREATE INDEX IF NOT EXISTS idx_lora_models_user_id ON public.lora_models(user_id);
CREATE INDEX IF NOT EXISTS idx_lora_models_source_type ON public.lora_models(source_type);
CREATE INDEX IF NOT EXISTS idx_lora_models_model_type ON public.lora_models(model_type);
CREATE INDEX IF NOT EXISTS idx_lora_models_is_public ON public.lora_models(is_public) WHERE is_public = TRUE;
CREATE INDEX IF NOT EXISTS idx_lora_models_is_active ON public.lora_models(is_active) WHERE is_active = TRUE;

-- =============================================================================
-- Table: training_jobs
-- Tracks LoRA training jobs initiated via Replicate
-- =============================================================================
CREATE TABLE IF NOT EXISTS public.training_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,

    -- Job configuration
    model_name VARCHAR(255) NOT NULL,
    trigger_word VARCHAR(100) NOT NULL,
    model_type VARCHAR(50) NOT NULL CHECK (model_type IN ('flux', 'sdxl')),
    trainer_model VARCHAR(255) NOT NULL,

    -- Replicate integration
    replicate_training_id TEXT,

    -- Status tracking
    status VARCHAR(50) NOT NULL DEFAULT 'pending' CHECK (status IN (
        'pending', 'uploading', 'queued', 'processing', 'succeeded', 'failed', 'cancelled'
    )),
    progress DECIMAL(5,2),               -- 0.00 to 100.00
    error_message TEXT,

    -- Input/output
    input_images_url TEXT,               -- ZIP file URL in Supabase storage
    output_weights_url TEXT,             -- Final trained weights URL
    output_lora_model_id UUID REFERENCES public.lora_models(id) ON DELETE SET NULL,

    -- Cost tracking
    estimated_cost DECIMAL(10,4),
    actual_cost DECIMAL(10,4),

    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes for training_jobs
CREATE INDEX IF NOT EXISTS idx_training_jobs_user_id ON public.training_jobs(user_id);
CREATE INDEX IF NOT EXISTS idx_training_jobs_status ON public.training_jobs(status);
CREATE INDEX IF NOT EXISTS idx_training_jobs_replicate_id ON public.training_jobs(replicate_training_id);

-- =============================================================================
-- Add foreign key from lora_models.training_job_id to training_jobs
-- =============================================================================
ALTER TABLE public.lora_models
ADD CONSTRAINT fk_lora_models_training_job
FOREIGN KEY (training_job_id) REFERENCES public.training_jobs(id) ON DELETE SET NULL;

-- =============================================================================
-- Modify generated_images table to support LoRA model reference
-- =============================================================================
ALTER TABLE public.generated_images
ADD COLUMN IF NOT EXISTS lora_model_id UUID REFERENCES public.lora_models(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_generated_images_lora_model ON public.generated_images(lora_model_id);

-- =============================================================================
-- Insert default system LoRA model
-- =============================================================================
-- This is the adapter offered as "Whale LoRA (Default)" in the generation UI.
-- external_url is the HuggingFace adapter repo that host_model_service loads
-- onto the SDXL base when a LoRA has no Replicate-trained version; it must be
-- an HF repo id (owner/name), and replicate_model_version must stay NULL for
-- an HF-sourced default, otherwise the loader falls back to plain SDXL.
-- FORKS: replace lora_source/external_url with your own adapter (or update the
-- row in your database) -- the row is data, not schema.
INSERT INTO public.lora_models (
    name,
    description,
    trigger_word,
    source_type,
    model_type,
    external_url,
    replicate_model_version,
    is_public,
    is_active,
    metadata
) VALUES (
    'Whale LoRA (Default)',
    'Default drone-perspective whale LoRA trained on humpback whale images',
    NULL,
    'system_default',
    'sdxl',
    'henrysun9074/drone-humpback-whale-lora-1',
    NULL,
    TRUE,
    TRUE,
    '{"base_model": "stabilityai/stable-diffusion-xl-base-1.0", "lora_source": "henrysun9074/drone-humpback-whale-lora-1"}'::jsonb
) ON CONFLICT DO NOTHING;

-- =============================================================================
-- Enable Row Level Security (RLS) for new tables
-- =============================================================================
ALTER TABLE public.lora_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.training_jobs ENABLE ROW LEVEL SECURITY;

-- Policy: Anyone authenticated can view public active models
CREATE POLICY "Users can view public active lora models"
ON public.lora_models FOR SELECT
TO authenticated
USING (is_public = TRUE AND is_active = TRUE);

-- Policy: Users can view their own models (even if not public)
CREATE POLICY "Users can view own lora models"
ON public.lora_models FOR SELECT
TO authenticated
USING (user_id = auth.uid());

-- Policy: Users can insert their own models
CREATE POLICY "Users can insert own lora models"
ON public.lora_models FOR INSERT
TO authenticated
WITH CHECK (user_id = auth.uid());

-- Policy: Users can update their own models
CREATE POLICY "Users can update own lora models"
ON public.lora_models FOR UPDATE
TO authenticated
USING (user_id = auth.uid())
WITH CHECK (user_id = auth.uid());

-- Policy: Users can view their own training jobs
CREATE POLICY "Users can view own training jobs"
ON public.training_jobs FOR SELECT
TO authenticated
USING (user_id = auth.uid());

-- Policy: Users can insert their own training jobs
CREATE POLICY "Users can insert own training jobs"
ON public.training_jobs FOR INSERT
TO authenticated
WITH CHECK (user_id = auth.uid());

-- Policy: Users can update their own training jobs
CREATE POLICY "Users can update own training jobs"
ON public.training_jobs FOR UPDATE
TO authenticated
USING (user_id = auth.uid())
WITH CHECK (user_id = auth.uid());

-- Service role bypass for backend operations
CREATE POLICY "Service role full access to lora_models"
ON public.lora_models FOR ALL
TO service_role
USING (TRUE)
WITH CHECK (TRUE);

CREATE POLICY "Service role full access to training_jobs"
ON public.training_jobs FOR ALL
TO service_role
USING (TRUE)
WITH CHECK (TRUE);
