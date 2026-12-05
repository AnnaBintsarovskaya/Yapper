import sqlite3

from data.character_repo import Character, CharacterRepo


class CharacterService:
    def __init__(self, characters: CharacterRepo):
        self.characters = characters

    @staticmethod
    def _validate(name: str, description: str, first_message: str) -> tuple[str, str, str]:
        name, description, first_message = name.strip(), description.strip(), first_message.strip()
        if not name:
            raise ValueError("Name is required.")
        if len(name) > 60:
            raise ValueError("Name must be 60 characters or fewer.")
        if not description:
            raise ValueError("Description is required.")
        if not first_message:
            raise ValueError("First message is required.")
        return name, description, first_message

    def create_character(self, name: str, description: str, first_message: str) -> Character:
        name, description, first_message = self._validate(name, description, first_message)
        try:
            return self.characters.create(name, description, first_message)
        except sqlite3.IntegrityError:
            raise ValueError(f"A character named '{name}' already exists.")

    def update_character(self, character_id: int, name: str, description: str, first_message: str) -> Character:
        name, description, first_message = self._validate(name, description, first_message)
        try:
            return self.characters.update(character_id, name, description, first_message)
        except sqlite3.IntegrityError:
            raise ValueError(f"A character named '{name}' already exists.")

    def list_characters(self) -> list[Character]:
        return self.characters.list_all()

    def delete_character(self, character_id: int) -> None:
        self.characters.delete(character_id)
