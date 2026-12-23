"""Link project (Z 2.20.25.70, Luis, LINK PROJECT): the dialog that writes a link file into the folder that was right-clicked. Drop the project's folder on the box, or press Browse. The path box shows
what will be written; Link writes <project name>.json there. Not modal: the workbench stays usable. The title sits on the Cancel / Link row.
Z 2.20.25.75 (Luis, HANDOFF environment variables): under the path box a row with the PROPOSED VARIABLE NAME (the locked prefix = the name of this folder, then an editable rest that is also a drop list of the
variables the project already has), the tick "Declare new environment variable for this link" (ON by default; OFF writes the plain relative path as before) and a box that shows WHERE the variable points (the parent
of the project that was dropped). The drop box checks what is dragged over it as it moves: a do-not-drop sign until it is a Zygote project, then "Drop your project"; anything else is refused with one short line."""
from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from functional import core, env_vars
from ui_ux.dialogs import DropBox

DROP_WORDS = 'Drop a project folder here'
READY_WORDS = 'Drop your project'
ALLOWED_WORDS = 'Only a Zygote project folder can be dropped here (a folder that holds a .zygote folder).'


def is_project_folder(folder):
    """A folder Zygote recognises as a project: it holds its own .zygote folder."""
    return (Path(folder) / core.DOT).is_dir()


class ProjectDropBox(DropBox):
    """The drop box of the Link dialog: it judges what is dragged over it AS IT ARRIVES. Not a Zygote project: the drag is refused (the system shows its do-not-drop sign) and one short line says what is allowed."""

    def dragEnterEvent(self, event):
        folders = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if len(folders) == 1 and folders[0].is_dir() and is_project_folder(folders[0]):
            self.setText(READY_WORDS)
            event.acceptProposedAction()
            return
        self.dialog.say(ALLOWED_WORDS)
        event.ignore()

    def dragLeaveEvent(self, event):
        self.setText(DROP_WORDS)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.setText(DROP_WORDS)
        super().dropEvent(event)


class LinkProjectDialog(QDialog):
    def __init__(self, window, folder):
        super().__init__(window)
        self.window = window
        self.folder = Path(folder)
        self.target = None
        self.setWindowTitle('Link project')
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f'The link file is made in <b>{self.folder.name}</b>. It points at the project: nothing is copied.'))
        layout.addWidget(ProjectDropBox(self))
        self.path_box = QLineEdit('')
        self.path_box.setReadOnly(True)
        self.path_box.setPlaceholderText('The path the link will hold')
        layout.addWidget(self.path_box)
        self.prefix = env_vars.folder_prefix(self.folder)                         # locked: the person edits only what follows it
        name_row = QHBoxLayout()
        self.declare_box = QCheckBox('Declare new environment variable for this link')
        self.declare_box.setChecked(True)
        self.declare_box.setToolTip('On: the link names a variable (<NAME>/Project) and the variable is kept per computer, so the link works after a pull on another machine. Off: the link holds a plain relative path.')
        layout.addWidget(self.declare_box)
        name_row.addWidget(QLabel(f'<b>{self.prefix}</b>'))
        self.name_box = QComboBox()
        self.name_box.setEditable(True)
        self.name_box.setToolTip('The rest of the variable name. The list holds the variables this project already has.')
        for one in env_vars.names(window.project):
            if one.startswith(self.prefix) and len(one) > len(self.prefix):
                self.name_box.addItem(one[len(self.prefix):])
        self.name_box.setEditText('PROJECT_HOME')
        name_row.addWidget(self.name_box, 1)
        layout.addLayout(name_row)
        self.points_box = QLineEdit('')
        self.points_box.setReadOnly(True)
        self.points_box.setPlaceholderText('Where the variable points: the folder the dropped project is in')
        layout.addWidget(self.points_box)
        self.note = QLabel('')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QHBoxLayout()
        row.addWidget(QLabel('<b>Link project</b>'))
        row.addStretch(1)
        browse = QPushButton('Browse…')
        browse.clicked.connect(self.browse)
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(self.close)
        self.link_button = QPushButton('Link')
        self.link_button.setEnabled(False)
        self.link_button.clicked.connect(self.link)
        for one in (browse, cancel, self.link_button):
            row.addWidget(one)
        layout.addLayout(row)
        self.declare_box.toggled.connect(self.show_plan)
        self.name_box.editTextChanged.connect(self.show_plan)

    def say(self, text):
        self.note.setText(text)

    def browse(self):
        picked = QFileDialog.getExistingDirectory(self, 'Pick the project folder')
        if picked:
            self.choose(picked)

    def variable(self):
        """The full variable name as it stands now (the locked prefix plus the edited rest), or '' when the tick is off."""
        if not self.declare_box.isChecked():
            return ''
        rest = self.name_box.currentText().strip()
        return self.prefix + env_vars.clean_name(rest) if rest else self.prefix

    def choose(self, folder):
        """A folder was dropped or picked: it must be a Zygote project; the path that will be written is shown (or the plain reason it cannot be)."""
        self.target = Path(folder)
        if not is_project_folder(self.target):
            self.target = None
            self.path_box.setText('')
            self.points_box.setText('')
            self.say(ALLOWED_WORDS)
            self.link_button.setEnabled(False)
            return
        self.show_plan()

    def show_plan(self, *_ignored):
        """What the link will hold and what the variable will point at, for the folder chosen and the name typed now; the plain reason when it cannot be written."""
        if self.target is None:
            return
        parent = str(core.clean_path(self.target.parent))
        name = self.variable()
        shown = f'<{name or self.prefix}>/{self.target.name}' if name else core.link_path_text(self.folder, self.target)
        self.path_box.setText(shown)                           # Z 2.20.25.77 (VFlow handoff 8): the path box is NEVER left blank, whatever is wrong with the name
        have = ''
        try:
            if name:
                if name == self.prefix:
                    raise core.ZygoteError('Type the rest of the variable name after the prefix.')
                env_vars.check_name(self.window.project, name)
                have = env_vars.folder_of(self.window.project, name)
                self.points_box.setText(str(have) if have else parent)        # a variable that has a folder shows it (picking a name from the list shows where it points); one that has none shows the dropped project's parent
                problem = env_vars.conflict(self.window.project, name, core.clean_path(self.target.parent))
                if problem:
                    raise core.ZygoteError(problem)
            else:
                self.points_box.setText('')
        except core.ZygoteError as error:
            if not name or name == self.prefix:
                self.points_box.setText('')
            self.say(str(error))
            self.link_button.setEnabled(False)
            return
        if name and not have:
            self.say(f'{name} has no folder on this computer yet. The link will set it to {parent}. {self.target.name}.json will be made.')
        else:
            self.say(f'{self.target.name}.json will be made.')
        self.link_button.setEnabled(True)

    def link(self):
        self.window.guarded(self.write)

    def write(self):
        name = self.variable()
        written = core.write_link(self.folder, self.target, name or None)
        if name:
            env_vars.declare(self.window.project, name, self.target.parent)
        env_vars.remember_link_folder(self.window.project, self.folder)
        self.window.say(f'Linked project {self.target.name}: {written.name} is in {self.folder.name}' + (f', the variable {name} points at {self.target.parent}.' if name else '.'))
        self.window.show_toast(f'Linked {self.target.name}', seconds=6)
        self.window.reload_views()
        self.close()
