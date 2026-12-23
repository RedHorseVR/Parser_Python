"""Z 2.20.25.71 (Luis, STARTUP): after a restart Zygote was blind for a minute or so while it set everything up (the splash was gone, the chat page and its web engine were still starting). The Cylon eye now
stands over the window for the WHOLE start: it shows when the start begins and goes only when the last start-up step is done (the chat page has loaded, or there is no chat page to load). It takes no input.

The same class is the review of the start (Luis: "identify the startup"): every start-up step runs through timed(), and the Log says how long each took ("Start-up: <step> took 1.2 s"), so the heavy piece is
named by measurement, not by guess. No thread and no timer is made here: the steps run one after another on the window's own thread, the eye is painted before each one, and it ends by an event
(the page's loaded signal), never by a clock."""
import time

from PySide6.QtWidgets import QApplication

from ui_ux.busy_create import BusyEye


class StartupEye:
    WORDS = 'Starting Zygote \u2026'

    def __init__(self, window):
        self.window = window
        self.eye = BusyEye(self.WORDS, target='header')
        self.over = False
        self.eye.show()
        self.eye.place()
        QApplication.processEvents()                       # painted before the first step: a busy window cannot paint it later

    def timed(self, name, step):
        """Run one start-up step: the eye is painted first, the Log says how long the step took."""
        QApplication.processEvents()
        began = time.perf_counter()
        try:
            step()
        finally:
            self.window.say(f'Start-up: {name} took {time.perf_counter() - began:.2f} s')

    def watch_chatbot(self):
        """After the chat step: the eye goes when the chat page has loaded; with no chat page (or one already loaded) it goes now."""
        panel = getattr(self.window, 'chatbot_panel', None)
        if panel is None or panel.page_is_loaded:
            self.end()
            return
        panel.loaded_once.connect(self.end)
        panel.closed.connect(self.end)

    def end(self, *_ignored):
        if self.over:
            return
        self.over = True
        self.eye.close()
