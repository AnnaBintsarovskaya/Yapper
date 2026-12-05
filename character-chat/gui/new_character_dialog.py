"""Create / edit character dialog (name, description, first message)."""
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit, QVBoxLayout,
)


class CharacterDialog(QDialog):
    def __init__(self, parent=None, *, name: str = "", description: str = "", first_message: str = "",
                 editing: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Edit Character" if editing else "New Character")
        self.setMinimumWidth(460)

        self.name_edit = QLineEdit(name)
        self.name_edit.setMaxLength(60)
        self.name_edit.setPlaceholderText("e.g. Mabel Pines")

        self.desc_edit = QPlainTextEdit(description)
        self.desc_edit.setPlaceholderText(
            "Personality, background, how they speak, where the story is set...\n"
            "The more specific you are, the better the roleplay."
        )
        self.desc_edit.setMinimumHeight(140)

        self.first_edit = QPlainTextEdit(first_message)
        self.first_edit.setPlaceholderText("The character's opening line, e.g. *waves excitedly* Hey! You made it!")
        self.first_edit.setMinimumHeight(70)

        form = QFormLayout()
        form.addRow("Name *", self.name_edit)
        form.addRow("Description *", self.desc_edit)
        form.addRow("First message *", self.first_edit)

        hint = QLabel("Tip: wrap actions in *asterisks* to show them in italics.")
        hint.setStyleSheet("color: gray; font-size: 11px;")

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.save_button = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        self.save_button.setText("Save" if editing else "Create")

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addWidget(self.buttons)

        for w in (self.name_edit, self.desc_edit, self.first_edit):
            w.textChanged.connect(self._update_save_state)
        self._update_save_state()

    def _update_save_state(self) -> None:
        self.save_button.setEnabled(all(v.strip() for v in self.values()))

    def values(self) -> tuple[str, str, str]:
        return (
            self.name_edit.text(),
            self.desc_edit.toPlainText(),
            self.first_edit.toPlainText(),
        )
