BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS chats(
 id TEXT PRIMARY KEY, space INTEGER NOT NULL REFERENCES spaces ON DELETE CASCADE,
 title TEXT NOT NULL, rev INTEGER NOT NULL, changed REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_recent ON chats(space,changed DESC,id);
CREATE TABLE IF NOT EXISTS chat_turns(
 id INTEGER PRIMARY KEY, chat TEXT NOT NULL REFERENCES chats ON DELETE CASCADE,
 request TEXT UNIQUE NOT NULL, created REAL NOT NULL, provider TEXT NOT NULL,
 model TEXT NOT NULL, mode TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL,
 sources TEXT NOT NULL, tokens INTEGER
);
CREATE INDEX IF NOT EXISTS chat_timeline ON chat_turns(chat,id DESC);
-- Retain only request receipts after conversation deletion, never the text.
CREATE TABLE IF NOT EXISTS chat_receipts(
 request TEXT PRIMARY KEY, space INTEGER NOT NULL REFERENCES spaces ON DELETE CASCADE,
 chat TEXT NOT NULL, started REAL NOT NULL, status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_pending ON chat_receipts(chat,status,started);
INSERT OR IGNORE INTO metadata(key,value) VALUES('chatSchema','1');
COMMIT;
