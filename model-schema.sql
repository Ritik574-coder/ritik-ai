BEGIN IMMEDIATE;
-- Foreign keys between datasets are distinct from ordered processing dependencies.
CREATE TABLE IF NOT EXISTS dataset_links(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 child INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 parent INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 cardinality TEXT NOT NULL CHECK(cardinality IN ('N:1','1:1')),
 signature TEXT NOT NULL, changed REAL NOT NULL,
 UNIQUE(child,parent,signature)
);
CREATE INDEX IF NOT EXISTS dataset_incoming ON dataset_links(parent,child);
CREATE TABLE IF NOT EXISTS dataset_link_columns(
 link INTEGER NOT NULL REFERENCES dataset_links(id) ON DELETE CASCADE,
 ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 0 AND 2),
 child_column TEXT NOT NULL, parent_column TEXT NOT NULL,
 child_type TEXT NOT NULL, parent_type TEXT NOT NULL,
 PRIMARY KEY(link,ordinal), UNIQUE(link,child_column), UNIQUE(link,parent_column)
);
INSERT OR IGNORE INTO metadata(key,value) VALUES('modelSchema','1');
COMMIT;
