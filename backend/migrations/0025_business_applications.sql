-- 0025_business_applications: solicitudes de onboarding de negocio (pending).
-- Target: PostgreSQL. Run once per database.
-- (Fresh databases get it from Base.metadata.create_all; this script is for
--  existing databases.)
-- Renumbrado de 0021: ese numero lo ocupa la cadena de pedidos (#89 orders_receipt).

-- === upgrade (portable) ===
CREATE TABLE IF NOT EXISTS business_applications (
  id VARCHAR PRIMARY KEY,
  user_id VARCHAR NOT NULL UNIQUE REFERENCES users(id),
  first_name VARCHAR(60) NOT NULL,
  last_name VARCHAR(80) NOT NULL,
  dni VARCHAR(8) NOT NULL,
  street_line_1 VARCHAR(120) NOT NULL,
  city VARCHAR(80) NOT NULL,
  status VARCHAR(16) NOT NULL,
  created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
  decided_at TIMESTAMP WITH TIME ZONE NULL
);
CREATE INDEX IF NOT EXISTS idx_business_applications_status ON business_applications (status);

-- === upgrade (postgres only) ===
-- nothing

-- === downgrade (commented) ===
-- DROP TABLE IF EXISTS business_applications;