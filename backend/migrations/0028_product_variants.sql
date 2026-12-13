-- 0028_product_variants: sabores por producto (US-SAB-01).
-- Un sabor ("variant" en el código) suma insumos extra a la receta base del
-- producto. product_variants guarda el sabor y variant_recipe_items sus extras,
-- con la misma forma que recipe_items (qty como TEXT, sin FK a ingredients).
-- Los sabores se borran siempre de forma lógica (deleted_at); el nombre es
-- único por producto sin distinguir mayúsculas solo entre los no borrados.
-- uq_product_variants_product_id_id existe para la FK compuesta de cart_items
-- (0029, US-SAB-06), que garantiza que el sabor pertenece al producto.
-- Sin RLS: es catálogo, igual que products.
-- Target: PostgreSQL. Run once per database, as superuser, before deploying the
-- code. Idempotent.
-- (Fresh databases get it from Base.metadata.create_all; this script is for
--  existing databases. See tests/integration/data/test_migration_0028.py.)

-- === upgrade (portable) ===
CREATE TABLE IF NOT EXISTS product_variants (
  id          VARCHAR PRIMARY KEY,
  product_id  VARCHAR NOT NULL REFERENCES products(id),
  name        VARCHAR(40) NOT NULL,
  position    INTEGER NOT NULL DEFAULT 0,
  available   BOOLEAN NOT NULL DEFAULT TRUE,
  created_at  TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
  deleted_at  TIMESTAMP WITH TIME ZONE NULL,
  CONSTRAINT ck_product_variants_name_length
    CHECK (char_length(name) BETWEEN 2 AND 40 AND name = btrim(name)),
  CONSTRAINT uq_product_variants_product_id_id UNIQUE (product_id, id)
);
CREATE INDEX IF NOT EXISTS ix_product_variants_product_id
  ON product_variants (product_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_product_variants_name_live
  ON product_variants (product_id, lower(name)) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS variant_recipe_items (
  id             VARCHAR PRIMARY KEY,
  variant_id     VARCHAR NOT NULL REFERENCES product_variants(id) ON DELETE CASCADE,
  ingredient_id  VARCHAR NOT NULL,
  qty            TEXT NOT NULL,
  unit           VARCHAR NOT NULL,
  position       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_variant_recipe_items_variant_id
  ON variant_recipe_items (variant_id);
CREATE INDEX IF NOT EXISTS ix_variant_recipe_items_ingredient_id
  ON variant_recipe_items (ingredient_id);

-- === upgrade (postgres only) ===
-- 0018 ya da estos permisos por ALTER DEFAULT PRIVILEGES cuando el dueño es
-- postgres; el GRANT explícito cubre bases donde las tablas las crea otro rol.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE
            ON product_variants, variant_recipe_items TO toscana_app;
    END IF;
END
$$;

-- === downgrade (commented) ===
-- DROP TABLE IF EXISTS variant_recipe_items;
-- DROP TABLE IF EXISTS product_variants;
