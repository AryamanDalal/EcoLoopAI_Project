-- Migration: Add training image type, description column, and training_images table
-- Date: 2026-03-19

-- 1. Add 'training' to image_type CHECK constraint on images table
ALTER TABLE images DROP CONSTRAINT IF EXISTS images_image_type_check;
ALTER TABLE images ADD CONSTRAINT images_image_type_check
    CHECK (image_type IN ('uploaded', 'generated', 'training'));

-- 2. Add description column to images table (for all image types)
-- This will store user-provided captions for training images,
-- and later AI-generated descriptions for all images.
ALTER TABLE images ADD COLUMN IF NOT EXISTS description TEXT;

-- 3. Create training_images child table (mirrors uploaded_images/generated_images pattern)
CREATE TABLE IF NOT EXISTS training_images (
    image_id UUID PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE,
    training_job_id UUID REFERENCES training_jobs(id) ON DELETE SET NULL,
    original_filename VARCHAR(255),
    caption TEXT,  -- the user-provided caption (inline or from CSV)
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_training_images_job ON training_images(training_job_id);
