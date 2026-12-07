"""Setup script of a Deploy package (hand-written; Zygote copies this file into the package's program folder, it is never generated). Standard library only.

setup.bat / setup.sh / setup.command run this file and nothing else. It reads deploy.json (written by Deploy), looks at what this computer already has and builds only what
is missing:
  - no requirements: nothing to build, it says so.
  - the environment (.venv) fits this system and Python: left alone, it says so.
  - it was never built: built now.
  - it differs (another system, another Python, other requirements, its Python gone): it says "The environment must be updated for this system", asks (the answer must be y; anything else, or
    just Enter, cancels and changes nothing), removes what setup built before (only .venv, listed in its own record) and builds it again.
  - a step fails (a package that is not available here): it names the package's failure, the system and the reason, removes the half-built environment, keeps the log in deploy_error.log and
    stops with an error. No skipping, no swapping.
ONE panel for all of it (Z 2.19.126.26; Tk, plain console questions when there is no Tk): a header (icon, name, version, copyright, "Built with Zygote"), the ticks, and a small read-only console that
shows the environment's steps, what each tick did and last the summary with the project's SETUP_NOTES. Nothing is done before Continue. The ticks offer the steps that make the program easy to start:
  - a shortcut next to the runtime folder (outside it) and one at the top of the runtime folder (beside setup), both ticked; one on the desktop, unticked;
  - the program's name on the PATH, so typing the name and its arguments works in any new console (Windows: the user PATH in the registry; Linux and Mac: a link in ~/.local/bin);
  and, for anything an earlier setup made that is found on this computer, ONE tick that removes all of it (ticked). The shortcuts remember where this folder is: moved folder = run setup again.
It never installs Python and never touches the program's files. It starts no process of its own for the shortcuts or the PATH (the Windows shortcut is written through COM, in this process).
"""
import ctypes
import importlib.util
import json
import os
import platform
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deploy_run as run  # noqa: E402

PROJECT_SETUP_REL = ('app_tree', 'setup')                                     # where the PROJECT keeps its own setup: <that folder>/<system folder>/project_setup.py (hand-written by the project; it travels when dependencies.json lists the folder)
SYSTEM_FOLDERS = {'Windows': 'Win11', 'Linux': 'Linux', 'Darwin': 'MacOS'}    # platform.system() -> the project's folder of that system
PROJECT_SETUP_FILE = 'project_setup.py'
SETUP_NOTES_FILE = 'SETUP_NOTES.txt'                                          # Z 2.19.126.21: the project's last-minute words for this system, one stable name in every system folder; shown as it is
PROJECT_SETUP_KEY = 'project'                                                  # a step of the folder of THIS system has the key 'project:<its own key>'
ROOT_SETUP_KEY = 'all'                                                         # Z 2.19.126.38: a step of the root layer (every system) has the key 'all:<its own key>'
PROJECT_SETUP_JSON = 'project_setup.json'                                      # Z 2.19.126.38: beside project_setup.py in the root and in every system folder; hand-written: which script, and the tools it SUGGESTS
SETUP_JSON_KEYS = ('script', 'suggest')                                        # any other name in it stops setup, said (a typo is never ignored)
ICONS_KEY = 'icons'                                                           # Z 2.19.126.12: Zygote's own baseline, from deploy.json (Windows)
ICON_CACHE_KEY = 'icon_cache'
CACHE_NOTE = 'Your screen goes black for a second while Windows redraws, and open folder windows close.'
MOVED_WARNING = 'If you move this folder, run setup again, because the shortcuts remember where it was.'


def ask(question):
    """One question on the console. Only an explicit y (or yes) is a yes: Enter is No."""
    print(question)
    try:
        answer = input('Type y and Enter to go on, anything else cancels: ')
    except EOFError:
        return False
    return answer.strip().lower() in ('y', 'yes')


def start_name(command):
    """The launcher of this system: the program's name in capitals (VFLOW.bat, VFLOW.command, VFLOW.sh). Deploy named them so; there is no start.bat any more."""
    return command.upper() + {'Windows': '.bat', 'Darwin': '.command'}.get(platform.system(), '.sh')


def start_path(command):
    """The launcher of this system, as the person types it."""
    return ('program\\' if platform.system() == 'Windows' else 'program/') + start_name(command)


class Guid(ctypes.Structure):
    """A COM identifier (only used on Windows)."""
    _fields_ = [('a', ctypes.c_uint32), ('b', ctypes.c_uint16), ('c', ctypes.c_uint16), ('d', ctypes.c_ubyte * 8)]


