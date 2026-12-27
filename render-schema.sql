BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS renders(
 id TEXT PRIMARY KEY, name TEXT, config TEXT NOT NULL, created REAL, changed REAL, state TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, progress INTEGER NOT NULL DEFAULT 0,
 file TEXT, size INTEGER, error TEXT);
CREATE INDEX IF NOT EXISTS render_state ON renders(state,created);
PRAGMA user_version=2;
COMMIT;
