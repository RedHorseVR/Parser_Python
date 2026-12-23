"""Z 2.20.25.75 (Luis, HANDOFF environment variables): the ENVIRONMENT group of Project settings, between General and Run settings. It lists the environment variables of THIS project.
TOP row, always there, read only: the project's own home variable and the absolute folder the project sits in (the one place in Project settings that shows an absolute path).
Below it one row for each variable of the project: its NAME, a box with its FOLDER on this computer, Browse, and Open folder (greyed out when the folder is not there: a missing folder is plain to see, no dialog).
A variable with no folder here has its box marked and says so. The names are declared by a link (Link project) or arrive by a pull; here only the folders are set (they stay on this computer)."""
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout

from functional import core, env_vars

MARKED = 'QLineEdit { border: 1px solid #c77700; }'


class EnvironmentRow:
    """One variable: the name, the folder box, Browse and Open folder. A plain holder of the widgets of one row (the group owns the layout)."""

    def __init__(self, group, name, folder, protected=False):
        self.name = name
        self.label = QLabel(f'<b>{name}</b>')
        self.line = QLineEdit(folder)
        self.line.setPlaceholderText('No folder on this computer yet: press Browse')
        self.protected = QCheckBox('Protected')                     # Z 2.20.25.88 (Luis): ticked = the VALUE is a secret (an API key): kept outside the project, shown masked, never in Git, a ZIP, a push or a chatbot
        self.protected.setToolTip('Protected: the name stays in the project, the value is kept in a file in your user folder, outside every project. It never reaches Git, a ZIP, a push or a chatbot.')
        self.protected.setChecked(protected)
        self.browse = QPushButton('Browse…')
        self.open = QPushButton('Open folder')
        self.delete = QPushButton('Delete')
        self.delete.setToolTip('Take this variable out of the project. Links that name it will say it has no folder.')
        self.holder = None                                          # the row's layout, set by the group
        self.delete.clicked.connect(lambda: group.delete_pressed(self))
        self.browse.clicked.connect(lambda: group.browse(self))
        self.open.clicked.connect(lambda: group.open_folder(self))
        self.line.textChanged.connect(lambda _text: group.row_changed(self))
        self.protected.toggled.connect(lambda _on: group.row_changed(self))
        self.show_state()

    def folder(self):
        return self.line.text().strip()

    def show_state(self):
        """Marked while empty; Open folder greyed out while the folder is not there. A protected row shows its value masked and has no folder to browse or open."""
        secret = self.protected.isChecked()
        self.line.setEchoMode(QLineEdit.Password if secret else QLineEdit.Normal)
        self.line.setPlaceholderText('No value on this computer yet: type it here' if secret else 'No folder on this computer yet: press Browse')
        self.line.setStyleSheet(MARKED if not self.folder() else '')
        self.browse.setEnabled(not secret)
        self.open.setEnabled(not secret and bool(self.folder()) and Path(self.folder()).is_dir())