class Windows:
    """What only Windows has, in this process (no child process): the .lnk through COM, the user PATH in the registry, the desktop folder."""
    CLSID_SHELL_LINK = '{00021401-0000-0000-C000-000000000046}'
    IID_SHELL_LINK = '{000214F9-0000-0000-C000-000000000046}'
    IID_PERSIST_FILE = '{0000010B-0000-0000-C000-000000000046}'

    @staticmethod
    def desktop():
        from ctypes import wintypes
        buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buffer)           # CSIDL_DESKTOPDIRECTORY
        return Path(buffer.value)

    @staticmethod
    def guid(text):
        one = uuid.UUID(text)
        return Guid(one.time_low, one.time_mid, one.time_hi_version, (ctypes.c_ubyte * 8)(*one.bytes[8:]))

    @classmethod
    def call(cls, pointer, index, *arguments):
        """One method of a COM interface by its place in the table; a failing HRESULT raises OSError (said, never skipped)."""
        table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        prototype = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *[kind for kind, _value in arguments])
        return prototype(table[index])(pointer, *[value for _kind, value in arguments])

    @classmethod
    def write_link(cls, link, target, start_in, icon=None):
        """Write one .lnk: target, start-in folder, icon, minimized (the console of start.bat does not stay in the way). An arguments dropped on it reach start.bat."""
        ole32 = ctypes.windll.ole32
        ole32.CoInitialize(None)
        shell = ctypes.c_void_p()
        text = ctypes.c_wchar_p
        ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        ole32.CoCreateInstance.restype = ctypes.HRESULT
        ole32.CoCreateInstance(ctypes.byref(cls.guid(cls.CLSID_SHELL_LINK)), None, 1, ctypes.byref(cls.guid(cls.IID_SHELL_LINK)), ctypes.byref(shell))
        persist = ctypes.c_void_p()
        cls.call(shell, 0, (ctypes.c_void_p, ctypes.byref(cls.guid(cls.IID_PERSIST_FILE))), (ctypes.c_void_p, ctypes.byref(persist)))
        cls.call(shell, 20, (text, str(target)))                                         # SetPath
        cls.call(shell, 9, (text, str(start_in)))                                        # SetWorkingDirectory
        if icon:
            cls.call(shell, 17, (text, str(icon)), (ctypes.c_int, 0))                    # SetIconLocation
        cls.call(shell, 15, (ctypes.c_int, 7))                                           # SetShowCmd: minimized
        cls.call(persist, 6, (text, str(link)), (ctypes.c_int, 1))                       # IPersistFile.Save
        cls.call(persist, 2)                                                             # Release
        cls.call(shell, 2)

    @staticmethod
    def user_path():
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
            try:
                return winreg.QueryValueEx(key, 'Path')[0]
            except FileNotFoundError:
                return ''

    @classmethod
    def set_user_path(cls, value):
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, 'Path', 0, winreg.REG_EXPAND_SZ, value)
        result = ctypes.c_long()
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, 'Environment', 2, 5000, ctypes.byref(result))      # WM_SETTINGCHANGE: new consoles see it


    PROGRAM_KEY = 'Software\\Classes\\Applications\\{name}\\DefaultIcon'      # HKCU: no administrator rights; Windows keeps one icon per PROGRAM name (the extension's UserChoice cannot be edited)

    @classmethod
    def set_program_icon(cls, program_names, icon):
        """The icon of the files that open with these program names (start.bat, VFC2000.EXE ...). The icon path is written ABSOLUTE (a relative one does not work). In this process,
        through the registry: no child process. Windows is told once that associations changed, so Explorer redraws without a restart where it can."""
        import winreg
        icon = str(Path(icon).resolve())
        for name in program_names:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, cls.PROGRAM_KEY.format(name=name), 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, '', 0, winreg.REG_SZ, icon)
        cls.associations_changed()
        return f'Icon {icon} set for {", ".join(program_names)}'

    @classmethod
    def program_icon(cls, name):
        """The icon path now set for a program name, or None."""
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cls.PROGRAM_KEY.format(name=name)) as key:
                return winreg.QueryValueEx(key, '')[0]
        except FileNotFoundError:
            return None

    @classmethod
    def remove_program_icon(cls, program_names):
        """Take the icon of these program names away again (only the DefaultIcon key setup made)."""
        import winreg
        for name in program_names:
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, cls.PROGRAM_KEY.format(name=name))
            except FileNotFoundError:
                pass
        cls.associations_changed()
        return f'Icon removed for {", ".join(program_names)}'

    @classmethod
    def rebuild_icon_cache(cls):
        """FLAGGED EXCEPTION (DOCTRINE: no child processes without a proposal; no platform-specific code without asking; Luis approved both by voice, 2026-12-04). Windows keeps its cached icons and
        only a cleared slate shows a new one. Four child processes, once, and only when the person left this step ticked and pressed Continue: taskkill and explorer.exe (the shell restarts,
        open folder windows close, other programs stay open), ie4uinit. The cache files are deleted in this process. A failure is said in the sentence this returns, never skipped silently."""
        local = Path(os.environ['LOCALAPPDATA'])
        said = []
        cls.run_child(['taskkill', '/f', '/im', 'explorer.exe'], said)
        for place, pattern in ((local, 'IconCache.db'), (local / 'Microsoft' / 'Windows' / 'Explorer', 'iconcache_*.db'), (local / 'Microsoft' / 'Windows' / 'Explorer', 'thumbcache_*.db')):
            for one in place.glob(pattern):
                try:
                    one.unlink()
                except OSError as error:
                    said.append(f'{one.name} could not be deleted ({error.strerror or error})')
        cls.run_child(['ie4uinit.exe', '-show'], said)
        cls.run_child(['explorer.exe'], said, wait=False)
        return 'Icon cache rebuilt (the screen went black once)' + (': ' + '; '.join(said) if said else '')

    @staticmethod
    def run_child(words, said, wait=True):
        try:
            if wait:
                subprocess.run(words, check=False, capture_output=True, timeout=30)
            else:
                subprocess.Popen(words)
        except (OSError, subprocess.SubprocessError) as error:
            said.append(f'{words[0]} did not run ({error})')

    @staticmethod
    def associations_changed():
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)               # SHCNE_ASSOCCHANGED


