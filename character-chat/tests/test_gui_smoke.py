"""Headless GUI smoke test (no Ollama needed). Run with: python -m pytest tests/test_gui_smoke.py"""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from config import Config
from data.character_repo import CharacterRepo
from data.conversation_repo import ConversationRepo
from data.database import Database
from data.message_repo import MessageRepo
from gui.main_window import MainWindow
from llm.ollama_client import OllamaError
from services.character_service import CharacterService
from services.chat_service import ChatService


class FakeClient:
    def __init__(self):
        self.fail = False
        self.delay = 0.01

    def has_model(self):
        return True

    def stream_chat(self, messages, cancel=None):
        if self.fail:
            raise OllamaError("boom")
        for piece in ["*grins* ", "Well, ", "hello ", "there!"]:
            if cancel is not None and cancel.is_set():
                return
            time.sleep(self.delay)
            yield piece


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    db = Database(":memory:")
    chars, convs, msgs = CharacterRepo(db.conn), ConversationRepo(db.conn), MessageRepo(db.conn)
    client = FakeClient()
    cfg = Config()
    win = MainWindow(cfg, ChatService(cfg, chars, convs, msgs, client), CharacterService(chars), client)
    win.resize(900, 650)
    win.show()
    win.client_fake = client
    return win


def wait_idle(win, timeout=3000):
    waited = 0
    while win.generating and waited < timeout:
        QTest.qWait(20)
        waited += 20
    QTest.qWait(30)


def add_char(win, name="Alex"):
    c = win.char_service.create_character(name, "A sarcastic mechanic.", "*wipes hands* Took you long enough.")
    win.refresh_characters(select_id=c.id)
    return c


def test_empty_state_disables_input(window):
    assert not window.input.isEnabled()


def test_chat_roundtrip_and_persistence(window):
    add_char(window)
    assert [b.role for b in window.chat_view._bubbles] == ["assistant"]
    window.input.setPlainText("Hi there")
    window.on_send_clicked()
    wait_idle(window)
    roles = [b.role for b in window.chat_view._bubbles]
    assert roles == ["assistant", "user", "assistant"]
    assert window.chat_view._bubbles[-1].text.strip().endswith("there!")
    saved = window.chat.get_history(window.current_conv.id)
    assert len(saved) == 3 and all(b.message_id for b in window.chat_view._bubbles)


def test_switching_characters_keeps_separate_histories(window):
    a = add_char(window, "Alex")
    window.input.setPlainText("Hi")
    window.on_send_clicked()
    wait_idle(window)
    b = add_char(window, "Bea")
    assert len(window.chat_view._bubbles) == 1
    window.refresh_characters(select_id=a.id)
    assert len(window.chat_view._bubbles) == 3


def test_delete_message_and_regenerate(window):
    add_char(window)
    window.input.setPlainText("Hi")
    window.on_send_clicked()
    wait_idle(window)
    user_bubble = window.chat_view._bubbles[1]
    window.on_delete_message(user_bubble.message_id)
    assert [b.role for b in window.chat_view._bubbles] == ["assistant", "assistant"]
    # rebuild a normal user/assistant pair, then regenerate the reply
    window.input.setPlainText("Again")
    window.on_send_clicked()
    wait_idle(window)
    old_id = window.chat_view._bubbles[-1].message_id
    window.on_regenerate_last()
    wait_idle(window)
    assert window.chat_view._bubbles[-1].message_id != old_id
    assert len(window.chat.get_history(window.current_conv.id)) == 4


def test_failure_keeps_user_message_and_shows_banner(window):
    add_char(window)
    window.client_fake.fail = True
    window.input.setPlainText("Hi")
    window.on_send_clicked()
    wait_idle(window)
    assert not window.banner.isHidden()
    assert [b.role for b in window.chat_view._bubbles] == ["assistant", "user"]
    window.client_fake.fail = False
    window.on_regenerate_last()                    # retry
    wait_idle(window)
    assert [b.role for b in window.chat_view._bubbles] == ["assistant", "user", "assistant"]


def test_stop_button_cancels(window):
    add_char(window)
    window.client_fake.delay = 0.2
    window.input.setPlainText("Hi")
    window.on_send_clicked()
    QTest.qWait(250)
    assert window.generating and window.send_button.text() == "Stop"
    window.on_send_clicked()                       # Stop
    wait_idle(window)
    assert not window.generating
