-- Ensure images.file_path has a unique constraint so ON CONFLICT works
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'images_file_path_unique'
            AND conrelid = 'public.images'::regclass
    ) THEN
        ALTER TABLE public.images
        ADD CONSTRAINT images_file_path_unique UNIQUE (file_path);
    END IF;
END;
$$;