class Layer:
    """Z 2.19.126.38: ONE folder of the project's setup: the root (app_tree/setup, for every system) or the folder of this system (app_tree/setup/Win11, Linux, MacOS). Both run the same way:
    the folder's project_setup.py (steps, make, remove, called in this process), its SETUP_NOTES.txt and its project_setup.json (the script's name, and the tools it SUGGESTS: a name, a link, how;
    nothing is ever downloaded or installed from it). `prefix` is the start of the key of its steps, so a press is answered by the layer that offered it."""

    def __init__(self, folder, prefix, home):
        self.folder = Path(folder)
        self.prefix = prefix
        self.home = Path(home)

    def config(self):
        """The folder's project_setup.json as a dict ({} when it is not there). A file that cannot be read, is not an object, has an unknown name or a bad item stops setup, said."""
        path = self.folder / PROJECT_SETUP_JSON
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError) as error:
            raise run.DeployError(f'The setup file {path} could not be read: {error}') from error
        if not isinstance(data, dict):
            raise run.DeployError(f'The setup file {path} must hold one JSON object.')
        unknown = [name for name in data if name not in SETUP_JSON_KEYS]
        if unknown:
            raise run.DeployError(f'The setup file {path}: "{unknown[0]}" is not a known name (known: {", ".join(SETUP_JSON_KEYS)}).')
        script = data.get('script', PROJECT_SETUP_FILE)
        if not isinstance(script, str) or not script or Path(script).name != script:
            raise run.DeployError(f'The setup file {path}: "script" must be the plain name of a file in the same folder.')
        for one in data.get('suggest', []):
            if not isinstance(one, dict) or not one.get('name') or not one.get('url') or set(one) - {'name', 'url', 'how'}:
                raise run.DeployError(f'The setup file {path}: each item of "suggest" is {{"name", "url"}} and optionally "how".')
        return data

    def file(self):
        return self.folder / self.config().get('script', PROJECT_SETUP_FILE)

    def there(self):
        return self.file().is_file()

    def module(self):
        """The folder's script, loaded in this process (no child process). It must have steps(home), make(key, home) and remove(key, home) (nothing else is passed; the file uses its own registry).
        steps returns [{'key', 'label', 'ticked', 'found'}, ...] (optional 'note': one plain line shown beside the tick); make and remove return one sentence. A file that cannot be loaded or lacks one of the three stops setup, said."""
        spec = importlib.util.spec_from_file_location('project_setup', self.file())
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception as error:
            raise run.DeployError(f'The project setup {self.file()} could not be loaded: {error}') from error
        for need in ('steps', 'make', 'remove'):
            if not hasattr(module, need):
                raise run.DeployError(f'The project setup {self.file()} has no {need}.')
        return module

    def call(self, name, *arguments):
        """One call into the script; a failure inside it says which file and which of the three functions, so it is never mistaken for Zygote's own."""
        try:
            return getattr(self.module(), name)(*arguments)
        except run.DeployError:
            raise
        except Exception as error:
            raise run.DeployError(f'The project setup {self.file()} stopped in {name}: {error}') from error

    def steps(self):
        out = []
        for one in self.call('steps', self.home):
            missing = [name for name in ('key', 'label', 'ticked', 'found') if name not in one]
            if missing:
                raise run.DeployError(f'The project setup {self.file()}: a step has no {missing[0]}.')
            label = f"{one['label']}  ({one['note']})" if one.get('note') else one['label']
            out.append({'key': f"{self.prefix}:{one['key']}", 'label': label, 'ticked': bool(one['ticked']), 'remove': False, 'found': bool(one['found'])})
        return out

    def notes(self):
        """The folder's SETUP_NOTES.txt as it is: plain UTF-8, never parsed, never reworded. '' when the file is not there."""
        path = self.folder / SETUP_NOTES_FILE
        if not path.is_file():
            return ''
        try:
            return path.read_text(encoding='utf-8').strip()
        except (OSError, UnicodeError) as error:
            raise run.DeployError(f'The setup notes {path} could not be read: {error}') from error

    def suggestions(self):
        """The tools this folder SUGGESTS, one plain line each: the name, the link, and how when it has one. Only said; nothing is downloaded or installed."""
        return [f"{one['name']}: {one['url']}" + (f" ({one['how']})" if one.get('how') else '') for one in self.config().get('suggest', [])]


