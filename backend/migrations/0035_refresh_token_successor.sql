-- 0035_refresh_token_successor: link a consumed refresh token -> successor jti.
-- Enables the grace-window retry (odd/tasks/refresh-reuse-grace.md): a retry
-- inside the window re-mints the already-issued successor instead of revoking
-- the family. Plain column, no FK: a successor row removed by the user
-- cascade delete must not block deleting the consumed row.
-- Fresh databases get it from Base.metadata.create_all; this script is for
-- existing databases.

-- === upgrade (portable) ===
ALTER TABLE refresh_tokens ADD COLUMN successor_jti VARCHAR NULL;
CREATE INDEX IF NOT EXISTS ix_refresh_tokens_successor_jti ON refresh_tokens (successor_jti);

-- === upgrade (postgres only) ===
-- nothing

-- === downgrade (commented) ===
-- DROP INDEX IF EXISTS ix_refresh_tokens_successor_jti;
-- ALTER TABLE refresh_tokens DROP COLUMN successor_jti;
