-- 0031_products_image_key: products.image_url -> products.image_key (US-IMG-01).
-- The row stores the storage key (e.g. products/<id>/<hash>.png); the API builds
-- the absolute image_url on read from MEDIA_PUBLIC_BASE_URL.
-- Target: PostgreSQL. Run once per database, before deploying the code of US-IMG-01.
-- (Tests run the portable section below against SQLite; see
--  tests/integration/data/test_migration_0031.py.)

-- === upgrade (portable) ===
ALTER TABLE products RENAME COLUMN image_url TO image_key;
UPDATE products SET image_key = substr(image_key, 8) WHERE image_key LIKE '/media/%';

-- === upgrade (postgres only) ===
-- nothing

-- === downgrade (commented) ===
-- UPDATE products SET image_key = '/media/' || image_key WHERE image_key IS NOT NULL AND image_key NOT LIKE '/media/%';
-- ALTER TABLE products RENAME COLUMN image_key TO image_url;
