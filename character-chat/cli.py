"""Milestone 1: chat with your characters from the terminal (no GUI yet).

Run:  python cli.py
"""
from config import Config
from data.character_repo import CharacterRepo
from data.conversation_repo import ConversationRepo
from data.database import Database
from data.message_repo import MessageRepo
from llm.ollama_client import OllamaClient, OllamaError
from services.character_service import CharacterService
from services.chat_service import ChatService

HELP = """Commands:
  /chars          list characters
  /new            create a character
  /use <name>     switch to a character
  /history        show messages with their ids
  /del <id>       delete a message
  /clear          reset the current conversation
  /help, /quit"""


def main() -> None:
    config = Config()
    db = Database(config.db_path)
    characters = CharacterRepo(db.conn)
    conversations = ConversationRepo(db.conn)
    messages = MessageRepo(db.conn)
    client = OllamaClient(config)
    char_service = CharacterService(characters)
    chat = ChatService(config, characters, conversations, messages, client)

    # Startup health check
    try:
        if not client.has_model():
            print(f"Model '{config.model_name}' not found. Run: ollama pull {config.model_name}")
            return
    except OllamaError as e:
        print(e)
        return

    current = None   # (Character, Conversation)

    def select(name: str) -> None:
        nonlocal current
        char = characters.get_by_name(name)
        if char is None:
            print(f"No character named '{name}'. Try /chars or /new.")
            return
        current = (char, chat.open_conversation(char.id))
        print(f"\n--- Now talking to {char.name} ---")
        for m in chat.get_history(current[1].id):
            who = char.name if m.role == "assistant" else "You"
            print(f"{who}: {m.content}")

    print(HELP)
    while True:
        prompt = f"\n[{current[0].name if current else 'no character'}] > "
        try:
            text = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue

        if text.startswith("/"):
            cmd, _, arg = text.partition(" ")
            if cmd == "/quit":
                break
            elif cmd == "/help":
                print(HELP)
            elif cmd == "/chars":
                for c in char_service.list_characters():
                    print(f"  - {c.name}")
            elif cmd == "/new":
                try:
                    c = char_service.create_character(
                        input("Name: "), input("Description: "), input("First message: ")
                    )
                    select(c.name)
                except ValueError as e:
                    print(f"Could not create character: {e}")
            elif cmd == "/use":
                select(arg.strip())
            elif cmd == "/history" and current:
                for m in chat.get_history(current[1].id):
                    print(f"  [{m.id}] {m.role}: {m.content}")
            elif cmd == "/del" and current and arg.strip().isdigit():
                chat.delete_message(int(arg))
            elif cmd == "/clear" and current:
                chat.clear_conversation(current[1].id)
                select(current[0].name)
            else:
                print("Unknown command or no character selected. /help for commands.")
            continue

        if current is None:
            print("Pick a character first: /new or /use <name>")
            continue

        print(f"{current[0].name}: ", end="", flush=True)
        try:
            for token in chat.send_message(current[1].id, text):
                print(token, end="", flush=True)
            print()
        except OllamaError as e:
            print(f"\n[error] {e}")


if __name__ == "__main__":
    main()
