"""Z 2.19.80: the project's own files, watched for changes (one QFileSystemWatcher per Chatbot panel, owned by it; a message from the system, no timer, no process).
It tells the owner ONE thing: something changed (`changed`), so Send ZIP can light up. Watched: the files a ZIP carries and their folders, never the core (.zygote) and never
the folders a ZIP leaves out. A path the system will not let it watch (locked) is named once in the Zygote log (`problem`), by its folder or its file, and nothing stops."""
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QMetaObject, QObject, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication

from functional import core


def wanted_for(project):
    """(folders, files) to watch: the files a ZIP carries (outside .zygote) and the folders that hold them. Plain data, no Qt: the walk over the project (Z 2.20.25.76: made by the upkeep thread when the window is entered)."""
    folders, files = {str(project)}, []
    for path, name in core.package_files(project, False, False):
        if core.under(name, '.zygote'):
            continue
        files.append(str(path))
        folders.add(str(path.parent))
    return sorted(folders), files


class ProjectWatcher(QObject):
    changed = Signal()                                   # something in the project changed (an edit made elsewhere is seen here)
    problem = Signal(str)                                # a folder or a file that cannot be watched (named once)
    behind_read = Signal(object)                         # Z 2.20.25.76: how far the chat is behind, read by the upkeep thread when the window was entered (a helper's panel draws its Push light from it)

    def __init__(self, project, parent=None, upkeep=None, behind=None):
        """Z 2.20.25.76 (Luis, the drag lag after focus): `upkeep` is the window's ONE status-upkeep thread; with it, entering the application asks the thread for the walk over the project (the watch list, and for a helper
        how far the chat is behind) and nothing is read on the window's thread. `behind` gives the request of a helper's panel ({'project','helper','address'}) or None. Without `upkeep` (a test) the walk is made here."""
        super().__init__(parent)
        self.project = Path(project)
        self.upkeep = upkeep
        self.behind = behind
        self.reported = set()
        self.queued = False
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self.heard)
        self.watcher.fileChanged.connect(self.heard)
        QGuiApplication.instance().applicationStateChanged.connect(self.state_changed)
        self.watch()

    def wanted(self):
        return wanted_for(self.project)

    def watch(self, wanted=None):
        """Watch what is not watched yet (a file replaced by an editor drops out of the list and is added again). `wanted` is the list the upkeep thread already walked."""
        folders, files = self.wanted() if wanted is None else wanted
        have = set(self.watcher.directories()) | set(self.watcher.files())
        for path in folders + files:
            if path in have:
                continue
            if not self.watcher.addPath(path) and path not in self.reported:
                self.reported.add(path)
                self.problem.emit(f'The system will not let Zygote watch {Path(path).name or path} (in use?): changes there are seen when the window comes back.')

    def heard(self, _path=''):
        """Many changes in one turn of the event loop (an install) are one message: the queued call runs once, after them."""
        if not self.queued:
            self.queued = True
            QMetaObject.invokeMethod(self, 'tell', Qt.QueuedConnection)

    @Slot()
    def tell(self):
        self.queued = False
        self.watch()
        self.changed.emit()

    def state_changed(self, state):
        """The application was entered. With the upkeep thread the walk is asked of it (the answer comes to apply); the window's thread only asks."""
        if state != Qt.ApplicationActive:
            return
        if self.upkeep is None:
            self.heard()
            return
        self.upkeep.ask(self, {'kind': 'watch', 'project': self.project, 'behind': self.behind() if self.behind else None})

    def apply(self, answer):
        """The upkeep thread's answer, on the window's thread: the paths not watched yet are added (no walk), and a helper's Push light is drawn from the read."""
        self.watch(answer['wanted'])
        if answer['found'] is not None:
            self.behind_read.emit(answer['found'])
