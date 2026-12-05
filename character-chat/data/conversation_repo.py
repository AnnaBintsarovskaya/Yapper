import sqlite3
from dataclasses import dataclass


@dataclass
class Conversation:
    id: int
    character_id: int
    title: str | None
    created_at: str
    updated_at: str


def _to_conversation(row: sqlite3.Row) -> Conversation:
    return Conversation(**dict(row))


class ConversationRepo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def create(self, character_id: int, title: str | None = None) -> Conversation:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO conversations (character_id, title) VALUES (?, ?)",
                (character_id, title),
            )
        return self.get(cur.lastrowid)

    def get(self, conversation_id: int) -> Conversation | None:
        row = self.conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return _to_conversation(row) if row else None

    def get_latest_for_character(self, character_id: int) -> Conversation | None:
        row = self.conn.execute(
            "SELECT * FROM conversations WHERE character_id = ? ORDER BY id DESC LIMIT 1",
            (character_id,),
        ).fetchone()
        return _to_conversation(row) if row else None

    def list_for_character(self, character_id: int) -> list[Conversation]:
        rows = self.conn.execute(
            "SELECT * FROM conversations WHERE character_id = ? ORDER BY id DESC", (character_id,)
        ).fetchall()
        return [_to_conversation(r) for r in rows]

    def touch(self, conversation_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE conversations SET updated_at = datetime('now') WHERE id = ?", (conversation_id,)
            )
