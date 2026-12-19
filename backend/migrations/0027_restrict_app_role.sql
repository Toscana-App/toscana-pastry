-- 0027_restrict_app_role
-- Endurece el rol de la app (US-SEC-02, S7).
-- toscana_app ya no puede crear objetos en el esquema public: el esquema lo
-- aplican las migraciones, nunca la API.
-- La password placeholder de 0018 se borra: el rol queda sin password hasta
-- que el runbook de deploy (security.md §4) le asigne una desde un secreto con
-- ALTER ROLE toscana_app PASSWORD :'app_password'. Ese ALTER va solo en el
-- runbook, nunca en un .sql versionado.
-- Hasta correr ese paso, toscana_app no puede iniciar sesión con password:
-- aplicar esta migración y el runbook juntos.
-- Idempotente: crea el rol si no existe (sin password) y se puede repetir.
-- La password se borra una sola vez: la primera corrida deja una marca en el
-- comentario del rol, y las siguientes no tocan la password que puso el
-- runbook.
-- Se aplica a mano en producción como superuser, después de 0018.

-- Upgrade
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app') THEN
        CREATE ROLE toscana_app WITH LOGIN NOCREATEDB NOCREATEROLE;
    END IF;
END
$$;

DO $$
BEGIN
    IF shobj_description(
        (SELECT oid FROM pg_roles WHERE rolname = 'toscana_app'), 'pg_authid'
    ) IS DISTINCT FROM '0027: placeholder password removed' THEN
        ALTER ROLE toscana_app WITH PASSWORD NULL;
        COMMENT ON ROLE toscana_app IS '0027: placeholder password removed';
    END IF;
END
$$;

REVOKE CREATE ON SCHEMA public FROM toscana_app;

-- Downgrade
-- GRANT CREATE ON SCHEMA public TO toscana_app;
-- COMMENT ON ROLE toscana_app IS NULL;
-- La password no se restaura: la asigna el runbook de deploy desde un secreto.
