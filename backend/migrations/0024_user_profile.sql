-- 0024_user_profile: perfil de persona física (nombre, apellido, fecha de nacimiento, teléfono).
-- Target: PostgreSQL. Run once per database.
-- (Tests run the portable section below against SQLite; see
--  tests/integration/data/test_migration_0024.py.)

-- === upgrade (portable) ===
ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name VARCHAR(60);
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name VARCHAR(60);
ALTER TABLE users ADD COLUMN IF NOT EXISTS birthdate DATE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS phone VARCHAR(20);

-- === upgrade (postgres only) ===
-- nothing

-- === downgrade (commented) ===
-- ALTER TABLE users DROP COLUMN IF EXISTS first_name;
-- ALTER TABLE users DROP COLUMN IF EXISTS last_name;
-- ALTER TABLE users DROP COLUMN IF EXISTS birthdate;
-- ALTER TABLE users DROP COLUMN IF EXISTS phone;