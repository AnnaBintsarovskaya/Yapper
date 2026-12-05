"""Scrollable list of message bubbles."""
import html
import re

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QScrollArea, QVBoxLayout, QWidget,
)

USER_STYLE = "background-color: #2b6cb0; border-radius: 12px;"
BOT_STYLE = "background-color: #e6e8eb; border-radius: 12px;"


def to_html(text: str) -> str:
    """Escape user/model text, turn *actions* into italics and keep line breaks."""
    esc = html.escape(text)
    esc = re.sub(r"\*(.+?)\*", r"<i>\1</i>", esc, flags=re.DOTALL)
    return esc.replace("\n", "<br>")


class MessageBubble(QFrame):
    context_requested = Signal(object, object)    # (bubble, global position)

    def __init__(self, message_id: int | None, role: str, text: str, sender: str):
        super().__init__()
        self.message_id = message_id
        self.role = role
        self._text = text

        is_user = role == "user"
        self.setStyleSheet(USER_STYLE if is_user else BOT_STYLE)
        fg = "#ffffff" if is_user else "#1c1e21"
        sub = "#cfe3f7" if is_user else "#5b6168"

        self.name_label = QLabel(sender)
        self.name_label.setStyleSheet(f"color: {sub}; font-size: 11px; font-weight: bold; background: transparent;")

        self.text_label = QLabel()
        self.text_label.setTextFormat(Qt.TextFormat.RichText)
        self.text_label.setWordWrap(True)
        self.text_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text_label.setStyleSheet(f"color: {fg}; font-size: 14px; background: transparent;")
        self.text_label.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)  # let the bubble handle it
        self.set_text(text)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(2)
        layout.addWidget(self.name_label)
        layout.addWidget(self.text_label)

    @property
    def text(self) -> str:
        return self._text

    def set_text(self, text: str) -> None:
        self._text = text
        self.text_label.setText(to_html(text))
        self._fit_width()

    def _fit_width(self) -> None:
        """QLabel word-wrap tends to pick a narrow width; ask for the text's natural width
        (the bubble's maximumWidth still caps it, and the label then wraps)."""
        fm = QFontMetrics(self.text_label.font())
        natural = max((fm.horizontalAdvance(line) for line in self._text.replace("*", "").split("\n")), default=0)
        natural = max(natural, fm.horizontalAdvance(self.name_label.text()))
        cap = max(100, self.maximumWidth() - 24 - 6)        # minus bubble margins
        self.text_label.setMinimumWidth(min(natural + 8, cap))

    def setMaximumWidth(self, w: int) -> None:           # re-fit whenever the cap changes
        super().setMaximumWidth(w)
        if hasattr(self, "text_label"):
            self._fit_width()

    def append_text(self, piece: str) -> None:
        self.set_text(self._text + piece)

    def contextMenuEvent(self, event) -> None:
        self.context_requested.emit(self, event.globalPos())


class ChatView(QScrollArea):
    delete_requested = Signal(int)
    regenerate_requested = Signal(int)

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._container = QWidget()
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(16, 12, 16, 12)
        self._layout.setSpacing(10)
        self._layout.addStretch(1)
        self.setWidget(self._container)

        self._bubbles: list[MessageBubble] = []
        self._rows: list[QWidget] = []
        self.interactive = True       # False while a reply is generating (blocks delete/regenerate)

        # keep pinned to the newest message as content grows
        self.verticalScrollBar().rangeChanged.connect(self._on_range_changed)
        self._stick_to_bottom = True

    # ---- content ------------------------------------------------------
    def clear(self) -> None:
        for row in self._rows:
            self._layout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()
        self._bubbles.clear()

    def add_message(self, message_id: int | None, role: str, text: str, sender: str) -> MessageBubble:
        bubble = MessageBubble(message_id, role, text, sender)
        bubble.context_requested.connect(self._show_menu)
        bubble.setMaximumWidth(self._max_bubble_width())

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        if role == "user":
            row_layout.addStretch(1)
            row_layout.addWidget(bubble)
        else:
            row_layout.addWidget(bubble)
            row_layout.addStretch(1)

        self._layout.insertWidget(self._layout.count() - 1, row)   # before the trailing stretch
        self._rows.append(row)
        self._bubbles.append(bubble)
        self._stick_to_bottom = True
        return bubble

    def remove_bubble(self, bubble: MessageBubble) -> None:
        i = self._bubbles.index(bubble)
        row = self._rows.pop(i)
        self._bubbles.pop(i)
        self._layout.removeWidget(row)
        row.deleteLater()

    def scroll_to_bottom(self) -> None:
        self._stick_to_bottom = True
        QTimer.singleShot(0, lambda: self.verticalScrollBar().setValue(self.verticalScrollBar().maximum()))

    def _on_range_changed(self, _min: int, maximum: int) -> None:
        if self._stick_to_bottom:
            self.verticalScrollBar().setValue(maximum)

    # ---- sizing -------------------------------------------------------
    def _max_bubble_width(self) -> int:
        return max(240, int(self.viewport().width() * 0.75))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        w = self._max_bubble_width()
        for b in self._bubbles:
            b.setMaximumWidth(w)

    def wheelEvent(self, event) -> None:
        super().wheelEvent(event)
        bar = self.verticalScrollBar()
        self._stick_to_bottom = bar.value() >= bar.maximum() - 4   # user scrolled up -> stop auto-follow

    # ---- context menu -------------------------------------------------
    def _show_menu(self, bubble: MessageBubble, pos) -> None:
        menu = QMenu(self)
        copy_act = menu.addAction("Copy text")
        delete_act = menu.addAction("Delete message")
        delete_act.setEnabled(self.interactive and bubble.message_id is not None)

        regen_act = None
        if bubble.role == "assistant" and self._bubbles and bubble is self._bubbles[-1]:
            regen_act = menu.addAction("Regenerate reply")
            regen_act.setEnabled(self.interactive and bubble.message_id is not None)

        chosen = menu.exec(pos)
        if chosen is copy_act:
            QApplication.clipboard().setText(bubble.text)
        elif chosen is delete_act:
            self.delete_requested.emit(bubble.message_id)
        elif regen_act is not None and chosen is regen_act:
            self.regenerate_requested.emit(bubble.message_id)
