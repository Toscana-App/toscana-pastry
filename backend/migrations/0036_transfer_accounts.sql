-- 0036_transfer_accounts: bank account the shop shows for transfer payments
-- (odd/tasks/us-tra-01-datos-para-transferir.md, T2).
-- transfer_accounts holds one row (id = 'singleton', like invoicing_settings),
-- edited by the admin. transfer_account_changes is append-only: one row per
-- changed field, written in the same commit as the change (ADR 0003), so a
-- change of the destination account is always traceable.
-- No secrets and no real account data here: the admin loads the values.
-- RLS: every signed-in role reads the account at checkout (decision 2), but
-- only app.current_role = 'admin' writes it or reads its change log: the
-- destination account is the most sensitive value for fraud (review of #264).
-- Target: PostgreSQL. Run once per database, as superuser, before deploying the
-- code. Idempotent.
-- (Fresh databases get it from Base.metadata.create_all; this script is for
--  existing databases. See tests/integration/data/test_migration_0036.py.)

-- === upgrade (portable) ===
CREATE TABLE IF NOT EXISTS transfer_accounts (
  id           VARCHAR PRIMARY KEY DEFAULT 'singleton',
  alias        VARCHAR(20) NOT NULL,
  cbu          VARCHAR(22) NOT NULL,
  holder_name  VARCHAR(100) NOT NULL,
  bank_name    VARCHAR(100) NOT NULL,
  holder_cuit  VARCHAR(11) NOT NULL,
  version      INTEGER NOT NULL DEFAULT 1,
  updated_at   TIMESTAMP WITH TIME ZONE NOT NULL,
  updated_by   VARCHAR NULL REFERENCES users(id) ON DELETE SET NULL,
  CONSTRAINT ck_transfer_accounts_singleton CHECK (id = 'singleton')
);

CREATE TABLE IF NOT EXISTS transfer_account_changes (
  id          VARCHAR PRIMARY KEY,
  changed_at  TIMESTAMP WITH TIME ZONE NOT NULL,
  changed_by  VARCHAR NULL REFERENCES users(id) ON DELETE SET NULL,
  changed_by_email VARCHAR(320) NULL,
  field       VARCHAR(20) NOT NULL,
  old_value   VARCHAR(100) NULL,
  new_value   VARCHAR(100) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_transfer_account_changes_changed_at
  ON transfer_account_changes (changed_at);

-- === upgrade (postgres only) ===
-- Added by the review of #264, for databases that ran an earlier copy of this
-- script: the version the PUT checks, and who changed it as text.
ALTER TABLE transfer_accounts
  ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE transfer_account_changes
  ADD COLUMN IF NOT EXISTS changed_by_email VARCHAR(320) NULL;

-- 0018 already grants these through ALTER DEFAULT PRIVILEGES when the owner is
-- postgres; the explicit GRANT covers databases where another role owns them.
-- The change log is append-only for the app: no UPDATE or DELETE.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app') THEN
        GRANT SELECT, INSERT, UPDATE ON transfer_accounts TO toscana_app;
        GRANT SELECT, INSERT ON transfer_account_changes TO toscana_app;
        REVOKE UPDATE, DELETE ON transfer_account_changes FROM toscana_app;
    END IF;
END
$$;

ALTER TABLE transfer_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE transfer_accounts FORCE ROW LEVEL SECURITY;
ALTER TABLE transfer_account_changes ENABLE ROW LEVEL SECURITY;
ALTER TABLE transfer_account_changes FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS policy_read_transfer_accounts ON transfer_accounts;
CREATE POLICY policy_read_transfer_accounts ON transfer_accounts
    FOR SELECT TO toscana_app
    USING (current_setting('app.current_role', true) IN ('admin', 'customer', 'negocio'));

DROP POLICY IF EXISTS policy_admin_insert_transfer_accounts ON transfer_accounts;
CREATE POLICY policy_admin_insert_transfer_accounts ON transfer_accounts
    FOR INSERT TO toscana_app
    WITH CHECK (current_setting('app.current_role', true) = 'admin');

DROP POLICY IF EXISTS policy_admin_update_transfer_accounts ON transfer_accounts;
CREATE POLICY policy_admin_update_transfer_accounts ON transfer_accounts
    FOR UPDATE TO toscana_app
    USING (current_setting('app.current_role', true) = 'admin')
    WITH CHECK (current_setting('app.current_role', true) = 'admin');

DROP POLICY IF EXISTS policy_admin_transfer_account_changes ON transfer_account_changes;
CREATE POLICY policy_admin_transfer_account_changes ON transfer_account_changes
    FOR ALL TO toscana_app
    USING (current_setting('app.current_role', true) = 'admin')
    WITH CHECK (current_setting('app.current_role', true) = 'admin');

-- === downgrade (commented) ===
-- DROP POLICY IF EXISTS policy_admin_transfer_account_changes ON transfer_account_changes;
-- DROP POLICY IF EXISTS policy_admin_update_transfer_accounts ON transfer_accounts;
-- DROP POLICY IF EXISTS policy_admin_insert_transfer_accounts ON transfer_accounts;
-- DROP POLICY IF EXISTS policy_read_transfer_accounts ON transfer_accounts;
-- DROP TABLE IF EXISTS transfer_account_changes;
-- DROP TABLE IF EXISTS transfer_accounts;
