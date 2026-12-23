"""Zygote starts without a console window (pythonw), so an error would vanish. This writes every uncaught error to
.zygote\\logs\\zygote_error.log (text: the date, then the traceback) and shows it in a message box when it can.
Standard library only, and imported first by main.py so that even a failing import is recorded."""
import datetime
import faulthandler
import os
import atexit
import subprocess
import sys
import threading
import traceback
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / '.zygote' / 'logs' / 'zygote_error.log'
CRASH = LOG.with_name('crash.log')
CRASH_LIMIT = 1_000_000                                   # Z 2.20.17: a crash.log longer than this is cut at the next start to its last KEEP bytes (a Windows COM report once filled it past 3.7 MB)
CRASH_KEEP = 200_000
LOG_LIMIT = 200_000                                       # Z 2.20.25.51 (Luis): zygote_error.log was almost 1 MB of one error repeated; past this it is cut at the next start to its last LOG_KEEP bytes
LOG_KEEP = 50_000
REVERT = Path(__file__).resolve().parents[1] / 'app_tree' / 'OS_setup' / 'Revert_Last_Good.py'     # the stand-alone revert program: this file only STARTS it (on the Revert button), it never imports it
REASON_SWITCH = '--reason'                                # the same word as core.REASON_SWITCH (this module imports nothing of Zygote)
CHAT_SWITCH = '--chat'                                    # Z 2.20.25.74: the word that makes Revert_Last_Good.py do only the LAST RESORT (open the chat with the logs ready to paste)
WINDOW_UP = False                                         # in memory only: ONE error window at a time. An error that arrives while it is up is already explained by it
LAST_TEXT = ''                                            # the last report written in this run: the same report again is not written again
CRASH_FILE = None                                         # kept open for the whole run: a native crash (the web engine) writes its Python stacks here


def version():
    """The running Zygote's version: first line of .zygote\\VERSION.txt (this file only reads it, so it works even when everything else failed)."""
    path = LOG.parents[1] / 'VERSION.txt'
    try:
        return path.read_text(encoding='utf-8').strip().splitlines()[0].strip()
    except (OSError, IndexError):
        return '?'


def error_title():
    """The title of every error pop-up: Zygote, its version and the date and time it happened."""
    return f'Zygote {version()} \u2014 {datetime.datetime.now():%Y-%m-%d %H:%M:%S}'


def argument_value(argv, name):
    """The word after `name` on the command line ('' when it is not there)."""
    for index, one in enumerate(argv[:-1]):
        if one == name:
            return argv[index + 1]
    return ''


def start_reason(argv=None):
    """Why this Zygote started: the --reason it was given (a restart or a revert says so), else 'opened' (a person started it)."""
    return argument_value(sys.argv if argv is None else argv, REASON_SWITCH) or 'opened'


def arguments_without_reason(argv):
    """The command line arguments of this run (not the program), without --reason and its word: what a restart passes on."""
    kept = []
    skip = False
    for one in argv:
        if skip:
            skip = False
        elif one == REASON_SWITCH:
            skip = True
        else:
            kept.append(one)
    return kept


def write(text):
    """Append one report to the log. The same report as the last one of this run is not written again. Returns the log path."""
    global LAST_TEXT
    if text == LAST_TEXT:
        return LOG
    LAST_TEXT = text
    LOG.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    with open(LOG, 'a', encoding='utf-8') as out:
        out.write(f'--- {stamp} {version()}\n{text}\n')
    return LOG


def start_detached(command):
    """Start one program that outlives this one (only ever from a button of the error window)."""
    if os.name == 'nt':
        subprocess.Popen(command, cwd=str(LOG.parents[1]), creationflags=0x00000008 | 0x00000200)
    else:
        subprocess.Popen(command, cwd=str(LOG.parents[1]), start_new_session=True)


