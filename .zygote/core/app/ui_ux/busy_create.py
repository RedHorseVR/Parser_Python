"""Z 2.20.25.26 (Luis): Create project is slow for a big dropped folder (copies, zips, a read-back of the .git). The work runs on ONE thread (authorized by Luis, declared in the release notes: this is the only thread
this file starts) while the window shows a splash with a busy bar that moves by itself; the splash goes when the thread ends. A failure on the thread is raised again on the window's own thread: nothing is hidden."""
import contextlib

from PySide6.QtCore import QEvent, QEventLoop, QPoint, QThread, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMainWindow, QVBoxLayout

from ui_ux.cylon import Cylon

from functional import core


class BusyWorker(QThread):
    """Runs ONE callable on its own thread (the one authorized thread of the busy splash: Z 2.20.25.26 for Create, Z 2.20.25.27 for the first send) and keeps its answer, or the error for the window's thread.
    The callable touches no widget."""

    def __init__(self, work):
        super().__init__()
        self.work = work
        self.answer = None
        self.error = None

    def run(self):
        try:
            self.answer = self.work()
        except Exception as error:                      # kept and raised again on the window's thread: the caller says it
            self.error = error


class BusyEye(QDialog):
    """The ONE busy eye (Z 2.20.25.53, Luis): the words and the Cylon eye (a light that sweeps by itself) until the work is done. It takes no input and has one job: say that something is busy.
    It is made with a TARGET and finds its own place whenever it is shown, on the screen of that window: 'header' (the default: over the header bar of the window the person pressed in), 'workbench' or 'browser'
    (centered over the widget given as `anchor`). No caller moves it, and no caller may show it any other way."""
    TARGETS = ('header', 'workbench', 'browser')
    HEADER_DROP = 70                                      # Z 2.20.25.47: the eye stands this far under the top edge of the window (the header bar)

    def __init__(self, words, target='header', anchor=None):
        super().__init__(None, Qt.SplashScreen | Qt.WindowStaysOnTopHint)
        if target not in self.TARGETS:
            raise ValueError(f'The busy eye has no target {target!r}: it is one of {", ".join(self.TARGETS)}.')
        if target != 'header' and anchor is None:
            raise ValueError(f'The busy eye over the {target} needs the {target} widget as its anchor.')
        self.target, self.anchor = target, anchor
        self.setObjectName('busysplash')
        layout = QVBoxLayout(self)
        label = QLabel(words)
        label.setAlignment(Qt.AlignCenter)
        self.eye = Cylon(self, height=14)                  # Z 2.20.25.40 (Luis): the ONE busy light of Zygote (the same Cylon eye as the AI agents window and the chat loading cover); it moves while the eye is up
        self.eye.set_running(True)
        layout.addWidget(label)
        layout.addWidget(self.eye)
        self.setMinimumWidth(380)

    def host_window(self):
        """The window the eye stands over: the anchor's window, else the active window, else the first visible main window. None only when Zygote has no window at all."""
        if self.anchor is not None:
            return self.anchor.window()
        active = QApplication.activeWindow()
        if active is not None:
            return active
        return next((one for one in QApplication.topLevelWidgets() if one.isVisible() and isinstance(one, QMainWindow)), None)

    def wanted_center(self):
        """The point the eye's middle goes to (screen coordinates, whatever screen the window is on), or None when there is no window to stand over."""
        if self.target == 'header':
            window = self.host_window()
            if window is None:
                return None
            frame = window.frameGeometry()
            return QPoint(frame.center().x(), frame.top() + self.HEADER_DROP + self.height() // 2)
        return self.anchor.mapToGlobal(self.anchor.rect().center())

    def place(self):
        """Put the eye on its target, kept whole inside the screen that target is on. No target window: the middle of the primary screen (nothing else exists to stand over)."""
        self.ensurePolished()                                 # the size is the real one before it is shown, so the eye is kept whole inside the screen
        self.layout().activate()
        self.adjustSize()
        center = self.wanted_center()
        screen = QGuiApplication.screenAt(center) if center is not None else QGuiApplication.primaryScreen()
        screen = screen or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        center = center if center is not None else area.center()
        x = min(max(center.x() - self.width() // 2, area.left()), area.right() - self.width() + 1)
        y = min(max(center.y() - self.height() // 2, area.top()), area.bottom() - self.height() + 1)
        self.move(x, y)

    def show(self):
        """The ONE way the eye appears: placed first, then shown, and from then on it follows its window (an event of that window, no timer)."""
        self.place()
        self.follow(self.host_window())
        super().show()

    def follow(self, window):
        """Z 2.20.25.55 (Luis, Vflow pin 16): while the eye is up it stands over its window wherever the window is dragged. The window's own move and resize events place it again; nothing polls."""
        self.unfollow()
        self.followed = window
        if window is not None:
            window.installEventFilter(self)

    def unfollow(self):
        window = getattr(self, 'followed', None)
        if window is not None:
            window.removeEventFilter(self)
        self.followed = None

    def eventFilter(self, watched, event):
        if watched is getattr(self, 'followed', None) and event.type() in (QEvent.Move, QEvent.Resize) and self.isVisible():
            self.place()
        return False                                        # the window still gets its own event

    def done(self, result):
        self.unfollow()
        self.eye.set_running(False)                        # the eye stops with the splash: no timer is left running
        super().done(result)

    def closeEvent(self, event):
        self.unfollow()
        self.eye.set_running(False)
        super().closeEvent(event)


def run_busy(words, work, parent_window=None):
    """The ONE way slow work runs under the busy eye: the eye is up first (over the header bar of the window the person pressed in, else of the active window), the work runs on the one thread, the eye goes when it ends; returns the work's answer, or raises what it raised."""
    splash = BusyEye(words, anchor=parent_window)
    splash.show()
    worker = BusyWorker(work)
    loop = QEventLoop()
    worker.finished.connect(loop.quit)
    worker.start()
    loop.exec()
    worker.wait()
    splash.close()
    if worker.error is not None:
        raise worker.error
    return worker.answer


def create_with_splash(parent_folder, name, record, code, keep_out):
    """The ONE way a project is made from the panel: the splash is up and the work runs on the one thread; returns the folder, or raises what the work raised."""
    return run_busy(core.ui_texts()['creating_busy'], lambda: core.create_project(parent_folder, name, record, code=code, keep_out=keep_out))


@contextlib.contextmanager
def cover(words):
    """Z 2.20.25.76 (Luis: a core update left the window white for minutes): the busy eye over work that has to run on the WINDOW's thread (it touches widgets, so the one worker cannot take it). The eye is painted BEFORE the
    work starts (the events are processed once), so a window that is busy shows the words and the eye, never a white frame. The eye is a still picture while the window's thread is blocked; it goes when the work ends or fails."""
    eye = BusyEye(words)
    eye.show()
    QApplication.processEvents()
    try:
        yield eye
    finally:
        eye.close()