class Steps:
    """The steps the panel offers and what each one does on this system. `home` is the program folder, `runtime` the folder around it. Each step is
    {'key', 'label', 'ticked', 'remove'}; `make` and `remove` do one and return the sentence that says what happened."""

    def __init__(self, settings, home=None, windows=Windows):
        self.settings = settings
        self.home = Path(home or run.HOME)
        self.runtime = self.home.parent
        self.system = platform.system()
        self.windows = windows
        self.command = settings.command or settings.name
        self.icon = self.home / settings.icon if getattr(settings, 'icon', '') and (self.home / settings.icon).is_file() else None

    # -- the project's own setup: the root layer (every system) and the folder of this system, both app_tree/setup (Z 2.19.126.38: one Layer class for both)
    def project_folder(self):
        return self.home.joinpath(*PROJECT_SETUP_REL) / SYSTEM_FOLDERS.get(self.system, self.system)

    def os_layer(self):
        return Layer(self.project_folder(), PROJECT_SETUP_KEY, self.home)

    def root_layer(self):
        return Layer(self.home.joinpath(*PROJECT_SETUP_REL), ROOT_SETUP_KEY, self.home)

    def layer_of(self, key):
        """The layer that offered this step key (None for Zygote's own keys)."""
        for layer in (self.root_layer(), self.os_layer()):
            if key.startswith(layer.prefix + ':'):
                return layer
        return None

    def project_file(self):
        return self.os_layer().file()

    def project_steps(self):
        """The root layer's steps first (they apply everywhere), then the folder of this system's."""
        out = []
        for layer in (self.root_layer(), self.os_layer()):
            if layer.there():
                out += layer.steps()
        return out

    def project_notes(self):
        """The root's notes and then this system's, each as they are ('' when neither is there)."""
        return '\n\n'.join(text for text in (self.root_layer().notes(), self.os_layer().notes()) if text)

    def project_suggestions(self):
        """Z 2.19.126.38: the tools the project SUGGESTS (root first, then this system), one line each; '' when there are none. Setup only says them."""
        lines = self.root_layer().suggestions() + self.os_layer().suggestions()
        return 'Suggested tools (nothing is installed by setup):\n' + '\n'.join('  ' + line for line in lines) if lines else ''

    def project_there(self):
        return self.os_layer().there()

    def project_note(self):
        """The sentence for a project that has a setup folder but nothing for this system ('' when it has none at all or has one for this system)."""
        if self.project_folder().parent.is_dir() and not self.project_there():
            return f'The project has no setup for this system ({SYSTEM_FOLDERS.get(self.system, self.system)}).'
        return ''

    # -- where things go
    def link_suffix(self):
        return '.lnk' if self.system == 'Windows' else '.desktop'

    def link_place(self, key):
        """The shortcut file of this step."""
        name = f'{self.settings.name}{self.link_suffix()}'
        if key == 'link_beside':
            return self.runtime.parent / name
        if key == 'link_top':
            return self.runtime / name
        return self.desktop() / name

    def desktop(self):
        return self.windows.desktop() if self.system == 'Windows' else Path(os.path.expanduser('~')) / 'Desktop'

    def link_possible(self):
        return self.system in ('Windows', 'Linux')

    def command_file(self):
        """The launcher Deploy named for the program in capitals (VFLOW.bat / VFLOW.sh / VFLOW.command): what typing the name runs, and the target of the shortcuts."""
        return self.home / (self.command.upper() + {'Windows': '.bat', 'Darwin': '.command'}.get(self.system, '.sh'))

    def bin_link(self):
        return Path(os.path.expanduser('~')) / '.local' / 'bin' / self.command

    # -- what is there now
    def path_there(self):
        if self.system == 'Windows':
            wanted = os.path.normcase(str(self.home))
            return any(os.path.normcase(part.strip().rstrip('\\')) == wanted for part in self.windows.user_path().split(';') if part.strip())
        return self.bin_link().is_symlink()

    def path_possible(self):
        return self.system in ('Windows', 'Linux', 'Darwin') and self.command_file().is_file()

    def steps(self):
        out = []
        if self.link_possible():
            out += [self.make_step('link_beside', f'Shortcut "{self.settings.name}" next to the runtime folder ({self.runtime.parent})', True),
                    self.make_step('link_top', f'Shortcut "{self.settings.name}" at the top of the runtime folder (beside setup)', True),
                    self.make_step('link_desktop', f'Shortcut "{self.settings.name}" on the desktop', False)]
        if self.path_possible():
            out.append(self.make_step('path', f'Put "{self.command}" on the PATH: typing {self.command} and its arguments works in any NEW console', True))
        out += self.baseline_steps()
        out += self.project_steps()
        for one in list(out):
            if one['found']:
                out.append({'key': one['key'], 'label': f'REMOVE: {one["label"]} (found on this computer)', 'ticked': False, 'remove': True, 'found': True})
        return out

    # -- Z 2.19.126.12: Zygote's own baseline (Windows): the icon of the files the program opens, from deploy.json (file_extension, open_with, file_icon), and the icon cache
    def baseline_possible(self):
        return (self.system == 'Windows' and bool(self.settings.file_extension) and bool(self.settings.open_with) and bool(self.settings.file_icon)
                and (self.home / self.settings.file_icon).is_file())

    def baseline_steps(self):
        if not self.baseline_possible():
            return []
        icon = self.home / self.settings.file_icon
        shown = all(self.windows.program_icon(name) == str(icon.resolve()) for name in self.settings.open_with)
        return [{'key': ICONS_KEY, 'label': f'Show the program\'s icon on its {self.settings.file_extension} files in Windows', 'ticked': True, 'remove': False, 'found': shown},
                {'key': ICON_CACHE_KEY, 'label': f'Rebuild the icon cache so the icons show now  ({CACHE_NOTE})', 'ticked': True, 'remove': False, 'found': False}]

    def make_step(self, key, label, ticked):
        found = self.path_there() if key == 'path' else self.link_place(key).exists()
        return {'key': key, 'label': label, 'ticked': ticked, 'remove': False, 'found': found}

    # -- doing
    def make(self, key):
        layer = self.layer_of(key)
        if layer:
            return layer.call('make', key.split(':', 1)[1], self.home)
        if key == ICONS_KEY:
            return self.windows.set_program_icon(self.settings.open_with, self.home / self.settings.file_icon)
        if key == ICON_CACHE_KEY:
            return self.windows.rebuild_icon_cache()
        if key == 'path':
            return self.make_path()
        place = self.link_place(key)
        place.parent.mkdir(parents=True, exist_ok=True)
        if self.system == 'Windows':
            self.windows.write_link(place, self.command_file(), self.runtime, self.icon)
        else:
            place.write_text(f'[Desktop Entry]\nType=Application\nName={self.settings.name}\nExec=sh "{self.command_file()}" %F\nPath={self.runtime}\nTerminal=true\n', encoding='utf-8')
            place.chmod(0o755)
        return f'Shortcut {place}'

    def make_path(self):
        if self.system == 'Windows':
            parts = [part for part in self.windows.user_path().split(';') if part.strip()]
            if not self.path_there():
                parts.append(str(self.home))
                self.windows.set_user_path(';'.join(parts))
            return f'PATH: {self.home} (new consoles; one that is already open does not see it)'
        link = self.bin_link()
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.is_symlink() or link.exists():
            link.unlink()
        os.symlink(self.command_file(), link)
        return f'PATH: {link} (make sure ~/.local/bin is on your PATH)'

    def remove(self, key):
        layer = self.layer_of(key)
        if layer:
            return layer.call('remove', key.split(':', 1)[1], self.home)
        if key == ICONS_KEY:
            return self.windows.remove_program_icon(self.settings.open_with)
        if key == 'path':
            if self.system == 'Windows':
                wanted = os.path.normcase(str(self.home))
                parts = [part for part in self.windows.user_path().split(';') if part.strip() and os.path.normcase(part.strip().rstrip('\\')) != wanted]
                self.windows.set_user_path(';'.join(parts))
                return f'Removed {self.home} from the PATH'
            if self.bin_link().is_symlink():
                self.bin_link().unlink()
            return f'Removed {self.bin_link()}'
        place = self.link_place(key)
        if place.exists():
            place.unlink()
        return f'Removed shortcut {place}'


