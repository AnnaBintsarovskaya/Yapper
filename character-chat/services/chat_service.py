"""Orchestrates a chat turn: DB <-> prompt building <-> model.

The turn is split into three steps so the GUI can run the slow middle step on a worker thread
while all database work stays on the main thread:

    messages = chat.prepare_turn(conv_id, text)      # main thread: saves user msg, builds prompt
    for token in chat.stream_reply(messages): ...    # worker thread: no DB access
    chat.finish_turn(conv_id, full_reply)            # main thread: saves assistant msg

For scripts and the CLI, `send_message()` runs all three in one generator.
"""
import threading
from typing import Iterator

from config import Config
from data.character_repo import CharacterRepo
from data.conversation_repo import Conversation, ConversationRepo
from data.message_repo import Message, MessageRepo
from llm.ollama_client import OllamaClient
from services import prompt_builder
from services.context_manager import ContextManager


class ChatService:
    def __init__(
        self,
        config: Config,
        characters: CharacterRepo,
        conversations: ConversationRepo,
        messages: MessageRepo,
        client: OllamaClient,
    ):
        self.config = config
        self.characters = characters
        self.conversations = conversations
        self.messages = messages
        self.client = client
        self.context = ContextManager(config.num_ctx, config.max_reply_tokens)

    # ---- conversations ------------------------------------------------
    def open_conversation(self, character_id: int) -> Conversation:
        """Called when the user selects a character. Creates the conversation (seeded with
        the character's first message) the first time, otherwise returns the existing one."""
        conv = self.conversations.get_latest_for_character(character_id)
        if conv is None:
            conv = self.conversations.create(character_id)
            self._seed_first_message(conv)
        return conv

    def clear_conversation(self, conversation_id: int) -> None:
        conv = self.conversations.get(conversation_id)
        self.messages.clear_conversation(conversation_id)
        self._seed_first_message(conv)

    def _seed_first_message(self, conv: Conversation) -> None:
        character = self.characters.get(conv.character_id)
        self.messages.add(conv.id, "assistant", character.first_message)

    # ---- messages -----------------------------------------------------
    def get_history(self, conversation_id: int) -> list[Message]:
        return self.messages.list_for_conversation(conversation_id)

    def delete_message(self, message_id: int) -> None:
        self.messages.delete(message_id)

    # ---- the three-step turn ------------------------------------------
    def prepare_turn(self, conversation_id: int, user_text: str) -> list[dict]:
        user_text = user_text.strip()
        if not user_text:
            raise ValueError("Message is empty.")
        self.messages.add(conversation_id, "user", user_text)
        return self.build_prompt(conversation_id)

    def build_prompt(self, conversation_id: int) -> list[dict]:
        """Build the model input from what is currently saved (also used for 'regenerate')."""
        conv = self.conversations.get(conversation_id)
        character = self.characters.get(conv.character_id)
        system_prompt = prompt_builder.build_system_prompt(character, self.config.user_name)
        history = self.context.trim(system_prompt, self.messages.list_for_conversation(conversation_id))
        return prompt_builder.build_messages(system_prompt, history)

    def stream_reply(self, messages: list[dict], cancel: threading.Event | None = None) -> Iterator[str]:
        return self.client.stream_chat(messages, cancel)

    def finish_turn(self, conversation_id: int, reply_text: str) -> Message | None:
        reply_text = reply_text.strip()
        if not reply_text:
            return None
        msg = self.messages.add(conversation_id, "assistant", reply_text)
        self.conversations.touch(conversation_id)
        return msg

    # ---- convenience for CLI / scripts ---------------------------------
    def send_message(self, conversation_id: int, user_text: str) -> Iterator[str]:
        messages = self.prepare_turn(conversation_id, user_text)
        parts: list[str] = []
        for token in self.stream_reply(messages):
            parts.append(token)
            yield token
        self.finish_turn(conversation_id, "".join(parts))
