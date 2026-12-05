import sqlite3
from dataclasses import dataclass


@dataclass
class Message:
    id: int
    conversation_id: int
    role: str          # "user" or "assistant" (the system prompt is never stored)
    content: str
    created_at: str


def _to_message(row: sqlite3.Row) -> Message:
    return Message(**dict(row))


class MessageRepo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def add(self, conversation_id: int, role: str, content: str) -> Message:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
                (conversation_id, role, content),
            )
        return self.get(cur.lastrowid)

    def get(self, message_id: int) -> Message | None:
        row = self.conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        return _to_message(row) if row else None

    def list_for_conversation(self, conversation_id: int) -> list[Message]:
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC", (conversation_id,)
        ).fetchall()
        return [_to_message(r) for r in rows]

    def delete(self, message_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM messages WHERE id = ?", (message_id,))

    def clear_conversation(self, conversation_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
