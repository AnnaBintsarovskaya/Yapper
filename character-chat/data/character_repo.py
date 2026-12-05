import sqlite3
from dataclasses import dataclass


@dataclass
class Character:
    id: int
    name: str
    description: str
    first_message: str
    avatar_path: str | None
    created_at: str
    updated_at: str


def _to_character(row: sqlite3.Row) -> Character:
    return Character(**dict(row))


class CharacterRepo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def create(self, name: str, description: str, first_message: str) -> Character:
        """Raises sqlite3.IntegrityError if the name already exists (case-insensitive)."""
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO characters (name, description, first_message) VALUES (?, ?, ?)",
                (name, description, first_message),
            )
        return self.get(cur.lastrowid)

    def get(self, character_id: int) -> Character | None:
        row = self.conn.execute("SELECT * FROM characters WHERE id = ?", (character_id,)).fetchone()
        return _to_character(row) if row else None

    def get_by_name(self, name: str) -> Character | None:
        row = self.conn.execute("SELECT * FROM characters WHERE name = ?", (name,)).fetchone()
        return _to_character(row) if row else None

    def list_all(self) -> list[Character]:
        rows = self.conn.execute("SELECT * FROM characters ORDER BY name").fetchall()
        return [_to_character(r) for r in rows]

    def update(self, character_id: int, name: str, description: str, first_message: str) -> Character | None:
        with self.conn:
            self.conn.execute(
                """UPDATE characters
                   SET name = ?, description = ?, first_message = ?, updated_at = datetime('now')
                   WHERE id = ?""",
                (name, description, first_message, character_id),
            )
        return self.get(character_id)

    def delete(self, character_id: int) -> None:
        """Cascades to the character's conversations and messages."""
        with self.conn:
            self.conn.execute("DELETE FROM characters WHERE id = ?", (character_id,))
