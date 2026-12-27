BEGIN IMMEDIATE;
-- Keep compact change IDs only. Fetch content under the same read transaction.
CREATE TABLE IF NOT EXISTS sync_log(
 seq INTEGER PRIMARY KEY AUTOINCREMENT,
 space INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
 family TEXT NOT NULL CHECK(family IN ('item','session')),
 entity INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sync_scope ON sync_log(space,seq);
CREATE INDEX IF NOT EXISTS calendar_events ON items(space,start) WHERE kind='event' AND archived=0;
CREATE INDEX IF NOT EXISTS calendar_deadlines ON items(space,due) WHERE archived=0 AND due IS NOT NULL;

CREATE TRIGGER IF NOT EXISTS sync_prune AFTER INSERT ON sync_log WHEN new.seq%128=0 BEGIN
 DELETE FROM sync_log WHERE seq<=new.seq-8192;
END;
CREATE TRIGGER IF NOT EXISTS sync_item_new AFTER INSERT ON items BEGIN
 INSERT INTO sync_log(space,family,entity) VALUES(new.space,'item',new.id);
END;
CREATE TRIGGER IF NOT EXISTS sync_item_edit AFTER UPDATE ON items BEGIN
 INSERT INTO sync_log(space,family,entity) VALUES(new.space,'item',new.id);
END;
CREATE TRIGGER IF NOT EXISTS sync_item_remove AFTER DELETE ON items BEGIN
 INSERT INTO sync_log(space,family,entity) VALUES(old.space,'item',old.id);
END;
CREATE TRIGGER IF NOT EXISTS sync_edge_add AFTER INSERT ON edges BEGIN
 INSERT INTO sync_log(space,family,entity) SELECT space,'item',id FROM items WHERE id=new.item;
END;
CREATE TRIGGER IF NOT EXISTS sync_edge_remove AFTER DELETE ON edges BEGIN
 INSERT INTO sync_log(space,family,entity) SELECT space,'item',id FROM items WHERE id=old.item;
END;
CREATE TRIGGER IF NOT EXISTS sync_session_new AFTER INSERT ON sessions BEGIN
 INSERT INTO sync_log(space,family,entity) VALUES(new.space,'session',new.id);
END;
CREATE TRIGGER IF NOT EXISTS sync_session_edit AFTER UPDATE ON sessions BEGIN
 INSERT INTO sync_log(space,family,entity) VALUES(new.space,'session',new.id);
END;
CREATE TRIGGER IF NOT EXISTS sync_session_remove AFTER DELETE ON sessions BEGIN
 INSERT INTO sync_log(space,family,entity) VALUES(old.space,'session',old.id);
END;
INSERT OR IGNORE INTO metadata(key,value) VALUES('syncSchema','1');
INSERT OR IGNORE INTO metadata(key,value) VALUES('syncStore',lower(hex(randomblob(16))));
COMMIT;