REMOVE_LABEL = 'Remove the old icons, shortcuts and PATH entries of an earlier setup (found on this computer)'      # Z 2.19.126.26: ONE tick for every removal (before: one tick for each)


def split_removals(steps):
    """(the steps that make something, the removals of what an earlier setup left). The panels show the first as ticks and the second as one tick."""
    return [one for one in steps if not one['remove']], [one for one in steps if one['remove']]


class ConsolePanel:
    """No Tk: the same steps as plain questions. Enter takes the default shown in the brackets. The removals are ONE question, default yes."""

    def __init__(self):
        self.header = {}

    def choose(self, title, steps):
        picked = []
        makes, removals = split_removals(steps)
        for one in makes:
            answer = input(f'{one["label"]}? [{"Y/n" if one["ticked"] else "y/N"}] ').strip().lower()
            if answer in ('y', 'yes') or (answer == '' and one['ticked']):
                picked.append((one['key'], one['remove']))
        if removals:
            answer = input(f'{REMOVE_LABEL}? [Y/n] ').strip().lower()
            if answer in ('', 'y', 'yes'):
                picked = [(one['key'], True) for one in removals] + picked
        return picked

    def progress(self, title):
        return None                                           # the environment step uses its own plain console lines

    def show(self, title, text):
        pass                                                  # main() prints the closing text on the console


