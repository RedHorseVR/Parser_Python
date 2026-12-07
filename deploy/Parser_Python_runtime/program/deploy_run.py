"""Start script of a Deploy package (hand-written; Zygote copies this file into the package, it is never generated). Standard library only.

The package's exe unpacks the <project>_home folder and runs this file with the Python it found. This file reads deploy.json (data written by Deploy:
name, entry, args, requirements, window) and then
  - no requirements: starts the program with this same Python, nothing is built;
  - requirements: makes the folder's own environment (.venv) when it is missing, was made on another computer, or the requirements changed, installs them
    there, and starts the program with that environment's Python.
While the environment is built a small window (Tk, standard library) shows each step and pip's own lines; it stays open when a step fails. It starts the program in the folder it was started from (its own files are found from this file's place) and hands it every argument it received (a file dropped on the shortcut), then ends; it never waits for it. A failure is said in a window and in this folder's deploy_error.log, never silently skipped.
"""
import hashlib
import json
import os
import platform
import subprocess
import sys
import venv
from pathlib import Path

HOME = Path(__file__).resolve().parent
STARTED_IN = Path.cwd()                                    # where the person started it from: the program runs here, its own files are found from HOME
SETTINGS = HOME / 'deploy.json'
ENV = HOME / '.venv'
RECORD = ENV / 'INSTALLED.json'
ERROR_LOG = HOME / 'deploy_error.log'
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class DeployError(RuntimeError):
    """A step that cannot go on; its words are what the person reads."""


class Settings:
    """What Deploy wrote into deploy.json."""

    def __init__(self, path=SETTINGS, home=HOME):                # Z 2.19.126.21: `home` = the program folder these settings belong to (another deployment's, for its clean removal)
        if not Path(path).is_file():
            raise DeployError(f'{path} is missing: this folder is not a complete package.')
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        self.name = data['name']
        self.entry = data['entry']
        self.args = list(data.get('args', []))
        self.requirements = data.get('requirements', '')
        self.window = bool(data.get('window', True))
        self.command = data.get('command', '')                   # the name typed in a console (the start file Deploy copied under that name)
        self.icon = data.get('icon', '')                         # the program's icon (a .ico beside deploy.json), for the shortcuts
        self.file_icon = data.get('file_icon', '')                 # the icon of the files the program opens (file.ico beside deploy.json)
        self.file_extension = data.get('file_extension', '')       # '.vfc': the file type the icon goes on (empty: none)
        self.open_with = list(data.get('open_with', []))           # the program names Windows shows for that file type (start.bat ...)
        self.version = data.get('version', '')                   # the program's version, for the setup panel's header
        self.copyright = data.get('notice', '')                   # the project's copyright notice (Deploy writes it as `notice`), for the header
        self.zygote_version = (data.get('built_with') or {}).get('zygote', '')     # the Zygote that built this package (Deploy writes built_with.zygote)
        self.gate = bool(data.get('gate', False))                  # True: the environment is built only by setup (deploy_setup.py), never by a start
        if not (Path(home) / self.entry).is_file():
            raise DeployError(f'The program {self.entry} is not in {home}.')
        if self.requirements and not (Path(home) / self.requirements).is_file():
            raise DeployError(f'The requirements file {self.requirements} is not in {home}.')


