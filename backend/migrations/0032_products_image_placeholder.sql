-- 0032_products_image_placeholder: tiny blurred preview of the product photo (US-IMG-06).
-- Holds a data:image/webp;base64 URL (under 1 KB) that the store shows while the
-- photo loads. NULL when the product has no photo, or for photos uploaded before
-- this migration until they are uploaded again (DI13).
-- Target: PostgreSQL. Run once per database, before deploying the code of US-IMG-06.
-- (Tests run the portable section below against SQLite; see
--  tests/integration/data/test_migration_0032.py.)

-- === upgrade (portable) ===
ALTER TABLE products ADD COLUMN image_placeholder TEXT;

-- === upgrade (postgres only) ===
-- nothing

-- === downgrade (commented) ===
-- ALTER TABLE products DROP COLUMN image_placeholder;
