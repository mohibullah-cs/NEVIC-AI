"""Custom tool: personal notes that persist across chats (stored in SQLite)."""
from datetime import datetime

from ..config import load_settings
from ..memory import connect
from .registry import ToolError, registry


def _db():
    return connect(load_settings().data_dir / "notes.db")


def _ensure(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                 "text TEXT NOT NULL, created_at TEXT NOT NULL)")


@registry.tool("Save a note or reminder text for the user.",
               {"text": {"type": "string", "description": "The note to remember"}}, ["text"])
def save_note(text: str):
    text = text.strip()
    if not text or len(text) > 1000:
        raise ToolError("A note must be 1 to 1000 characters.")
    with _db() as conn:
        _ensure(conn)
        cur = conn.execute("INSERT INTO notes (text, created_at) VALUES (?, ?)",
                           (text, datetime.now().isoformat(timespec="minutes")))
    return {"saved": True, "id": cur.lastrowid, "text": text}


@registry.tool("List the user's saved notes, optionally filtered by a keyword.",
               {"keyword": {"type": "string"}})
def list_notes(keyword: str = ""):
    with _db() as conn:
        _ensure(conn)
        rows = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
    notes = [dict(r) for r in rows if keyword.lower() in r["text"].lower()]
    return {"count": len(notes), "notes": notes[:20]}


@registry.tool("Delete one saved note by its id. Only when the user asks.",
               {"note_id": {"type": "integer"}}, ["note_id"])
def delete_note(note_id: int):
    with _db() as conn:
        _ensure(conn)
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    if not cur.rowcount:
        raise ToolError(f"No note with id {note_id}.")
    return {"deleted": True, "id": note_id}