class Progress:
    """Says what the first-run build is doing: a plain console line, always. When a display and Tk are there, also a window with a title, a scrolling box of the steps and a
    Close button that works only at the end. Nothing here starts a process or a timer: the build loop calls `say`, and `say` lets the window redraw."""

    def __init__(self, title):
        self.title = title
        self.window = None
        self.box = None
        self.button = None
        self.closed = False
        try:
            import tkinter
            self.window = tkinter.Tk()
            self.window.title(self.title)
            self.window.geometry('760x380')
            self.window.protocol('WM_DELETE_WINDOW', self.ignore_close)
            self.box = tkinter.Text(self.window, wrap='word', state='disabled', height=16)
            scroll = tkinter.Scrollbar(self.window, command=self.box.yview)
            self.box.configure(yscrollcommand=scroll.set)
            self.button = tkinter.Button(self.window, text='Close', state='disabled', command=self.close, width=12)
            self.button.pack(side='bottom', pady=6)
            scroll.pack(side='right', fill='y')
            self.box.pack(side='left', fill='both', expand=True)
            self.window.update()
        except Exception:                                  # no Tk or no display: the console lines are the status
            self.window = None

    def ignore_close(self):
        """The window's own X does nothing while the build runs (closing it would hide the work, not stop it)."""
        if self.button is not None and str(self.button['state']) == 'normal':
            self.close()

    def say(self, line):
        print(line)
        if self.window is None or self.closed:
            return
        self.box.configure(state='normal')
        self.box.insert('end', line.rstrip() + '\n')
        self.box.see('end')
        self.box.configure(state='disabled')
        self.window.update()

    def finish(self, text, wait):
        """The last line. wait: the window stays until Close is pressed (a failure); otherwise it closes by itself."""
        self.say(text)
        if self.window is None or self.closed:
            return
        if wait:
            self.button.configure(state='normal')
            self.window.mainloop()
        self.close()

    def close(self):
        if self.window is not None and not self.closed:
            self.closed = True
            self.window.destroy()


class Environment:
    """The folder's own Python environment (.venv): built when it is not there or no longer fits, otherwise used as it is."""

    def __init__(self, requirements_file):
        self.requirements_file = HOME / requirements_file

    @staticmethod
    def python_path():
        return ENV / ('Scripts' if os.name == 'nt' else 'bin') / ('python.exe' if os.name == 'nt' else 'python')

    def wanted(self):
        return hashlib.sha256(self.requirements_file.read_bytes()).hexdigest()

    def stale_reason(self, strict=False):
        """None when the environment fits; else the sentence that says why it is built (again). strict (setup): the Python version must be the one the environment was built with
        (a start only needs the same system: it runs the environment's own Python)."""
        if not RECORD.is_file():
            return 'The environment was never built here.'
        made = json.loads(RECORD.read_text(encoding='utf-8'))
        if made.get('system') and made['system'] != platform.system():
            return f'The environment was built on {made["system"]}, this computer is {platform.system()}.'
        if strict and made.get('python') and made['python'].split('.')[:2] != sys.version.split()[0].split('.')[:2]:
            return f'The environment was built with Python {made["python"]}, this computer runs Python {sys.version.split()[0]}.'
        if not self.python_path().is_file():
            return 'The environment has no Python of its own.'
        config = ENV / 'pyvenv.cfg'
        for line in config.read_text(encoding='utf-8').splitlines() if config.is_file() else []:
            if line.split('=')[0].strip() == 'home' and not Path(line.split('=', 1)[1].strip()).is_dir():
                return 'The Python this environment was made from is not on this computer.'
        if json.loads(RECORD.read_text(encoding='utf-8')).get('requirements_sha256') != self.wanted():
            return 'The requirements changed.'
        return None

    def build(self, progress):
        """Make .venv and install the requirements. One child at a time (ensurepip, then pip); no console window opens for them. `progress.say` gets every step and every line they print."""
        progress.say(f'Making the environment in {ENV}')
        if ENV.exists():
            for child in ENV.iterdir():
                self.remove(child)
        venv.EnvBuilder(with_pip=False).create(ENV)
        progress.say('Installing pip')
        self.run([str(self.python_path()), '-m', 'ensurepip', '--upgrade', '--default-pip'], progress)
        progress.say(f'Installing the packages in {self.requirements_file.name} (the first run takes a few minutes)')
        self.run([str(self.python_path()), '-m', 'pip', 'install', '-r', str(self.requirements_file)], progress)
        progress.say('Recording the environment')

    def record(self):
        RECORD.write_text(json.dumps({'requirements_sha256': self.wanted(), 'python': sys.version.split()[0], 'system': platform.system(), 'made': ['.venv']}, indent=2) + '\n', encoding='utf-8')

    @staticmethod
    def remove(path):
        import shutil
        shutil.rmtree(path) if path.is_dir() else path.unlink()

    @staticmethod
    def run(command, progress):
        """One child, read line by line so the window can show each line as it comes. A failure carries the end of what it printed."""
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=NO_WINDOW)
        tail = []
        for line in child.stdout:
            progress.say(line)
            tail = (tail + [line])[-25:]
        if child.wait() != 0:
            raise DeployError(f'{" ".join(command[1:4])} failed:\n{"".join(tail)[-1500:]}')


