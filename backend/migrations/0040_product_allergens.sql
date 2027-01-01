-- 0040_product_allergens: allergens of each product, the trace notice and the
-- "Sin TACC"/"Sin gluten" tags out (odd/tasks/us-res-01-filtro-alergenos.md, T2).
-- products.allergens: closed list (tree_nuts, egg, milk, gluten, soy), apart
-- from the free tags. Every current product gets "Contiene frutos secos" (all
-- of them use almond flour) and stays unreviewed until the admin saves its
-- allergens (PR1, decided by Gaspar on 2027-01-01): with an allergen filter on,
-- the store hides unreviewed products.
-- storefront_settings.allergen_notice: the trace notice, editable by the admin.
-- Decision 8: "Sin TACC" and "Sin gluten" leave products.tags (budgets keep
-- their copy); the API rejects them from now on.
-- Target: PostgreSQL. Run once per database, as superuser, before deploying the
-- code. Not idempotent (plain ADD COLUMN): run it once.
-- (Fresh databases get the columns from Base.metadata.create_all.
--  See tests/integration/data/test_migration_0040.py.)

-- === upgrade (portable) ===
ALTER TABLE products ADD COLUMN allergens JSON NOT NULL DEFAULT '[]';
ALTER TABLE products ADD COLUMN allergens_reviewed BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE products SET allergens = '["tree_nuts"]', allergens_reviewed = FALSE;
ALTER TABLE storefront_settings ADD COLUMN allergen_notice VARCHAR(500) NOT NULL
  DEFAULT 'Elaborado en un ambiente donde se manipulan frutos secos, huevo y leche. Puede contener trazas.';

-- === upgrade (postgres only) ===
-- products.tags is JSONB in Postgres: match the column type.
ALTER TABLE products ALTER COLUMN allergens DROP DEFAULT;
ALTER TABLE products ALTER COLUMN allergens TYPE JSONB USING allergens::jsonb;
ALTER TABLE products ALTER COLUMN allergens SET DEFAULT '[]'::jsonb;

-- Same normalization as domain/allergens.py is_forbidden_tag: no accents, no
-- case, "-" and "_" as spaces, spaces collapsed.
UPDATE products
SET tags = COALESCE(
    (
        SELECT jsonb_agg(tag.value ORDER BY tag.ordinality)
        FROM jsonb_array_elements_text(products.tags) WITH ORDINALITY AS tag(value, ordinality)
        WHERE btrim(regexp_replace(
                  translate(lower(tag.value), 'áéíóúüàèìòù-_', 'aeiouuaeiou  '),
                  '\s+', ' ', 'g'))
              NOT IN ('sin tacc', 'sin gluten')
    ),
    '[]'::jsonb
);

-- === downgrade (commented) ===
-- ALTER TABLE storefront_settings DROP COLUMN allergen_notice;
-- ALTER TABLE products DROP COLUMN allergens_reviewed;
-- ALTER TABLE products DROP COLUMN allergens;
-- (the removed tags are not restored)
