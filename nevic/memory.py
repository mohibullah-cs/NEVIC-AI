"""SQLite storage for conversations, plus trimming history to fit the model."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, title TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL, content TEXT NOT NULL,
    tools TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL);
"""


@contextmanager
def connect(db_path: Path):
    """Open, commit and always close (Windows locks files left open)."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConversationStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        with connect(db_path) as conn:
            conn.executescript(SCHEMA)

    def list(self) -> list[dict]:
        with connect(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM conversations ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]

    def exists(self, conversation_id: str) -> bool:
        with connect(self.db_path) as conn:
            return conn.execute("SELECT 1 FROM conversations WHERE id = ?",
                                (conversation_id,)).fetchone() is not None

    def messages(self, conversation_id: str) -> list[dict]:
        with connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT role, content, tools, created_at FROM messages "
                "WHERE conversation_id = ? ORDER BY id", (conversation_id,)).fetchall()
        return [{**dict(r), "tools": json.loads(r["tools"])} for r in rows]

    def save_turn(self, conversation_id: str | None, user_text: str,
                  reply: str, tools: list[dict]) -> str:
        """Store one user message and its reply; create the conversation if needed."""
        now = _now()
        with connect(self.db_path) as conn:
            if conversation_id is None:
                conversation_id = uuid.uuid4().hex
            title = " ".join(user_text.split())[:60] or "New chat"
            conn.execute("INSERT OR IGNORE INTO conversations VALUES (?, ?, ?, ?)",
                         (conversation_id, title, now, now))
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?",
                         (now, conversation_id))
            conn.executemany(
                "INSERT INTO messages (conversation_id, role, content, tools, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                [(conversation_id, "user", user_text, "[]", now),
                 (conversation_id, "assistant", reply, json.dumps(tools), now)])
        return conversation_id

    def rename(self, conversation_id: str, title: str) -> bool:
        with connect(self.db_path) as conn:
            cur = conn.execute("UPDATE conversations SET title = ? WHERE id = ?",
                               (title[:80], conversation_id))
        return cur.rowcount > 0

    def delete(self, conversation_id: str) -> bool:
        with connect(self.db_path) as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        return cur.rowcount > 0


def build_history(messages: list[dict], max_chars: int) -> list[dict]:
    """Return the newest whole turns that fit within max_chars, oldest first.

    Tool results from earlier turns are summarised into the assistant message so
    that follow-up questions ("open the second link") still have context.
    """
    turns: list[list[dict]] = []
    for message in messages:
        content = message["content"]
        if message["role"] == "assistant" and message.get("tools"):
            notes = "; ".join(f"{t['name']} -> {t.get('result', '')[:300]}"
                              for t in message["tools"])
            content = f"{content}\n\n[Earlier tool data: {notes[:1200]}]"
        if message["role"] == "user" or not turns:
            turns.append([])
        turns[-1].append({"role": message["role"], "content": content})

    kept: list[list[dict]] = []
    used = 0
    for turn in reversed(turns):
        size = sum(len(m["content"]) for m in turn)
        if used + size > max_chars:
            if not kept:  # always keep something of the latest turn
                kept.append([{**m, "content": m["content"][: max_chars // 2]} for m in turn])
            break
        kept.append(turn)
        used += size
    return [m for turn in reversed(kept) for m in turn]
