"""Main window: wires the GUI to ChatService / CharacterService."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
    QSplitter, QToolButton, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Signal

from gui.character_panel import CharacterPanel
from gui.chat_view import ChatView
from gui.new_character_dialog import CharacterDialog
from gui.workers import ReplyWorker
from llm.ollama_client import OllamaError


class InputBox(QPlainTextEdit):
    """Enter sends, Shift+Enter inserts a newline."""
    submitted = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, config, chat_service, character_service, client):
        super().__init__()
        self.config = config
        self.chat = chat_service
        self.char_service = character_service
        self.client = client

        self.current_character = None
        self.current_conv = None
        self.worker: ReplyWorker | None = None
        self.stream_bubble = None

        self.setWindowTitle("Character Chat")
        self.resize(1000, 700)
        self._build_ui()
        self._check_server()
        self.refresh_characters()

    # ================================================================ UI
    def _build_ui(self) -> None:
        # --- sidebar
        self.panel = CharacterPanel()
        self.panel.setMinimumWidth(200)
        self.panel.setMaximumWidth(300)
        self.panel.character_selected.connect(self.on_character_selected)
        self.panel.new_requested.connect(self.on_new_character)

        # --- header
        self.title_label = QLabel("No character selected")
        self.title_label.setStyleSheet("font-size: 16px; font-weight: bold;")

        self.menu_button = QToolButton()
        self.menu_button.setText("⋮")
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.menu_button)
        self.act_regen = menu.addAction("Regenerate last reply", self.on_regenerate_last)
        menu.addSeparator()
        self.act_edit = menu.addAction("Edit character...", self.on_edit_character)
        self.act_clear = menu.addAction("Clear conversation", self.on_clear_conversation)
        self.act_delete = menu.addAction("Delete character", self.on_delete_character)
        self.menu_button.setMenu(menu)

        header = QHBoxLayout()
        header.addWidget(self.title_label, 1)
        header.addWidget(self.menu_button)

        # --- banner for server problems
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet("background: #fdecea; color: #8a1c13; padding: 8px; border-radius: 6px;")
        self.banner.hide()

        # --- chat + input
        self.chat_view = ChatView()
        self.chat_view.delete_requested.connect(self.on_delete_message)
        self.chat_view.regenerate_requested.connect(lambda _id: self.on_regenerate_last())

        self.input = InputBox()
        self.input.setPlaceholderText("Type a message...  (Enter to send, Shift+Enter for a new line)")
        self.input.setFixedHeight(72)
        self.input.submitted.connect(self.on_send_clicked)

        self.send_button = QPushButton("Send")
        self.send_button.setFixedHeight(72)
        self.send_button.setMinimumWidth(80)
        self.send_button.clicked.connect(self.on_send_clicked)

        input_row = QHBoxLayout()
        input_row.addWidget(self.input, 1)
        input_row.addWidget(self.send_button)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: gray; font-size: 11px;")

        right = QVBoxLayout()
        right.setContentsMargins(10, 10, 10, 10)
        right.addLayout(header)
        right.addWidget(self.banner)
        right.addWidget(self.chat_view, 1)
        right.addLayout(input_row)
        right.addWidget(self.status_label)
        right_widget = QWidget()
        right_widget.setLayout(right)

        splitter = QSplitter()
        splitter.addWidget(self.panel)
        splitter.addWidget(right_widget)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([240, 760])
        self.setCentralWidget(splitter)

    # ======================================================= state helpers
    @property
    def generating(self) -> bool:
        return self.worker is not None

    def _update_controls(self) -> None:
        has_char = self.current_character is not None
        busy = self.generating
        self.input.setEnabled(has_char and not busy)
        self.send_button.setEnabled(has_char)
        self.send_button.setText("Stop" if busy else "Send")
        self.panel.setEnabled(not busy)
        self.menu_button.setEnabled(has_char and not busy)
        self.chat_view.interactive = not busy
        if busy:
            self.status_label.setText("Generating...")
        elif has_char:
            self.status_label.setText("")
        if not busy and has_char:
            self.input.setFocus()

    def _check_server(self) -> None:
        try:
            if not self.client.has_model():
                self._show_banner(
                    f"The model '{self.config.model_name}' isn't installed. "
                    f"Open a terminal and run:  ollama pull {self.config.model_name}"
                )
                return
        except OllamaError as e:
            self._show_banner(str(e))
            return
        self.banner.hide()

    def _show_banner(self, text: str) -> None:
        self.banner.setText(text)
        self.banner.show()

    # ======================================================== characters
    def refresh_characters(self, select_id: int | None = None) -> None:
        characters = self.char_service.list_characters()
        self.panel.set_characters(characters, select_id)
        if characters:
            self.on_character_selected(self.panel.current_id())
        else:
            self.current_character = None
            self.current_conv = None
            self.chat_view.clear()
            self.title_label.setText("No characters yet")
            self.status_label.setText("Click \"+ New Character\" to get started.")
            self._update_controls()

    def on_character_selected(self, character_id: int) -> None:
        character = self.char_service.characters.get(character_id)
        if character is None:
            return
        self.current_character = character
        self.current_conv = self.chat.open_conversation(character.id)
        self.title_label.setText(character.name)
        self.reload_history()
        self._update_controls()

    def on_new_character(self) -> None:
        dialog = CharacterDialog(self)
        while dialog.exec():
            try:
                character = self.char_service.create_character(*dialog.values())
            except ValueError as e:
                QMessageBox.warning(self, "Can't create character", str(e))
                continue
            self.refresh_characters(select_id=character.id)
            return

    def on_edit_character(self) -> None:
        c = self.current_character
        if c is None:
            return
        dialog = CharacterDialog(
            self, name=c.name, description=c.description, first_message=c.first_message, editing=True
        )
        while dialog.exec():
            try:
                self.char_service.update_character(c.id, *dialog.values())
            except ValueError as e:
                QMessageBox.warning(self, "Can't save character", str(e))
                continue
            QMessageBox.information(
                self, "Saved",
                "Description changes apply to new replies right away.\n"
                "The first message only affects new or cleared conversations.",
            )
            self.refresh_characters(select_id=c.id)
            return

    def on_delete_character(self) -> None:
        c = self.current_character
        if c is None:
            return
        answer = QMessageBox.question(
            self, "Delete character",
            f"Delete {c.name} and the entire conversation history? This can't be undone.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.char_service.delete_character(c.id)
            self.current_character = None
            self.refresh_characters()

    # ========================================================= messages
    def reload_history(self) -> None:
        self.chat_view.clear()
        name = self.current_character.name
        for m in self.chat.get_history(self.current_conv.id):
            self.chat_view.add_message(m.id, m.role, m.content, name if m.role == "assistant" else "You")
        self.chat_view.scroll_to_bottom()

    def on_delete_message(self, message_id: int) -> None:
        if self.generating:
            return
        self.chat.delete_message(message_id)
        self.reload_history()

    def on_clear_conversation(self) -> None:
        if self.current_conv is None:
            return
        answer = QMessageBox.question(self, "Clear conversation", "Delete every message in this conversation?")
        if answer == QMessageBox.StandardButton.Yes:
            self.chat.clear_conversation(self.current_conv.id)
            self.reload_history()

    # ========================================================== sending
    def on_send_clicked(self) -> None:
        if self.generating:                      # button doubles as "Stop"
            self.status_label.setText("Stopping...")
            self.send_button.setEnabled(False)
            self.worker.cancel()
            return
        if self.current_conv is None:
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        try:
            messages = self.chat.prepare_turn(self.current_conv.id, text)
        except ValueError:
            return
        self.input.clear()
        self.reload_history()                    # shows the saved user message (with its DB id)
        self._start_generation(messages)

    def on_regenerate_last(self) -> None:
        """Re-roll the last character reply, or retry if the last reply failed."""
        if self.generating or self.current_conv is None:
            return
        history = self.chat.get_history(self.current_conv.id)
        if not history:
            return
        if history[-1].role == "assistant":
            if len(history) < 2:                 # only the opening message: nothing to regenerate
                self.status_label.setText("Nothing to regenerate yet.")
                return
            self.chat.delete_message(history[-1].id)
            self.reload_history()
        messages = self.chat.build_prompt(self.current_conv.id)
        self._start_generation(messages)

    def _start_generation(self, messages: list[dict]) -> None:
        self.stream_bubble = self.chat_view.add_message(None, "assistant", "", self.current_character.name)
        self.worker = ReplyWorker(self.chat, messages, self)
        self.worker.token.connect(self._on_token)
        self.worker.completed.connect(self._on_completed)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self._on_worker_finished)
        self._update_controls()
        self.worker.start()

    def _on_token(self, piece: str) -> None:
        if self.stream_bubble is not None:
            self.stream_bubble.append_text(piece)

    def _on_completed(self, full_text: str) -> None:
        # Back on the main thread: safe to write to SQLite.
        saved = self.chat.finish_turn(self.current_conv.id, full_text)
        if saved is None and self.stream_bubble is not None:      # empty reply (e.g. stopped instantly)
            self.chat_view.remove_bubble(self.stream_bubble)
        elif self.stream_bubble is not None:
            self.stream_bubble.message_id = saved.id
        self.banner.hide()

    def _on_failed(self, error: str) -> None:
        if self.stream_bubble is not None:
            self.chat_view.remove_bubble(self.stream_bubble)
        self._show_banner(f"{error}\n(Your message was kept. Use ⋮ → Regenerate last reply to retry.)")

    def _on_worker_finished(self) -> None:
        self.worker.deleteLater()
        self.worker = None
        self.stream_bubble = None
        self._update_controls()

    # ============================================================ close
    def closeEvent(self, event) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.worker.wait(3000)
        super().closeEvent(event)
