-- ============================================================
-- QatariProp PostgreSQL Initialization
-- Runs ONCE on first database creation via Docker entrypoint.
-- ============================================================

-- Required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";    -- UUID generation
CREATE EXTENSION IF NOT EXISTS "pg_trgm";      -- Fuzzy text search (ILIKE performance)
CREATE EXTENSION IF NOT EXISTS "unaccent";     -- Accent-insensitive search (Arabic)
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements"; -- Query performance monitoring

-- Timezone
SET timezone = 'Asia/Qatar';
ALTER DATABASE qatariprop SET timezone TO 'Asia/Qatar';

-- Encoding check
DO $$
BEGIN
  IF current_setting('server_encoding') != 'UTF8' THEN
    RAISE WARNING 'Database encoding is not UTF8. Arabic text may not store correctly.';
  END IF;
END $$;
