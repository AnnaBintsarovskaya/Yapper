"""Turns a Character + chat history into the message list sent to the model."""
from data.character_repo import Character
from data.message_repo import Message

SYSTEM_TEMPLATE = """You are {name}. Stay in character at all times and never mention being an AI.

# Character description
{description}

# Rules
- Respond as {name} would, matching their voice, vocabulary, and attitude.
- Write in first person. Describe actions in *asterisks* only if it fits the character.
- Never speak or act for {user_name}.
- Keep replies concise unless the scene calls for more."""


def build_system_prompt(character: Character, user_name: str) -> str:
    return SYSTEM_TEMPLATE.format(
        name=character.name,
        description=character.description.strip(),
        user_name=user_name,
    )


def build_messages(system_prompt: str, history: list[Message]) -> list[dict]:
    """[system] + history, in the {"role", "content"} shape Ollama expects."""
    messages = [{"role": "system", "content": system_prompt}]
    messages += [{"role": m.role, "content": m.content} for m in history]
    return messages
