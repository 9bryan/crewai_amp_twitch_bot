import sqlite3
import os
from uuid import uuid4
from datetime import datetime, timezone


DB_PATH = os.environ.get("SQL_FILE", "messages.db")


def init_db():
    """Create the messages table if it doesn't exist."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                message_id TEXT PRIMARY KEY,
                channel    TEXT NOT NULL,
                author     TEXT NOT NULL,
                content    TEXT NOT NULL,
                timestamp  TEXT NOT NULL
            )
            """
        )
        conn.commit()


def store_message(channel: str, author: str, content: str) -> str:
    """Store a chat message and return its id."""
    msg_id = str(uuid4())
    ts = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO messages (message_id, channel, author, content, timestamp) "
            "VALUES (?, ?, ?, ?, ?)",
            (msg_id, channel, author, content, ts),
        )
        conn.commit()
    return msg_id


def get_recent_messages(limit: int = 10) -> list[dict]:
    """Return the most recent *limit* messages, oldest first."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT author, content, timestamp FROM messages "
            "ORDER BY rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
    # reverse so oldest is first
    return [dict(r) for r in reversed(rows)]
