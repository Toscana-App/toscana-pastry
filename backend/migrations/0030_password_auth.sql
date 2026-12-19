-- 0030_password_auth: autenticación por email + contraseña (UC-08/09/10).
-- Target: PostgreSQL. Run once per database.
-- (Fresh databases get it from Base.metadata.create_all; this script is for
--  existing databases.)
-- (Tests run the portable section below against SQLite; see
--  tests/integration/data/test_migration_0030.py.)

-- === upgrade (portable) ===
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255);

-- El token_hash (SHA-256, único) es la clave natural: no necesita id
-- autoincremental, que no tiene sintaxis portable SQLite/Postgres.
CREATE TABLE IF NOT EXISTS password_reset_tokens (
  token_hash VARCHAR(64) PRIMARY KEY,
  user_id VARCHAR NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
  consumed_at TIMESTAMP WITH TIME ZONE NULL,
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_password_reset_tokens_user_id
    ON password_reset_tokens (user_id);

-- === upgrade (postgres only) ===
-- nothing

-- === downgrade (commented) ===
-- DROP TABLE IF EXISTS password_reset_tokens;
-- ALTER TABLE users DROP COLUMN IF EXISTS password_hash;
