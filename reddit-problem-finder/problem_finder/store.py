"""SQLite storage.

What is kept long-term: Reddit ID, link, subreddit, timestamp, keyword hits and
Claude's extracted labels (summary, a short quote, scores). Full post text is
held only in `pending_text` until the item is classified, then deleted.
Usernames are never stored.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    subreddit TEXT NOT NULL,
    sub_group TEXT NOT NULL,
    permalink TEXT NOT NULL,
    created_utc REAL NOT NULL,
    first_seen REAL NOT NULL,
    prefilter_hits TEXT NOT NULL,          -- JSON {category: [terms]}
    status TEXT NOT NULL                   -- pending | classified | refused | error
);
CREATE TABLE IF NOT EXISTS pending_text (
    id TEXT PRIMARY KEY REFERENCES items(id),
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS classifications (
    item_id TEXT PRIMARY KEY REFERENCES items(id),
    model TEXT NOT NULL,
    classified_at REAL NOT NULL,
    is_problem INTEGER NOT NULL,
    categories TEXT NOT NULL,              -- JSON list
    chain INTEGER NOT NULL,
    fit_score INTEGER NOT NULL,
    fit_signals TEXT NOT NULL,             -- JSON list
    region TEXT NOT NULL,
    region_evidence TEXT NOT NULL,
    poster_role TEXT NOT NULL,
    trigger TEXT NOT NULL,
    summary TEXT NOT NULL,
    quote TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_created ON items(created_utc);
CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
"""


class Store:
    def __init__(self, path: str | Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def known_ids(self) -> set[str]:
        return {r[0] for r in self.db.execute("SELECT id FROM items")}

    def add_pending(self, item, sub_group: str, hits: dict) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO items VALUES (?,?,?,?,?,?,?,?, 'pending')",
                (item.id, item.kind, item.subreddit, sub_group, item.permalink,
                 item.created_utc, time.time(), json.dumps(hits)),
            )
            self.db.execute("INSERT OR REPLACE INTO pending_text VALUES (?,?)", (item.id, item.text))

    def pending(self, limit: int) -> list[sqlite3.Row]:
        return list(self.db.execute(
            """SELECT i.id, i.kind, i.subreddit, i.prefilter_hits, p.text
               FROM items i JOIN pending_text p ON p.id = i.id
               WHERE i.status IN ('pending', 'error') ORDER BY i.created_utc LIMIT ?""",
            (limit,),
        ))

    def save_result(self, item_id: str, model: str, result: dict | None, status: str) -> None:
        with self.db:
            if result is not None:
                self.db.execute(
                    "INSERT OR REPLACE INTO classifications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (item_id, model, time.time(), int(result["is_problem"]),
                     json.dumps(result["categories"]), int(result["chain"]),
                     int(result["fit_score"]), json.dumps(result["fit_signals"]),
                     result["region"], result["region_evidence"], result["poster_role"],
                     result["trigger"], result["summary"], result["quote"]),
                )
            self.db.execute("UPDATE items SET status=? WHERE id=?", (status, item_id))
            if status in ("classified", "refused"):
                self.db.execute("DELETE FROM pending_text WHERE id=?", (item_id,))

    def classified_between(self, start: float, end: float) -> list[dict]:
        rows = self.db.execute(
            """SELECT i.id, i.kind, i.subreddit, i.sub_group, i.permalink, i.created_utc,
                      c.* FROM items i JOIN classifications c ON c.item_id = i.id
               WHERE i.created_utc >= ? AND i.created_utc < ?""",
            (start, end),
        )
        out = []
        for r in rows:
            d = dict(r)
            for k in ("categories", "fit_signals"):
                d[k] = json.loads(d[k])
            d["is_problem"] = bool(d["is_problem"])
            d["chain"] = bool(d["chain"])
            out.append(d)
        return out

    def counts(self) -> dict[str, int]:
        return {r[0]: r[1] for r in self.db.execute("SELECT status, COUNT(*) FROM items GROUP BY status")}

    def purge_ids(self, ids: Iterable[str]) -> int:
        """Remove everything stored about the given Reddit IDs (e.g. deleted by their author)."""
        ids = list(ids)
        with self.db:
            for table, col in (("classifications", "item_id"), ("pending_text", "id"), ("items", "id")):
                self.db.executemany(f"DELETE FROM {table} WHERE {col}=?", [(i,) for i in ids])
        return len(ids)
