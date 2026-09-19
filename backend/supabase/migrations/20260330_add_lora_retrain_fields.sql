-- Migration: Add LoRA retraining lineage fields
-- Date: 2026-03-30

ALTER TABLE public.training_jobs
ADD COLUMN IF NOT EXISTS parent_lora_model_id UUID
REFERENCES public.lora_models(id) ON DELETE SET NULL;

ALTER TABLE public.lora_models
ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1;

ALTER TABLE public.lora_models
ADD COLUMN IF NOT EXISTS parent_model_id UUID
REFERENCES public.lora_models(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_training_jobs_parent_lora_model_id
ON public.training_jobs(parent_lora_model_id);

CREATE INDEX IF NOT EXISTS idx_lora_models_parent_model_id
ON public.lora_models(parent_model_id);
