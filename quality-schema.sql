BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS quality_contracts(
 dataset INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 revision INTEGER NOT NULL CHECK(revision>0), created REAL NOT NULL,
 dataset_revision INTEGER NOT NULL, completeness REAL NOT NULL CHECK(completeness BETWEEN 0 AND 100),
 freshness_hours REAL NOT NULL CHECK(freshness_hours>0), reject_extra INTEGER NOT NULL CHECK(reject_extra IN(0,1)),
 PRIMARY KEY(dataset,revision)
);
CREATE TABLE IF NOT EXISTS quality_columns(
 dataset INTEGER NOT NULL, revision INTEGER NOT NULL, ordinal INTEGER NOT NULL, name TEXT NOT NULL,
 expected TEXT NOT NULL, required INTEGER NOT NULL CHECK(required IN(0,1)),
 distinct_values INTEGER NOT NULL CHECK(distinct_values IN(0,1)), lower_bound TEXT, upper_bound TEXT,
 PRIMARY KEY(dataset,revision,name), UNIQUE(dataset,revision,ordinal),
 FOREIGN KEY(dataset,revision) REFERENCES quality_contracts ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS quality_runs(
 id INTEGER PRIMARY KEY, dataset INTEGER NOT NULL, revision INTEGER NOT NULL, created REAL NOT NULL,
 request TEXT NOT NULL UNIQUE, result TEXT NOT NULL,
 FOREIGN KEY(dataset,revision) REFERENCES quality_contracts ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS dataset_runs ON quality_runs(dataset,id DESC);
INSERT OR IGNORE INTO metadata(key,value) VALUES('qualitySchema','1');
COMMIT;