class EnvironmentGroup(QGroupBox):
    changed = Signal()                                              # a folder was typed or picked: Save may turn on

    def __init__(self, project, note='', parent=None):
        super().__init__('Environment', parent)
        self.project = Path(project)
        self.rows = []
        self.removed = []                                           # names deleted here (Save forgets them)
        column = QVBoxLayout(self)
        self.note = QLabel(note)
        self.note.setWordWrap(True)
        self.note.setStyleSheet('color: #5aa9ff;')
        self.note.setVisible(bool(note))
        column.addWidget(self.note)
        home = QHBoxLayout()
        home.addWidget(QLabel(f'<b>{env_vars.home_variable(self.project)}</b>'))
        self.home_line = QLineEdit(str(core.clean_path(self.project)))
        self.home_line.setReadOnly(True)
        self.home_line.setToolTip('The project\'s own variable. Zygote sets it wherever the project is run: the folder the project sits in.')
        home.addWidget(self.home_line, 1)
        column.addLayout(home)
        self.rows_box = QVBoxLayout()
        column.addLayout(self.rows_box)
        for name, folder in env_vars.rows(self.project):
            self.add_row(name, folder, env_vars.is_protected(self.project, name))
        self.none = QLabel('No other variables yet. A link made with "Declare new environment variable for this link" ticked adds one.')
        self.none.setWordWrap(True)
        self.none.setVisible(not self.rows)
        column.addWidget(self.none)
        self.add_button = QPushButton('Add variable…')
        self.add_button.setToolTip('Make a variable of your own: a name and the folder it points at on this computer.')
        self.add_button.clicked.connect(self.add_variable)
        column.addWidget(self.add_button)

    def add_variable(self):
        """Add variable: a small dialog for the name and the folder (Browse). The name is checked now (the same check as a link's); the row is added and Save writes it."""
        dialog = AddVariableDialog(self.project, [row.name for row in self.rows], self)
        if dialog.exec() == QDialog.Accepted:
            name, folder = dialog.answer()
            if name in self.removed:
                self.removed.remove(name)
            self.add_row(name, folder)
            self.none.setVisible(False)
            self.changed.emit()

    def ask_delete(self, name):
        """Z 2.20.25.83 (Luis): one question before a variable goes, as for a command. No is the default. Tests replace this."""
        box = QMessageBox(QMessageBox.Question, 'Zygote \u2014 delete this variable?', f'Delete the variable {name}?\n\nNothing is saved until you press Save.', QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        return box.exec() == QMessageBox.Yes

    def delete_pressed(self, row):
        """The red button of a variable row: after one question the row goes (delete_row)."""
        if self.ask_delete(row.name):
            self.delete_row(row)

    def delete_row(self, row):
        """Delete: the row leaves the group; the name is remembered so Save takes it out of the project and forgets its folder."""
        for widget in (row.label, row.line, row.protected, row.browse, row.open, row.delete):
            widget.setParent(None)
            widget.deleteLater()
        if row.holder is not None:
            row.holder.setParent(None)
            row.holder.deleteLater()
        self.rows.remove(row)
        self.removed.append(row.name)
        self.none.setVisible(not self.rows)
        self.changed.emit()

    def add_row(self, name, folder, protected=False):
        row = EnvironmentRow(self, name, folder, protected)
        line = QHBoxLayout()
        for widget, stretch in ((row.label, 0), (row.line, 1), (row.protected, 0), (row.browse, 0), (row.open, 0), (row.delete, 0)):
            line.addWidget(widget, stretch)
        row.holder = line
        self.rows_box.addLayout(line)
        self.rows.append(row)

    def browse(self, row):
        picked = QFileDialog.getExistingDirectory(self, f'Pick the folder for {row.name}', row.folder() or str(self.project))
        if picked:
            row.line.setText(picked)

    def open_folder(self, row):
        core.open_path(Path(row.folder()))

    def row_changed(self, row):
        row.show_state()
        self.changed.emit()

    def values(self):
        """{name: folder as typed} for every variable (an empty box clears the folder on this computer)."""
        return {row.name: row.folder() for row in self.rows}

    def protected_names(self):
        """Z 2.20.25.88: the names whose Protected box is ticked."""
        return {row.name for row in self.rows if row.protected.isChecked()}

    def removed_names(self):
        """The names deleted here (a name added again afterwards is not in it)."""
        return [name for name in self.removed if name not in {row.name for row in self.rows}]


class AddVariableDialog(QDialog):
    """Add variable: the name (capitals, digits, underscore) and the folder on this computer (Browse). OK is refused with the plain reason while the name is not usable or is already in the list."""

    def __init__(self, project, have, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Add variable')
        self.project, self.have = project, have
        column = QVBoxLayout(self)
        self.name_line = QLineEdit()
        self.name_line.setPlaceholderText('NAME_OF_THE_VARIABLE')
        self.folder_line = QLineEdit()
        self.folder_line.setPlaceholderText('The folder it points at on this computer')
        browse = QPushButton('Browse…')
        browse.clicked.connect(self.browse)
        folder_row = QHBoxLayout()
        folder_row.addWidget(self.folder_line, 1)
        folder_row.addWidget(browse)
        self.note = QLabel('')
        self.note.setWordWrap(True)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton('Add')
        self.ok.clicked.connect(self.accept_checked)
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok)
        for one in (QLabel('<b>Add variable</b>'), self.name_line):
            column.addWidget(one)
        column.addLayout(folder_row)
        column.addWidget(self.note)
        column.addLayout(buttons)

    def browse(self):
        picked = QFileDialog.getExistingDirectory(self, 'Pick the folder', self.folder_line.text() or str(self.project))
        if picked:
            self.folder_line.setText(picked)

    def answer(self):
        return self.name_line.text().strip(), self.folder_line.text().strip()

    def accept_checked(self):
        name, _folder = self.answer()
        try:
            env_vars.check_name(self.project, name)
            if name in self.have:
                raise core.ZygoteError(f'{name} is in the list already.')
        except core.ZygoteError as error:
            self.note.setText(str(error))
            return
        self.accept()
