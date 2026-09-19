BEGIN;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'fk_generated_images_prompt_id'
  ) THEN
    ALTER TABLE generated_images
      ADD CONSTRAINT fk_generated_images_prompt_id
      FOREIGN KEY (prompt_id) REFERENCES prompts(id) ON DELETE RESTRICT;
  END IF;
END;
$$;

COMMIT;
