-- 0029_variant_lines: sabor en las líneas de carrito, pedido y presupuesto
-- (US-SAB-06).
-- cart_items pasa de PK (user_id, product_id) a un id propio: un mismo producto
-- puede estar en el carrito una vez por sabor. El DEFAULT de id completa las
-- filas existentes y deja que el código anterior siga insertando sin id durante
-- la ventana de deploy. El único (user_id, product_id, variant_id) trata NULL
-- como valor: un producto sin sabor sigue siendo una sola línea.
-- La FK compuesta garantiza que el sabor pertenece al producto de la línea; con
-- variant_id NULL no se evalúa (MATCH SIMPLE).
-- order_items y budget_items guardan variant_id y una copia del nombre del sabor
-- (snapshot histórico, sin FK, igual que product_id).
-- Las policies RLS de 0018 no cambian: solo usan user_id.
-- Requiere 0028. Target: PostgreSQL 15+ (NULLS NOT DISTINCT). Run once per
-- database, as superuser, before deploying the code. Idempotent.
-- (Fresh databases get it from Base.metadata.create_all; this script is for
--  existing databases. See tests/integration/data/test_migration_0029.py.)

-- === upgrade (portable) ===
ALTER TABLE cart_items ADD COLUMN IF NOT EXISTS id VARCHAR NOT NULL DEFAULT gen_random_uuid()::text;
ALTER TABLE cart_items ADD COLUMN IF NOT EXISTS variant_id VARCHAR NULL;

ALTER TABLE order_items ADD COLUMN IF NOT EXISTS variant_id VARCHAR NULL;
ALTER TABLE order_items ADD COLUMN IF NOT EXISTS variant_name VARCHAR(40) NULL;
ALTER TABLE budget_items ADD COLUMN IF NOT EXISTS variant_id VARCHAR NULL;
ALTER TABLE budget_items ADD COLUMN IF NOT EXISTS variant_name VARCHAR(40) NULL;

-- === upgrade (postgres only) ===
-- Replace the primary key whatever its current name is (cart_items_pkey on a
-- default install), unless it is already (id).
DO $$
DECLARE
  pk_name TEXT;
  pk_is_id BOOLEAN;
BEGIN
  SELECT c.conname,
         (SELECT array_agg(a.attname::text ORDER BY a.attname)
            FROM pg_attribute a
           WHERE a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)) = ARRAY['id']
    INTO pk_name, pk_is_id
    FROM pg_constraint c
   WHERE c.conrelid = 'cart_items'::regclass AND c.contype = 'p';
  IF pk_name IS NOT NULL AND NOT pk_is_id THEN
    EXECUTE format('ALTER TABLE cart_items DROP CONSTRAINT %I', pk_name);
    pk_name := NULL;
  END IF;
  IF pk_name IS NULL THEN
    ALTER TABLE cart_items ADD PRIMARY KEY (id);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
     WHERE conrelid = 'cart_items'::regclass
       AND conname = 'uq_cart_items_user_product_variant'
  ) THEN
    ALTER TABLE cart_items ADD CONSTRAINT uq_cart_items_user_product_variant
      UNIQUE NULLS NOT DISTINCT (user_id, product_id, variant_id);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
     WHERE conrelid = 'cart_items'::regclass
       AND conname = 'fk_cart_items_variant'
  ) THEN
    ALTER TABLE cart_items ADD CONSTRAINT fk_cart_items_variant
      FOREIGN KEY (product_id, variant_id)
      REFERENCES product_variants (product_id, id);
  END IF;
END $$;

-- === downgrade (commented) ===
-- Run only after removing every line with a variant (the old key cannot hold
-- two lines of the same product).
-- ALTER TABLE budget_items DROP COLUMN IF EXISTS variant_name;
-- ALTER TABLE budget_items DROP COLUMN IF EXISTS variant_id;
-- ALTER TABLE order_items DROP COLUMN IF EXISTS variant_name;
-- ALTER TABLE order_items DROP COLUMN IF EXISTS variant_id;
-- ALTER TABLE cart_items DROP CONSTRAINT IF EXISTS fk_cart_items_variant;
-- ALTER TABLE cart_items DROP CONSTRAINT IF EXISTS uq_cart_items_user_product_variant;
-- ALTER TABLE cart_items DROP CONSTRAINT IF EXISTS cart_items_pkey;
-- ALTER TABLE cart_items ADD PRIMARY KEY (user_id, product_id);
-- ALTER TABLE cart_items DROP COLUMN IF EXISTS variant_id;
-- ALTER TABLE cart_items DROP COLUMN IF EXISTS id;