class TkPanel:
    """ONE window for the whole setup (Z 2.19.126.26). A header: the program's icon, its name and version, its copyright and "Built with Zygote <version>". Below it the ticks of what setup may do; the removals of an
    earlier setup are one tick, ticked. Below that a small read-only console: the environment's steps, what each tick did, and last the summary with the project's SETUP_NOTES. Continue starts the work (nothing is
    done before it), Cancel closes, and after the work the same button row has one Close. No timer, no second window."""

    def __init__(self, title):
        import tkinter
        self.tk = tkinter
        self.window = tkinter.Tk()
        self.window.title(title)
        self.window.geometry('820x640')
        self.window.protocol('WM_DELETE_WINDOW', self.close_pressed)
        self.header = {}
        self.picked = None
        self.boxes = []
        self.remove_box = None
        self.removals = []
        self.decision = tkinter.StringVar(value='')
        self.working = False
        self.console = None
        self.continue_button = None
        self.cancel_button = None
        self.picture = None

    def build_header(self):
        tk, info = self.tk, self.header
        frame = tk.Frame(self.window)
        frame.pack(fill='x', padx=12, pady=(10, 4))
        icon = self.load_icon(info.get('icon'))
        if icon is not None:
            self.picture = icon
            tk.Label(frame, image=icon).pack(side='left', padx=(0, 12))
        words = tk.Frame(frame)
        words.pack(side='left', fill='x')
        tk.Label(words, text=info.get('name', ''), font=('TkDefaultFont', 18, 'bold'), anchor='w').pack(fill='x')
        for key in ('version', 'copyright'):
            if info.get(key):
                tk.Label(words, text=info[key], anchor='w').pack(fill='x')
        if info.get('built_with'):
            tk.Label(self.window, text=info['built_with'], anchor='w').pack(fill='x', padx=14)

    def load_icon(self, path):
        """The program's icon for the header, and for the window when it can be. Pillow is optional: without it the header has no picture (said nowhere, nothing depends on it)."""
        if not path or not Path(path).is_file():
            return None
        try:
            self.window.iconbitmap(str(path))
        except Exception:
            pass
        try:
            from PIL import Image, ImageTk
            picture = Image.open(path)
            picture = picture.resize((48, 48))
            return ImageTk.PhotoImage(picture)
        except Exception:
            return None

    def choose(self, title, steps):
        tk = self.tk
        self.build_header()
        tk.Label(self.window, text='Tick what setup may do on this computer. Nothing is done until you press Continue.', anchor='w', wraplength=780, justify='left').pack(fill='x', padx=12, pady=(8, 4))
        makes, self.removals = split_removals(steps)
        for one in makes:
            variable = tk.BooleanVar(value=one['ticked'])
            tk.Checkbutton(self.window, text=one['label'], variable=variable, anchor='w', justify='left', wraplength=760).pack(fill='x', padx=18, pady=1)
            self.boxes.append((one, variable))
        if self.removals:
            self.remove_box = tk.BooleanVar(value=True)
            tk.Checkbutton(self.window, text=REMOVE_LABEL, variable=self.remove_box, anchor='w', justify='left', wraplength=760).pack(fill='x', padx=18, pady=1)
        row = tk.Frame(self.window)
        row.pack(side='bottom', pady=8)
        self.continue_button = tk.Button(row, text='Continue', width=14, command=self.accept)
        self.continue_button.pack(side='left', padx=8)
        self.cancel_button = tk.Button(row, text='Cancel', width=14, command=self.cancel)
        self.cancel_button.pack(side='left', padx=8)
        self.console = tk.Text(self.window, wrap='word', state='disabled', height=12)
        self.console.pack(side='bottom', fill='both', expand=True, padx=12, pady=(4, 4))
        self.window.wait_variable(self.decision)
        return self.picked

    def accept(self):
        self.picked = [(one['key'], True) for one in self.removals] if self.remove_box is not None and self.remove_box.get() else []
        self.picked += [(one['key'], one['remove']) for one, variable in self.boxes if variable.get()]
        self.working = True
        self.continue_button.configure(state='disabled')
        self.cancel_button.configure(state='disabled')
        self.decision.set('go')

    def cancel(self):
        self.picked = None
        self.decision.set('cancel')
        self.window.destroy()

    def close_pressed(self):
        """The window's own X: before Continue it is Cancel; while the work runs it does nothing (closing would hide the work, not stop it); after the work it is Close."""
        if self.working:
            return
        if self.picked is None and self.decision.get() == '':
            self.cancel()
        else:
            self.window.destroy()

    def say(self, line):
        print(line)
        if self.console is None:
            return
        self.console.configure(state='normal')
        self.console.insert('end', line.rstrip() + '\n')
        self.console.see('end')
        self.console.configure(state='disabled')
        self.window.update()

    def ask(self, question):
        from tkinter import messagebox
        return messagebox.askyesno(self.window.title(), question, parent=self.window)

    def progress(self, title):
        return PanelProgress(self)

    def show(self, title, text):
        self.working = False
        self.say('')
        self.say(text)
        self.cancel_button.configure(text='Close', state='normal', command=self.window.destroy)
        self.window.wait_window()


