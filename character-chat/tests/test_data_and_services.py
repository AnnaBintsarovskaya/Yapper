import pytest

from config import Config
from data.character_repo import CharacterRepo
from data.conversation_repo import ConversationRepo
from data.database import Database
from data.message_repo import MessageRepo
from services.character_service import CharacterService
from services.chat_service import ChatService
from services.context_manager import ContextManager
from services import prompt_builder


class FakeClient:
    """Stands in for Ollama so tests run without a model."""
    def __init__(self):
        self.last_messages = None

    def stream_chat(self, messages, cancel=None):
        self.last_messages = messages
        yield from ["Hel", "lo ", "there."]


@pytest.fixture
def env():
    db = Database(":memory:")
    config = Config()
    chars, convs, msgs = CharacterRepo(db.conn), ConversationRepo(db.conn), MessageRepo(db.conn)
    client = FakeClient()
    return {
        "db": db,
        "chars": chars,
        "convs": convs,
        "msgs": msgs,
        "client": client,
        "char_service": CharacterService(chars),
        "chat": ChatService(config, chars, convs, msgs, client),
    }


def make_char(env, name="Alex"):
    return env["char_service"].create_character(name, "A sarcastic mechanic.", "Took you long enough.")


def test_create_and_unique_name(env):
    make_char(env)
    with pytest.raises(ValueError):
        make_char(env, "alex")          # case-insensitive duplicate


def test_validation(env):
    with pytest.raises(ValueError):
        env["char_service"].create_character("  ", "desc", "hi")


def test_open_conversation_seeds_first_message_once(env):
    c = make_char(env)
    conv = env["chat"].open_conversation(c.id)
    again = env["chat"].open_conversation(c.id)
    assert conv.id == again.id
    history = env["chat"].get_history(conv.id)
    assert [(m.role, m.content) for m in history] == [("assistant", "Took you long enough.")]


def test_send_message_saves_both_sides_and_builds_prompt(env):
    c = make_char(env)
    conv = env["chat"].open_conversation(c.id)
    reply = "".join(env["chat"].send_message(conv.id, "Hi"))
    assert reply == "Hello there."
    sent = env["client"].last_messages
    assert sent[0]["role"] == "system" and "Alex" in sent[0]["content"]
    assert [m["role"] for m in sent[1:]] == ["assistant", "user"]
    assert [m.role for m in env["chat"].get_history(conv.id)] == ["assistant", "user", "assistant"]


def test_delete_message_and_clear(env):
    c = make_char(env)
    conv = env["chat"].open_conversation(c.id)
    list(env["chat"].send_message(conv.id, "Hi"))
    history = env["chat"].get_history(conv.id)
    env["chat"].delete_message(history[1].id)
    assert len(env["chat"].get_history(conv.id)) == 2
    env["chat"].clear_conversation(conv.id)
    assert [m.content for m in env["chat"].get_history(conv.id)] == ["Took you long enough."]


def test_delete_character_cascades(env):
    c = make_char(env)
    conv = env["chat"].open_conversation(c.id)
    env["char_service"].delete_character(c.id)
    assert env["convs"].get(conv.id) is None
    assert env["msgs"].list_for_conversation(conv.id) == []


def test_context_manager_trims_but_keeps_anchor_and_newest(env):
    c = make_char(env)
    conv = env["chat"].open_conversation(c.id)
    for i in range(30):
        env["msgs"].add(conv.id, "user" if i % 2 == 0 else "assistant", f"message {i} " + "x" * 200)
    history = env["msgs"].list_for_conversation(conv.id)
    cm = ContextManager(num_ctx=600, reply_reserve=100)
    kept = cm.trim("system prompt", history)
    assert kept[0].content == "Took you long enough."      # anchor kept
    assert kept[-1].id == history[-1].id                    # newest kept
    assert len(kept) < len(history)


def test_system_prompt_mentions_name_and_description(env):
    c = make_char(env)
    sp = prompt_builder.build_system_prompt(c, "Sam")
    assert "Alex" in sp and "sarcastic mechanic" in sp and "Sam" in sp
