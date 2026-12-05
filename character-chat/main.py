"""Entry point:  python main.py"""
import sys

from PySide6.QtWidgets import QApplication

from config import Config
from data.character_repo import CharacterRepo
from data.conversation_repo import ConversationRepo
from data.database import Database
from data.message_repo import MessageRepo
from gui.main_window import MainWindow
from llm.ollama_client import OllamaClient
from services.character_service import CharacterService
from services.chat_service import ChatService


def main() -> int:
    config = Config()
    db = Database(config.db_path)
    characters = CharacterRepo(db.conn)
    conversations = ConversationRepo(db.conn)
    messages = MessageRepo(db.conn)
    client = OllamaClient(config)

    char_service = CharacterService(characters)
    chat_service = ChatService(config, characters, conversations, messages, client)

    app = QApplication(sys.argv)
    window = MainWindow(config, chat_service, char_service, client)
    window.show()
    code = app.exec()
    db.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