class PanelProgress:
    """What the environment step talks to when the panel is one window: `say` and `finish` write into the panel's console (the shape of run.Progress)."""

    def __init__(self, panel):
        self.panel = panel

    def say(self, line):
        self.panel.say(line)

    def finish(self, line, failed):
        self.panel.say(line)


def make_panel(title):
    try:
        return TkPanel(title)
    except Exception:                                         # no Tk or no display: the console questions
        return ConsolePanel()


def environment_step(settings, ask_question, progress=None):
    """The environment (see the top). Returns the sentence of what happened, or None when the person cancelled the replacement."""
    if not settings.requirements:
        return f'{settings.name} needs no packages: nothing to build.'
    environment = run.Environment(settings.requirements)
    reason = environment.stale_reason(strict=True)
    if reason is None:
        return 'The environment already fits this computer. Nothing was changed.'
    if run.RECORD.is_file():
        if not ask_question(f'The environment must be updated for this system. {reason}\nThe old environment ({run.ENV}) is removed and built again. Your program files are not touched.'):
            return None
    progress = progress or run.Progress(f'Setting up {settings.name}')
    progress.say(f'{reason} It is built now.')
    try:
        environment.build(progress)
        environment.record()
    except Exception as error:
        if run.ENV.exists():                                  # nothing half-built stays: only what setup made is removed
            for child in run.ENV.iterdir():
                run.Environment.remove(child)
            run.ENV.rmdir()
        message = f'{error}\n\nThis system: {platform.system()}, Python {sys.version.split()[0]}. The environment was removed; nothing is half-built.'
        progress.finish(f'Stopped: {message}', True)
        error.shown = True
        raise run.DeployError(message) from error
    progress.finish('Done.', False)
    return 'The environment was built.'


