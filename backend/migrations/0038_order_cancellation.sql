-- 0038_order_cancellation: who cancelled an order, why, and a pending request
-- (odd/tasks/us-can-01-cancelar-pedido.md, T2).
-- "Cancellation requested" is not a new order status: the order stays `new`
-- with cancel_requested_at set until Toscana accepts or dismisses it, so
-- filters, CSV export, dashboard and weekly summary stay unchanged.
-- cancelled_by: customer (portal), admin (back office, also a rejected
-- receipt) or system (24 h payment expiry). Existing orders keep NULL.
-- Target: PostgreSQL. Run once per database, as superuser, before deploying the
-- code. Not idempotent (plain ADD COLUMN): run it once.
-- (Fresh databases get it from Base.metadata.create_all; this script is for
--  existing databases. See tests/integration/data/test_migration_0038.py.)

-- === upgrade (portable) ===
ALTER TABLE orders ADD COLUMN cancel_requested_at TIMESTAMP WITH TIME ZONE NULL;
ALTER TABLE orders ADD COLUMN cancelled_by VARCHAR(10) NULL
  CONSTRAINT ck_orders_cancelled_by
  CHECK (cancelled_by IN ('customer', 'admin', 'system'));
ALTER TABLE orders ADD COLUMN cancel_reason VARCHAR(40) NULL;
ALTER TABLE orders ADD COLUMN cancel_note VARCHAR(200) NULL;
-- When it was cancelled: "paid after cancel" means paid_at > cancelled_at.
ALTER TABLE orders ADD COLUMN cancelled_at TIMESTAMP WITH TIME ZONE NULL;

-- === upgrade (postgres only) ===
-- nothing: orders keeps its RLS policies (0018, 0034); the new columns are
-- covered by them.

-- === downgrade (commented) ===
-- ALTER TABLE orders DROP COLUMN cancelled_at;
-- ALTER TABLE orders DROP COLUMN cancel_note;
-- ALTER TABLE orders DROP COLUMN cancel_reason;
-- ALTER TABLE orders DROP COLUMN cancelled_by;
-- ALTER TABLE orders DROP COLUMN cancel_requested_at;
