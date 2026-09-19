-- Migration: Add model_id column to generated_images table
-- Date: 2026-03-23
-- Purpose: Track which Replicate/HF model was used to generate each image

ALTER TABLE generated_images ADD COLUMN IF NOT EXISTS model_id VARCHAR(255);

COMMENT ON COLUMN generated_images.model_id IS 'Replicate or HuggingFace model identifier used for generation (e.g. black-forest-labs/flux-dev)';
