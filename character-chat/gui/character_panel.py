"""Sidebar: list of characters + 'New Character' button."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget


class CharacterPanel(QWidget):
    character_selected = Signal(int)     # character id
    new_requested = Signal()

    def __init__(self):
        super().__init__()
        title = QLabel("Characters")
        title.setStyleSheet("font-weight: bold; font-size: 14px;")

        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._on_current_changed)

        self.new_button = QPushButton("+ New Character")
        self.new_button.clicked.connect(self.new_requested)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.addWidget(title)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.new_button)

    def set_characters(self, characters, select_id: int | None = None) -> None:
        """Rebuild the list. Selects `select_id` if given, otherwise the first entry."""
        self.list.blockSignals(True)
        self.list.clear()
        select_row = 0
        for i, c in enumerate(characters):
            item = QListWidgetItem(c.name)
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            self.list.addItem(item)
            if c.id == select_id:
                select_row = i
        if characters:
            self.list.setCurrentRow(select_row)
        self.list.blockSignals(False)

    def current_id(self) -> int | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_current_changed(self, current, _previous) -> None:
        if current is not None:
            self.character_selected.emit(current.data(Qt.ItemDataRole.UserRole))
