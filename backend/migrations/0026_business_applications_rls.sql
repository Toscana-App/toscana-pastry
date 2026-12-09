-- 0026_business_applications_rls
-- Row Level Security para business_applications (creada en 0025).
-- La tabla guarda datos privados del cliente (PII del representante), así que
-- la policy a nivel de DB complementa el filtro por user_id del repositorio
-- (defense in depth, no solo el repositorio — security.md §4).
-- Mismo patrón que 0018. El rol toscana_app y los grants ya existen desde
-- 0018; este archivo solo agrega la policy de la tabla.
-- Como 0018, se aplica a mano en producción como superuser, después del esquema.

-- Upgrade
ALTER TABLE business_applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE business_applications FORCE ROW LEVEL SECURITY;

CREATE POLICY policy_owner_business_applications ON business_applications TO toscana_app
    USING (
        current_setting('app.current_role', true) = 'admin'
        OR (
            current_setting('app.current_role', true) IN ('customer', 'negocio')
            AND user_id = current_setting('app.current_user_id', true)
        )
    )
    WITH CHECK (
        current_setting('app.current_role', true) = 'admin'
        OR (
            current_setting('app.current_role', true) IN ('customer', 'negocio')
            AND user_id = current_setting('app.current_user_id', true)
        )
    );

-- Downgrade
-- DROP POLICY IF EXISTS policy_owner_business_applications ON business_applications;
-- ALTER TABLE business_applications DISABLE ROW LEVEL SECURITY;