def summary(steps, done, environment):
    """The plain words at the end: what was made and how to use it."""
    lines = [environment]
    lines += done
    made = {one[0] for one in steps.done_log}
    if 'path' in made:
        lines.append(f'Type {steps.command} and its parameters in a NEW console to start the program.')
    if made & {'link_beside', 'link_top', 'link_desktop'}:
        lines.append('Double-click a shortcut to start the program, or drag a file onto it.')
        lines.append(MOVED_WARNING)
    if steps.project_note():
        lines.append(steps.project_note())
    if steps.project_suggestions():
        lines.append(steps.project_suggestions())
    if steps.project_notes():
        lines.append(steps.project_notes())                   # last, after Zygote's own lines: the project's words, whole
    if not (made or done):
        lines.append(f'Start the program with {start_path(steps.command)}.')
    return '\n'.join(lines)


def header_info(settings, home):
    """What the panel's header shows, all of it from deploy.json (written by Deploy): the program's icon, name, version, copyright, and the line saying what built it. Empty items are left out."""
    icon = Path(home or run.HOME) / settings.icon if settings.icon else None
    return {'icon': str(icon) if icon is not None and icon.is_file() else '', 'name': settings.name, 'version': f'Version {settings.version}' if settings.version else '',
            'copyright': settings.copyright, 'built_with': f'Built with Zygote {settings.zygote_version}' if settings.zygote_version else ''}


def setup(ask_question=ask, panel=None, home=None, windows=Windows):
    """Returns the closing text (setup showed it already). Raises DeployError when a step cannot go on. ONE panel for all of it (Z 2.19.126.26): the ticks first, then (after Continue) the environment,
    the ticked steps and the summary, all written into the panel's console."""
    settings = run.Settings()
    steps = Steps(settings, home, windows)
    offered = steps.steps()
    steps.done_log = []
    title = f'Set up {settings.name}'
    panel = panel or make_panel(title)
    panel.header = header_info(settings, home)
    question = getattr(panel, 'ask', ask_question) if ask_question is ask else ask_question
    chosen = panel.choose(title, offered)
    if chosen is None:
        return 'Cancelled. Nothing was changed.'
    try:
        result = environment_step(settings, question, panel.progress(title))
        if result is None:
            text = 'Cancelled. Nothing was changed.'
            panel.show(title, text)
            return text
        sentences = []
        for key, remove in chosen:
            sentences.append(steps.remove(key) if remove else steps.make(key))
            steps.done_log.append((key, remove, sentences[-1]))
        if not chosen:
            text = '\n'.join(line for line in (result, 'Nothing was ticked: no shortcut and no PATH entry were made.', steps.project_note(), steps.project_suggestions()) if line)
            panel.show(f'{settings.name} is set up', text)
            return text
        steps.done_log = [one for one in steps.done_log if not one[1]]
        text = summary(steps, sentences, result)
        panel.show(f'{settings.name} is set up', text)
        return text
    except Exception as error:                                # the panel says it too (it is open); main() says it on the console
        panel.show(f'{settings.name} stopped', f'Stopped: {error}')
        raise


def clean_removal(program, windows=Windows):
    """Z 2.19.126.21: before Deploy deletes an earlier deployment, undo what its setup wrote OUTSIDE its folder (registry entries, shortcuts, the PATH entry). `program` is that
    deployment's program folder (it is still there). Every step that reports found is removed: the project's own first (its file inside that folder), then Zygote's own. A removal that
    fails is said and the next one goes on (nothing is skipped silently). Returns the sentences. Runs only after the person said yes to Deploy's question."""
    said = []
    program = Path(program)
    try:
        settings = run.Settings(program / 'deploy.json', program)
        steps = Steps(settings, program, windows)
        offered = [one for one in steps.steps() if one['found'] and not one['remove']]
    except Exception as error:                                 # the old program's own files cannot be read: said, and the delete goes on
        return [f'The earlier setup in {program} could not be listed, so nothing it wrote outside the folder was removed: {error}']
    offered.sort(key=lambda one: steps.layer_of(one['key']) is None)      # the project's steps first (root and system), then Zygote's own
    for one in offered:
        try:
            said.append(steps.remove(one['key']))
        except Exception as error:
            said.append(f'Could not remove "{one["label"]}": {error}')
    return said


def main():
    try:
        print(setup())
    except Exception as error:                                # the top of the program: every failure is said, never silent
        run.say_failure(error)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
