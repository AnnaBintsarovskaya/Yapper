"""Background thread that streams a reply from the model.

RULE: this thread never touches the database. It only calls the LLM and reports back
through signals, which Qt delivers on the main thread.
"""
import threading

from PySide6.QtCore import QThread, Signal

from llm.ollama_client import OllamaError


class ReplyWorker(QThread):
    token = Signal(str)        # a few new characters of the reply
    completed = Signal(str)    # full reply text (also emitted with partial text if cancelled)
    failed = Signal(str)       # error message for the user

    def __init__(self, chat_service, messages: list[dict], parent=None):
        super().__init__(parent)
        self._chat = chat_service
        self._messages = messages
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        parts: list[str] = []
        try:
            for piece in self._chat.stream_reply(self._messages, self._cancel):
                parts.append(piece)
                self.token.emit(piece)
        except OllamaError as e:
            self.failed.emit(str(e))
            return
        except Exception as e:                       # never let a worker die silently
            self.failed.emit(f"Unexpected error: {e}")
            return
        self.completed.emit("".join(parts))
