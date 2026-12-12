"""Clean-room local SQLite + FTS5 Context Store for Public SACI (ACI v4.0)."""
from __future__ import annotations

import os
import sqlite3
import time
from typing import Any, Dict, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,            -- 'doc' | 'note' | 'transcript' | 'message' | 'comment' | 'event'
  source TEXT NOT NULL,
  title TEXT,
  author TEXT,
  ts TEXT,
  body TEXT,
  metadata_json TEXT,
  ingested_at INTEGER NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
  title, author, body, content='items', content_rowid='rowid'
);
CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
  INSERT INTO items_fts(rowid, title, author, body) VALUES (new.rowid, new.title, new.author, new.body);
END;
CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
  INSERT INTO items_fts(items_fts, rowid, title, author, body) VALUES ('delete', old.rowid, old.title, old.author, old.body);
  INSERT INTO items_fts(rowid, title, author, body) VALUES (new.rowid, new.title, new.author, new.body);
END;
CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
  INSERT INTO items_fts(items_fts, rowid, title, author, body) VALUES ('delete', old.rowid, old.title, old.author, old.body);
END;
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


class LocalContextStore:
    def __init__(self, vault_dir: str) -> None:
        self.vault_dir = os.path.expanduser(vault_dir)
        os.makedirs(self.vault_dir, mode=0o700, exist_ok=True)
        os.chmod(self.vault_dir, 0o700)
        self.db_path = os.path.join(self.vault_dir, "saci.db")

    def connect(self, read_only: bool = False) -> sqlite3.Connection:
        if read_only:
            conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, timeout=5.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only = ON")
            return conn
        prev_umask = os.umask(0o077)
        try:
            conn = sqlite3.connect(self.db_path, timeout=10.0)
        finally:
            os.umask(prev_umask)
        os.chmod(self.db_path, 0o600)
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        conn.commit()
        return conn

    def upsert_item(
        self,
        conn: sqlite3.Connection,
        item_id: str,
        kind: str,
        source: str,
        title: str,
        author: str,
        ts: str,
        body: str,
        metadata_json: str = "{}",
    ) -> bool:
        now = int(time.time())
        existing = conn.execute("SELECT ts, body FROM items WHERE id=?", (item_id,)).fetchone()
        if existing and existing["ts"] == ts and existing["body"] == body:
            return False
        if existing:
            conn.execute(
                "UPDATE items SET kind=?, source=?, title=?, author=?, ts=?, body=?, metadata_json=?, ingested_at=? WHERE id=?",
                (kind, source, title, author, ts, body, metadata_json, now, item_id),
            )
            return True
        conn.execute(
            "INSERT INTO items(id, kind, source, title, author, ts, body, metadata_json, ingested_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (item_id, kind, source, title, author, ts, body, metadata_json, now),
        )
        return True

    def delete_item(self, conn: sqlite3.Connection, item_id: str) -> bool:
        """Delete an item from `items` (and via `items_ad` trigger from `items_fts`)."""
        cur = conn.execute("DELETE FROM items WHERE id=?", (item_id,))
        return cur.rowcount > 0
