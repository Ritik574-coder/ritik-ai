BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS render_presets(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, config TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS render_reviews(
 execution INTEGER PRIMARY KEY REFERENCES executions ON DELETE CASCADE,
 preset TEXT REFERENCES render_presets ON DELETE SET NULL,
 job TEXT REFERENCES renders
);
-- Never let a deleted identifier silently refer to a different future task.
CREATE TRIGGER IF NOT EXISTS remember_deleted_item AFTER DELETE ON items BEGIN
 INSERT INTO metadata(key,value) VALUES('deletedItem',old.id)
 ON CONFLICT(key) DO UPDATE SET value=max(CAST(value AS INTEGER),old.id);
END;
CREATE TRIGGER IF NOT EXISTS render_result AFTER UPDATE OF state ON renders
WHEN new.state IN ('Ready','Failed','Cancelled') BEGIN
 UPDATE executions SET status=CASE WHEN new.state='Ready' THEN 'Success' ELSE new.state END
 WHERE id=(SELECT execution FROM render_reviews WHERE job=new.id);
 INSERT OR IGNORE INTO notices(space,token,message,created)
 SELECT i.space,'render-failure-'||new.id,'Render failed · '||new.name,new.changed
 FROM render_reviews r JOIN executions e ON e.id=r.execution JOIN items i ON i.id=e.rule
 WHERE r.job=new.id AND new.state='Failed';
END;
PRAGMA user_version=3;
COMMIT;
