BEGIN IMMEDIATE;
-- Older schedulers cannot safely advance interval, exclusion or count rules.
CREATE TABLE IF NOT EXISTS event_jobs(
 item INTEGER PRIMARY KEY REFERENCES items ON DELETE CASCADE,
 zone TEXT NOT NULL, lead INTEGER NOT NULL, next REAL, signature TEXT NOT NULL, processed REAL
);
CREATE INDEX IF NOT EXISTS event_due ON event_jobs(next) WHERE next IS NOT NULL;
INSERT OR IGNORE INTO metadata(key,value) VALUES('eventSchema','1');
COMMIT;
