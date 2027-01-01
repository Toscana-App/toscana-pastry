-- 0037_storefront_settings: shop data the storefront shows
-- (odd/tasks/us-ent-01-envio-o-retiro.md, T2).
-- One row (id = 'singleton', like invoicing_settings), edited by the admin:
-- where and when customers pick up their order. US-MAIL-01 reads it for the
-- pickup mail and US-RES-01 adds the allergen notice.
-- No RLS: every signed-in customer reads it at checkout.
-- Target: PostgreSQL. Run once per database, as superuser, before deploying the
-- code. Idempotent.
-- (Fresh databases get it from Base.metadata.create_all; this script is for
--  existing databases. See tests/integration/data/test_migration_0037.py.)

-- === upgrade (portable) ===
CREATE TABLE IF NOT EXISTS storefront_settings (
  id              VARCHAR PRIMARY KEY DEFAULT 'singleton',
  pickup_address  VARCHAR(200) NOT NULL,
  pickup_hours    VARCHAR(200) NOT NULL,
  updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
  updated_by      VARCHAR NULL REFERENCES users(id) ON DELETE SET NULL,
  CONSTRAINT ck_storefront_settings_singleton CHECK (id = 'singleton')
);

-- === upgrade (postgres only) ===
-- 0018 already grants these through ALTER DEFAULT PRIVILEGES when the owner is
-- postgres; the explicit GRANT covers databases where another role owns it.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app') THEN
        GRANT SELECT, INSERT, UPDATE ON storefront_settings TO toscana_app;
    END IF;
END
$$;

-- === downgrade (commented) ===
-- DROP TABLE IF EXISTS storefront_settings;
