"""The Project log tab (Z 2.19.57): every file of the project's .zygote\\logs folder, one after another, in one read-only view (black, like the Console).

Whatever files are in that folder are shown (no list of names in the code). The oldest file is at the top and the newest at the BOTTOM, where the eye is.
Each file starts with its name between break lines, and the files alternate between two colors, so it is plain where one ends and the next begins.
The files are read again when the tab is shown and when Refresh is pressed (no timer, no folder watching). A file that grows during a run simply shows more lines at the
next read. Copy log copies the whole view; a selection copies with the right-click menu. A very long file shows its last part and says so.
Clear logs (Z 2.19.58) deletes the shown files after asking, with their names in the question; a README.md of the folder is never deleted."""
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QGuiApplication, QTextCharFormat, QTextCursor
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from ui_ux.tool_row import ToolRow

COLORS = ('#ffd34d', '#5fe05f')                      # yellow, green: alternate from file to file (on black)
BACKGROUND = '#000000'
MAX_BYTES = 200_000                                  # of one file: its last part is shown when it is longer
LINE = '-' * 60


class ProjectLogPage(QWidget):
    said = Signal(str)

    def __init__(self):
        super().__init__()
        self.project = None
        self.bar = ToolRow()                         # the owner puts the bar in the row under the tab names
        self.copy_button = QPushButton('Copy log')
        self.copy_button.setToolTip('Copy everything shown here (all the log files of this project) to the clipboard. To copy a part: select it and right-click.')
        self.copy_button.clicked.connect(self.copy_log)
        self.refresh_button = QPushButton('Refresh')
        self.refresh_button.setToolTip('Read the log files again (they are also read when this tab is shown).')
        self.refresh_button.clicked.connect(self.refresh)
        self.clear_button = QPushButton('Clear logs')
        self.clear_button.setToolTip('Delete the log files shown here (asks first, with the names). A README.md in the folder stays.')
        self.clear_button.clicked.connect(self.clear_logs)
        self.bar.add_button(self.copy_button)
        self.bar.add_button(self.refresh_button)
        self.bar.add_button(self.clear_button)
        self.bar.add_stretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.view.setFont(QFont('Consolas', 10))
        self.view.setStyleSheet(f'QPlainTextEdit {{ background: {BACKGROUND}; color: {COLORS[0]}; }}')
        layout.addWidget(self.view)
        self.following = True                        # at the end: new lines keep the view at the end; scrolling up stops it, scrolling to the end again starts it
        scrollbar = self.view.verticalScrollBar()
        scrollbar.rangeChanged.connect(self.range_changed)
        scrollbar.valueChanged.connect(self.value_changed)

    def logs_folder(self):
        return None if self.project is None else Path(self.project) / '.zygote' / 'logs'

    def show_project(self, project):
        self.project = Path(project)
        self.refresh()

    def files(self):
        """The files of the logs folder, the oldest first (the newest is the last, at the bottom). Their order is only for showing."""
        folder = self.logs_folder()
        if folder is None or not folder.is_dir():
            return []
        found = [path for path in folder.iterdir() if path.is_file()]
        return sorted(found, key=lambda path: (path.stat().st_mtime, path.name))

    def read_tail(self, path):
        """The text of a file, its last MAX_BYTES when it is longer (and then the first line says how much is not shown)."""
        size = path.stat().st_size
        with open(path, 'rb') as handle:
            if size > MAX_BYTES:
                handle.seek(size - MAX_BYTES)
            data = handle.read()
        text = data.decode('utf-8', errors='replace')
        if size > MAX_BYTES:
            text = f'(the first {size - MAX_BYTES} bytes are not shown)\n' + text
        return text

    def range_changed(self, low, high):
        if self.following:
            self.view.verticalScrollBar().setValue(high)

    def value_changed(self, value):
        self.following = value >= self.view.verticalScrollBar().maximum()

    def refresh(self):
        """Read the files again: the view is rebuilt, and it follows the end (the newest lines) like a terminal."""
        self.following = True
        self.view.clear()
        cursor = QTextCursor(self.view.document())
        found = self.files()
        if not found:
            folder = self.logs_folder()
            cursor.insertText('No project is open.' if folder is None else f'No log files in {folder}.')
            return
        for number, path in enumerate(found):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(COLORS[number % 2]))
            try:
                text = self.read_tail(path)
            except OSError as error:
                text = f'(cannot be read: {error})'
            cursor.insertText(f'{LINE}\n{path.name}\n{LINE}\n{text.rstrip()}\n\n', fmt)
        self.view.moveCursor(QTextCursor.End)
        self.view.ensureCursorVisible()
        self.following = True

    def clearable(self):
        """The files Clear logs would delete: the shown files, except a README.md."""
        return [path for path in self.files() if path.name != 'README.md']

    def ask_clear(self, names):
        """Delete these log files? Yes or No, the names in the question. Tests replace this."""
        answer = QMessageBox.question(self, 'Clear logs', 'Delete these log files?\n\n' + '\n'.join(names), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def clear_logs(self):
        """Clear logs: after a Yes the shown files are deleted (a failure to delete one is said loud and the others are still tried). Nothing is deleted without the Yes."""
        found = self.clearable()
        if not found:
            self.said.emit('No log files to clear.')
            return
        if not self.ask_clear([path.name for path in found]):
            self.said.emit('Clear logs cancelled: nothing was deleted.')
            return
        failed = []
        for path in found:
            try:
                path.unlink()
            except OSError as error:
                failed.append(f'{path.name} ({error})')
        self.refresh()
        gone = len(found) - len(failed)
        if failed:
            self.said.emit('ERROR: these log files could not be deleted: ' + ', '.join(failed))
        self.said.emit(f'Cleared {gone} log file(s).')

    def copy_log(self):
        QGuiApplication.clipboard().setText(self.view.toPlainText())
        self.said.emit('Project log copied.')