def ask(path, text):
    """The ONE error window: four buttons, always the same four (Z 2.20.25.51, Luis; the fourth is the LAST RESORT of Z 2.20.25.74). It cannot be closed with the X: the person chooses.
    Returns 'restart', 'shutdown', 'revert' or 'chat'; '' when there is no window to show (no Qt application yet)."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    if QApplication.instance() is None:
        return ''
    box = QMessageBox(QMessageBox.Critical, error_title(), f'Zygote hit an error and cannot go on. It is written to\n{path}\n\n'
                      'Restart starts Zygote again. Shut down ends it. Revert puts back the last good ZIP of the zip folder and starts it.\n\n'
                      'Last resort (if all else fails, press this): opens your chat in a plain browser window with what happened and the logs ready to paste, so it can give you a fixed ZIP to unzip over this folder.')
    box.setInformativeText(text[-600:])
    box.setDetailedText(text[-4000:])
    restart = box.addButton('Restart', QMessageBox.AcceptRole)
    stop = box.addButton('Shut down', QMessageBox.DestructiveRole)
    revert = box.addButton('Revert to the last good ZIP', QMessageBox.ActionRole)
    last = box.addButton('Last resort: ask the chat', QMessageBox.HelpRole)
    box.exec()
    chosen = box.clickedButton()
    return {restart: 'restart', stop: 'shutdown', revert: 'revert', last: 'chat'}.get(chosen, '')


def act(choice):
    """What a button of the error window does. A program that cannot be started is said in the log and the process still ends: the error window never loops."""
    arguments = arguments_without_reason(sys.argv[1:])
    try:
        if choice == 'restart':
            start_detached([sys.executable, sys.argv[0]] + arguments + [REASON_SWITCH, 'restart after an error'])
        elif choice == 'revert':
            start_detached([sys.executable, str(REVERT)] + arguments)
        elif choice == 'chat':
            start_detached([sys.executable, str(REVERT), CHAT_SWITCH])         # the revert program's own last-resort path: it imports nothing of Zygote, so it works when Zygote's own code is what is broken
    except OSError as error:
        write(f'The {choice} button could not start its program: {error}')
    if CRASH_FILE is not None:
        CRASH_FILE.write(f'--- ended by the error window: {choice} {datetime.datetime.now().astimezone().isoformat(timespec="seconds")}\n')
        CRASH_FILE.flush()
    os._exit(0 if choice != 'shutdown' else 1)


def report(kind, error, trace, where=''):
    """Z 2.20.25.66 (Luis, from a crash that left only the word OverflowError): the text of ONE error, always with where it happened. An error that arrives with no traceback (it was raised from native code, or the
    traceback was stripped) says so and records where it was CAUGHT: this thread and the stack that called the hook."""
    text = ''.join(traceback.format_exception(kind, error, trace))
    if trace is None or 'Traceback' not in text:
        who = threading.current_thread().name
        text += f'No traceback came with this error. It was caught in thread "{who}"{where} at:\n' + ''.join(traceback.format_stack()[:-1])
    return text


def thread_hook(arguments):
    """threading.excepthook: an error in a worker thread was never written anywhere (Zygote has no console). It goes to the log with its thread's name. No window: a window may only be made by the main thread
    (a window made elsewhere is one way to the Windows COM error 0x8001010e)."""
    name = arguments.thread.name if arguments.thread is not None else '?'
    write(f'Error in thread "{name}":\n' + report(arguments.exc_type, arguments.exc_value, arguments.exc_traceback, f' (raised in thread "{name}")'))


def unraisable_hook(arguments):
    """sys.unraisablehook: an error that could not be raised (in a destructor, a callback of native code) is written, never lost."""
    detail = f'{arguments.err_msg}: {arguments.object!r}' if arguments.err_msg else repr(arguments.object)
    write(f'Unraisable error ({detail})\n' + report(arguments.exc_type, arguments.exc_value, arguments.exc_traceback))


def ended_clean():
    """atexit: a run that ends by its own exit says so in crash.log. A run with no such line (before the next '--- started') was killed or crashed."""
    if CRASH_FILE is not None and not CRASH_FILE.closed:
        CRASH_FILE.write(f'--- ended {datetime.datetime.now().astimezone().isoformat(timespec="seconds")}\n')
        CRASH_FILE.flush()


def hook(kind, error, trace):
    """sys.excepthook, the big catch (Z 2.20.25.51, Luis): log the error ONCE, show ONE window (Restart / Shut down / Revert) and do what the button says.
    An error that arrives while the window is up is not shown again and not written again."""
    global WINDOW_UP
    if WINDOW_UP:
        return
    WINDOW_UP = True
    text = report(kind, error, trace)
    path = write(text)
    if sys.__excepthook__ is not None and sys.stderr is not None:
        sys.__excepthook__(kind, error, trace)
    try:
        choice = ask(path, text) if threading.current_thread() is threading.main_thread() else ''      # a window only from the main thread
    except Exception:                                         # nothing more can be done here; the log already has it
        choice = ''
    WINDOW_UP = False
    if choice:
        act(choice)


def trim_crash_log(path=None, limit=None, keep=None):
    """At start (no timer): a crash log past the limit keeps its last `keep` bytes, beginning at a whole line, under one line that says what was cut. Returns True when it was cut."""
    path = Path(path or CRASH)
    limit, keep = limit or CRASH_LIMIT, keep or CRASH_KEEP
    try:
        size = path.stat().st_size
        if size <= limit:
            return False
        with open(path, 'rb') as source:
            source.seek(size - keep)
            tail = source.read().decode('utf-8', errors='replace')
        tail = tail.split('\n', 1)[-1]
        path.write_text(f'--- cut at start: the log was {size} bytes, only the last {keep} are kept\n{tail}', encoding='utf-8')
    except OSError:
        return False
    return True


def install():
    """Uncaught Python errors go to zygote_error.log; a NATIVE crash (no Python error at all, the process just dies) is written by faulthandler to crash.log, so a dead run leaves a log (Z 2.19.94)."""
    global CRASH_FILE
    sys.excepthook = hook
    threading.excepthook = thread_hook
    sys.unraisablehook = unraisable_hook
    atexit.register(ended_clean)
    try:
        CRASH.parent.mkdir(parents=True, exist_ok=True)
        trim_crash_log()
        trim_crash_log(LOG, LOG_LIMIT, LOG_KEEP)
        CRASH_FILE = open(CRASH, 'a', encoding='utf-8')
        CRASH_FILE.write(f'--- started {datetime.datetime.now().astimezone().isoformat(timespec="seconds")} {version()} reason: {start_reason()}\n')
        CRASH_FILE.flush()
        faulthandler.enable(file=CRASH_FILE, all_threads=True)
    except OSError:
        pass
