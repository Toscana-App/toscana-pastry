-- 0039_order_status_emails: order status emails (odd/tasks/us-mail-01-avisos-de-estado.md, T3)
-- users.order_status_emails: the customer's preference, on by default; the
-- dispatcher reads it when it sends, so turning it off stops what is queued.
-- order_notifications: outbox written in the same commit as the status change
-- (ADR 0009). One row per (order, event); the dispatcher claims rows with
-- FOR UPDATE SKIP LOCKED, sends them and marks the result.
-- RLS: the request that changes the status writes the row (admin, the order's
-- owner or the `system` sweep); the dispatcher connects as toscana_app with
-- app.current_role = 'system' (it also reads orders through 0034).
-- Target: PostgreSQL. Run once per database, as superuser, before deploying the
-- code. Not idempotent (plain ADD COLUMN): run it once.
-- (Fresh databases get the tables from Base.metadata.create_all and the
--  policies only from this script. See tests/integration/data/test_migration_0039.py.)

-- === upgrade (portable) ===
ALTER TABLE users ADD COLUMN order_status_emails BOOLEAN NOT NULL DEFAULT TRUE;
-- When the customer last turned the emails on again: the unsubscribe link is
-- signed with it, so links from before stop working.
ALTER TABLE users ADD COLUMN order_emails_enabled_at TIMESTAMP WITH TIME ZONE NULL;

CREATE TABLE IF NOT EXISTS order_notifications (
  id               VARCHAR PRIMARY KEY,
  order_id         VARCHAR NOT NULL REFERENCES orders(id),
  event            VARCHAR(30) NOT NULL,
  status           VARCHAR(10) NOT NULL DEFAULT 'pending',
  attempts         INTEGER NOT NULL DEFAULT 0,
  next_attempt_at  TIMESTAMP WITH TIME ZONE NOT NULL,
  last_error       VARCHAR(200) NULL,
  created_at       TIMESTAMP WITH TIME ZONE NOT NULL,
  sent_at          TIMESTAMP WITH TIME ZONE NULL,
  CONSTRAINT uq_order_notifications_order_event UNIQUE (order_id, event),
  CONSTRAINT ck_order_notifications_status
    CHECK (status IN ('pending', 'sent', 'failed', 'skipped'))
);
CREATE INDEX IF NOT EXISTS ix_order_notifications_due
  ON order_notifications (status, next_attempt_at);

-- === upgrade (postgres only) ===
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app') THEN
        GRANT SELECT, INSERT, UPDATE ON order_notifications TO toscana_app;
    END IF;
END
$$;

ALTER TABLE order_notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE order_notifications FORCE ROW LEVEL SECURITY;

-- Same scoping as order_events (0018) plus the `system` role of the sweep and
-- the dispatcher.
CREATE POLICY policy_owner_order_notifications ON order_notifications TO toscana_app
    USING (
        current_setting('app.current_role', true) IN ('admin', 'system')
        OR EXISTS (
            SELECT 1 FROM orders o
            WHERE o.id = order_notifications.order_id
              AND o.customer_id = current_setting('app.current_user_id', true)
        )
    )
    WITH CHECK (
        current_setting('app.current_role', true) IN ('admin', 'system')
        OR EXISTS (
            SELECT 1 FROM orders o
            WHERE o.id = order_notifications.order_id
              AND o.customer_id = current_setting('app.current_user_id', true)
        )
    );

-- === downgrade (commented) ===
-- DROP POLICY IF EXISTS policy_owner_order_notifications ON order_notifications;
-- DROP TABLE IF EXISTS order_notifications;
-- ALTER TABLE users DROP COLUMN order_emails_enabled_at;
-- ALTER TABLE users DROP COLUMN order_status_emails;