class Starter:
    """Starts the program and WAITS for it (Z 2.19.126.41, Luis: a launcher always blocks). It returns the program's exit code. A caller that does not want to wait starts the launcher as its own
    separate process and ignores the code; a launcher that does not wait could never be made to wait (no polling, no watching for a file)."""

    def __init__(self, settings, python, given=()):
        self.settings = settings
        self.python = Path(python)
        self.given = list(given)                           # what the start file was given (a dropped file, a typed path): passed on whole, after the Deploy arguments

    def program_python(self):
        """A program with a window starts without a console (pythonw); one without a window keeps its own console (python)."""
        if self.settings.window and os.name == 'nt' and self.python.with_name('pythonw.exe').is_file():
            return self.python.with_name('pythonw.exe')
        return self.python

    def start(self):
        flags = 0 if self.settings.window else getattr(subprocess, 'CREATE_NEW_CONSOLE', 0)
        command = [str(self.program_python()), str(HOME / self.settings.entry)] + self.settings.args + self.given
        child = subprocess.Popen(command, cwd=str(STARTED_IN), creationflags=flags)
        return child.wait()                                  # the exit code of the program itself, passed on whole


def say_failure(error):
    """Why it stopped: in deploy_error.log, in the console, and in a window when there is a window system."""
    import traceback
    ERROR_LOG.write_text(f'{error}\n\n' + ''.join(traceback.format_exception(type(error), error, error.__traceback__)), encoding='utf-8')       # Z 2.19.126.14: the whole trace is kept in the log
    print(f'Stopped: {error}', file=sys.stderr)
    if getattr(error, 'shown', False):
        return
    try:
        import tkinter
        from tkinter import messagebox
        window = tkinter.Tk()
        window.withdraw()
        messagebox.showerror('Could not start', f'{error}\n\n(Also written to {ERROR_LOG})')
        window.destroy()
    except ImportError:
        pass


def run(given=()):
    """Check, build when needed, start, WAIT. `given`: the arguments the start file received. Returns the exit code of the program (Z 2.19.126.41)."""
    settings = Settings()
    python = sys.executable
    if settings.requirements:
        environment = Environment(settings.requirements)
        reason = environment.stale_reason()
        if reason and settings.gate:
            raise DeployError(f'Run setup first ({reason}) Windows: setup.bat. Linux: setup.sh. Mac: setup.command.')
        if reason:
            python = build_with_window(environment, settings, reason)
        else:
            python = environment.python_path()
    return Starter(settings, python, given).start()


def build_with_window(environment, settings, reason):
    """The first-run build with its status window. A failure is said in the window (it stays until Close) and raised again, so the failure is also written to deploy_error.log."""
    progress = Progress(f'Setting up {settings.name} (first run only)')
    progress.say(f'{reason} It is built now.')
    try:
        environment.build(progress)
        environment.record()
    except Exception as error:
        progress.finish(f'Stopped: {error}', True)
        error.shown = True                                 # the window said it: no second box
        raise
    progress.finish('Done. Starting the program.', False)
    return environment.python_path()


def main():
    try:
        return run(sys.argv[1:])                    # the program's own exit code (0 = it finished well)
    except Exception as error:                      # the top of the program: every failure is said, never silent
        say_failure(error)
        return 1


if __name__ == '__main__':
    sys.exit(main())
