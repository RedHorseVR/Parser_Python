"""The ONE frame of a window that saves values (Z 2.20.25.43, Luis). Top row: the title at the left, then Save and Exit at the right. Save is grey until something changed; Exit reads
"Exit" until something changed and then "Save and exit". The window's X (and Esc) is the Cancel: with unsaved changes it asks "Exit anyway?" with Exit anyway / Cancel, with nothing changed
it closes at once. A window that uses it fills `body` and says in save_values() what Save writes; it calls set_dirty(...) whenever a value changes (a signal, never a timer)."""
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout


class SaveFrameDialog(QDialog):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.dirty = False
        outer = QVBoxLayout(self)
        row = QHBoxLayout()
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet('font-size: 13pt; font-weight: bold;')
        row.addWidget(self.title_label)
        row.addStretch(1)
        self.save_button = QPushButton('Save')
        self.exit_button = QPushButton('Exit')
        row.addWidget(self.save_button)
        row.addWidget(self.exit_button)
        outer.addLayout(row)
        self.body = QVBoxLayout()
        outer.addLayout(self.body)
        self.save_button.clicked.connect(self.press_save)
        self.exit_button.clicked.connect(self.press_exit)
        self.set_dirty(False)

    def set_dirty(self, dirty):
        """Save lights and Exit becomes Save and exit exactly while something is unsaved."""
        self.dirty = bool(dirty)
        self.save_button.setEnabled(self.dirty)
        self.exit_button.setText('Save and exit' if self.dirty else 'Exit')

    def save_values(self):
        """What Save writes (the window that uses the frame says). Raise ZygoteError to refuse in words: the window then stays as it is."""
        raise NotImplementedError

    def press_save(self):
        self.save_values()
        self.set_dirty(False)

    def press_exit(self):
        if self.dirty:
            self.save_values()
            self.set_dirty(False)
        self.accept()

    def ask_exit_anyway(self):
        """True when the person chose Exit anyway. Tests replace this."""
        box = QMessageBox(self)
        box.setWindowTitle('Unsaved changes')
        box.setText('There are changes that are not saved. Exit anyway?')
        leave = box.addButton('Exit anyway', QMessageBox.DestructiveRole)
        box.addButton('Cancel', QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is leave

    def reject(self):
        """The X and Esc: the Cancel of the frame, guarded while something is unsaved."""
        if self.dirty and not self.ask_exit_anyway():
            return
        super().reject()
