-- 0034_payment_expiry_sweep_rls: system policy on orders
-- (odd/tasks/payment-expiry-sweep.md — T2).
-- Target: PostgreSQL. Run once per database.
-- (The periodic expiry sweep connects as toscana_app with
--  app.current_role = 'system': it reads candidate orders and applies the
--  expiry transition. The domain decides; this policy only grants access.)

-- === upgrade (portable) ===
-- nothing: RLS policies are PostgreSQL-only.

-- === upgrade (postgres only) ===
-- Scoped to SELECT + UPDATE only: the sweep reads candidates and applies the
-- new/pending -> cancelled/failed transition; it must not insert or delete.
-- Permissive policies are OR-combined (verified empirically), so the existing
-- customer/admin scoping in 0018 keeps working unchanged.
CREATE POLICY policy_system_orders_select ON orders
    FOR SELECT TO toscana_app
    USING (current_setting('app.current_role', true) = 'system');

CREATE POLICY policy_system_orders_update ON orders
    FOR UPDATE TO toscana_app
    USING (current_setting('app.current_role', true) = 'system')
    WITH CHECK (current_setting('app.current_role', true) = 'system');

-- === downgrade (commented) ===
-- DROP POLICY IF EXISTS policy_system_orders_select ON orders;
-- DROP POLICY IF EXISTS policy_system_orders_update ON orders;
