"""Z 2.20.25.74 (Luis, voice, Dec 21: "a status upkeep thread that runs all the time Zygote is running and does nothing but keep everything updated").

ONE thread for the life of the window. It does not run on a clock: it WAITS for an event (a request put in by the window) and sleeps again. Each request is a READ of the disk (the project's core against the installed
Zygote, how far a chat is behind: a walk over the project's files); the answer goes back to the window by a Qt signal and the window draws it. The thread never touches a widget, and the window never waits for it:
getting focus only asks, and the buttons light a little later (slow delivery is the default).

DOCTRINE exception, flagged and authorized: "nothing runs idle / no cached state" is bent by ONE waiting thread. It holds no state of the disk: every request is answered from a fresh read, and an answer for a chat that is gone is dropped by the window.
Z 2.20.25.75 (Luis, Dec 21): the link scan of a project that opens (env_vars.scan_links) rides on this same thread: still ONE thread, still only reads, the answer goes to the window by the same signal.
Z 2.20.25.76 (Luis, Dec 21: drag lag after focus): the project watchers' walk when the application is entered (kind 'watch') rides on it too: still ONE thread, still only reads.
It starts at the first request and ends with the window (end()). Requests of one asker that arrive while it is busy are folded into the newest one (the old one would only be stale)."""
import threading

from PySide6.QtCore import QObject, Signal

from functional import core, env_vars
from ui_ux.project_watcher import wanted_for


def read_core_state(request):
    """The read for ONE chat panel: whether the project's core copy is behind the installed Zygote, and how far the chat is behind its project. Plain data in, plain data out (no widget, no Qt)."""
    project = request['project']
    return {'behind': project != core.ZYGOTE_ROOT and core.core_version(project) != core.installed_version(),
            'found': core.chat_behind(project, request['helper'], request['address'])}


def read_watch(request):
    """Z 2.20.25.76 (Luis, the drag lag after focus): what a project watcher did on the window's thread each time the application was entered (the walk over the project that finds the files to watch, and for a helper the read
    of how far the chat is behind). Plain data in, plain data out."""
    behind = request['behind']
    return {'wanted': wanted_for(request['project']),
            'found': None if behind is None else core.chat_behind(behind['project'], behind['helper'], behind['address'])}


def read_for_upkeep(request):
    """Z 2.20.25.75 (Luis authorized, Dec 21: the link scan rides on this one thread): a request of kind 'links' reads the project's link files (env_vars.scan_links); any other request is the core-state read."""
    if request.get('kind') == 'links':
        return env_vars.scan_links(request['project'])
    if request.get('kind') == 'watch':
        return read_watch(request)
    return read_core_state(request)


class StatusUpkeep(QObject):
    answered = Signal(object, object)                          # (who asked, the answer: a dict, or the exception the read raised)

    def __init__(self, parent=None, read=read_for_upkeep):
        super().__init__(parent)
        self.read = read
        self.lock = threading.Lock()
        self.wakeup = threading.Event()
        self.asked = {}                                        # id(who) -> (who, request): the newest request of each asker
        self.ending = False
        self.thread = None

    def ask(self, who, request):
        """Put a request in and wake the thread (it starts at the first request). Returns at once."""
        with self.lock:
            if self.ending:
                return
            self.asked[id(who)] = (who, request)
            if self.thread is None:
                self.thread = threading.Thread(target=self.work, name='status-upkeep', daemon=True)
                self.thread.start()
        self.wakeup.set()

    def work(self):
        while True:
            self.wakeup.wait()                                 # blocks here: no clock, no polling
            with self.lock:
                self.wakeup.clear()
                if self.ending:
                    return
                todo = list(self.asked.values())
                self.asked.clear()
            for who, request in todo:
                try:
                    answer = self.read(request)
                except Exception as error:                     # the window says it in the Log on its own thread: a failed read is never lost
                    answer = error
                self.answered.emit(who, answer)

    def end(self):
        """The window ends: the thread wakes, sees it, and returns (no more requests are taken)."""
        with self.lock:
            self.ending = True
            self.asked.clear()
            thread = self.thread
        self.wakeup.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5)
