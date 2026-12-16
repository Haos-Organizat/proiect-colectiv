-- #14 Încărcare poză eveniment: bucket public în Supabase Storage
-- Formate permise: JPG, JPEG, PNG; mărime maximă: 2 MB (2097152 bytes).
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'event-images',
    'event-images',
    TRUE,
    2097152,
    ARRAY['image/jpeg', 'image/png']
)
ON CONFLICT (id) DO UPDATE
SET public = EXCLUDED.public,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_policies
         WHERE schemaname = 'storage'
           AND tablename = 'objects'
           AND policyname = 'Public read event images'
    ) THEN
        CREATE POLICY "Public read event images"
            ON storage.objects
            FOR SELECT
            USING (bucket_id = 'event-images');
    END IF;
END;
$$;
