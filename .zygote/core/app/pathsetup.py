"""The `zygote` command: Setup puts it on the user's PATH, and a Zygote that was moved puts it back (standard library only; runs before the environment exists).

The command is the folder .zygote\\bin of one Zygote (zygote.cmd on Windows, zygote on Linux). It holds NO path: it finds its own folder when it runs.
The PATH entry is the one place where Zygote's location is written, because the PATH is how a computer finds a command. Nothing else stores it.

    add(root)    Setup: put root's .zygote\\bin on the user's PATH (Windows: the user's Environment key; Linux: a link in ~/.local/bin).
    heal(root)   Every start: when the PATH names a Zygote folder that is no longer there (the folder was moved) and this one is not on the PATH yet,
                 replace the stale entry with this one. Returns the sentence for the Log, or None when nothing was stale. A second live copy is never taken over.
"""
import os
import sys
from pathlib import Path

BIN = Path('.zygote') / 'bin'
ENV_LOCATION = 'ZYGOTE_LOCATION'                          # Z 2.20.17: the two user variables every project shortcut names (Windows); core.py reads these names from here
ENV_PYTHON = 'ZYGOTE_PYTHON'                              # Z 2.20.25.45 (Luis): each variable names ONE file. ZYGOTE_PYTHON is python.exe (a setup rocket runs it: its words show)
ENV_PYTHONW = 'ZYGOTE_PYTHONW'                            # and ZYGOTE_PYTHONW is pythonw.exe (a shortcut runs it: no console window)
WINDOWS = os.name == 'nt'
COMMAND = 'zygote.cmd' if WINDOWS else 'zygote'
REOPEN = 'Close and reopen any terminal that is open: it still has the old PATH.'


def bin_dir(root):
    return Path(root) / BIN


# ---- the user's PATH -------------------------------------------------------------------------------------------------------------------
def read_raw_path():
    """Z 2.20.25.87: the user's PATH exactly as the registry holds it (Windows: HKCU\\Environment\\Path, %VARIABLES% not filled in, quotes kept). '' when there is none."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
        try:
            text, _ = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            text = ''
    return text


def read_path():
    """The user's own PATH, as a list of folders (Windows: HKCU\\Environment\\Path, not the system part)."""
    if not WINDOWS:
        return [str(link_file().parent)] if link_file().is_symlink() or link_file().exists() else []
    return [part for part in read_raw_path().split(';') if part]


def read_raw_machine_path():
    """Z 2.20.25.87: the system PATH as the registry holds it (read only, never written here)."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment') as key:
        try:
            text, _ = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            text = ''
    return text


def machine_path():
    """Z 2.20.25.82: the system part of the PATH (Windows: HKLM\\...\\Environment\\Path), as a list; empty elsewhere."""
    if not WINDOWS:
        return []
    return [part for part in read_raw_machine_path().split(';') if part]


def fresh_path():
    """Z 2.20.25.82 (Luis): the PATH a NEW terminal would get right now: the system part, then the user's part, with %VARIABLES% filled in. A prompt Zygote opens uses this, so a folder added with Add to path
    works in the very next prompt, without restarting Zygote. Windows only (None elsewhere: the prompt keeps Zygote's own environment)."""
    if not WINDOWS:
        return None
    return ';'.join(os.path.expandvars(part) for part in machine_path() + read_path())


def add_folder(folder):
    """Z 2.20.25.82 (Luis, Add to path): put `folder` on the user's PATH (Windows only). Returns True when it was added, False when it was already there. Other systems: loud, nothing changed."""
    if not WINDOWS:
        raise RuntimeError('Add to path is built for Windows only so far; Linux and Mac are asked before they are built.')
    folder = str(folder)
    entries = read_path()
    if any(same(one, folder) for one in entries):
        return False
    write_path(entries + [folder])
    return True


# ---- Add to path cleans the user PATH (Z 2.20.25.87, Luis) ---------------------------------------------------------------------------------
USER_FOLDER = '.zygote_user'                              # Z 2.20.25.87: Zygote's own folder in the user's profile, outside every project
PATH_BACKUP = 'user_path_backup.txt'                      # stable name: the PATH as it was before the last cleaning


def path_entries(text):
    """The folders of a PATH text: stray quote marks taken out (an entry written as "C:\\a;C:\\b;" becomes two), empty parts dropped."""
    return [part.strip() for part in text.replace('"', '').split(';') if part.strip()]


def path_key(folder):
    return os.path.normcase(os.path.normpath(os.path.expandvars(str(folder))))


def holds_project(folder):
    """A folder that holds .zygote is the root of a Zygote project: an old Add to path left it on the PATH."""
    return (Path(os.path.expandvars(str(folder))) / '.zygote').is_dir()


def clean_plan(text, machine_text, keep_folder, is_dir=os.path.isdir, holds=holds_project):
    """What cleaning the user PATH `text` would do. Returns (keep, drop): keep is the list of entries that stay (the quote marks gone), drop a list of (entry, why).
    Taken out: a folder listed twice (the first stays), a folder already in the system PATH `machine_text`, a folder that is not there (deleted, or a drive that is not connected),
    a project root (it holds .zygote). Never taken out: `keep_folder` (the launcher folder being added now), the launcher folder of any other project (it holds no .zygote and it is there)
    and Zygote's own .zygote\\bin entry. Pure: it reads nothing but the folders it is asked about."""
    system = {path_key(one) for one in path_entries(machine_text)}
    wanted = path_key(keep_folder) if keep_folder else None
    seen = set()
    keep = []
    drop = []
    for entry in path_entries(text):
        key = path_key(entry)
        folder = os.path.expandvars(entry)
        why = ''
        if key in seen:
            why = 'listed twice'
        elif key == wanted or is_zygote_bin(entry):
            why = ''
        elif key in system:
            why = 'already in the system PATH'
        elif not is_dir(folder):
            why = 'folder is not there'
        elif holds(folder):
            why = 'old project root (it holds .zygote)'
        if why:
            drop.append((entry, why))
        else:
            seen.add(key)
            keep.append(entry)
    return keep, drop


def plan_add(folder):
    """Z 2.20.25.87: what Add to path would do, read now, changing nothing: {'old': raw user PATH, 'keep': entries that stay, 'drop': [(entry, why)], 'add': True when `folder` is not on the PATH yet,
    'backup': where the old value is saved first}. Windows only; elsewhere loud."""
    if not WINDOWS:
        raise RuntimeError('Add to path is built for Windows only so far; Linux and Mac are asked before they are built.')
    old = read_raw_path()
    keep, drop = clean_plan(old, read_raw_machine_path(), folder)
    present = any(path_key(one) == path_key(folder) for one in keep)
    return {'old': old, 'keep': keep, 'drop': drop, 'folder': str(folder), 'add': not present, 'backup': str(user_folder() / PATH_BACKUP)}


def user_folder():
    return Path.home() / USER_FOLDER


def apply_plan(plan):
    """Z 2.20.25.87: writes what plan_add showed, after the person said yes. The old value is saved FIRST (a failed save stops everything, nothing is written to the PATH), then the new PATH is written and
    the registry is read again. Returns the words for the Log: what was removed, whether the folder is in the registry now, how long the value is."""
    if not plan['drop'] and not plan['add'] and ';'.join(plan['keep']) == plan['old']:
        return [f"{plan['folder']} is already on your user PATH and nothing needed cleaning: nothing was changed."]
    backup = Path(plan['backup'])
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(plan['old'], encoding='utf-8')
    entries = plan['keep'] + ([plan['folder']] if plan['add'] else [])
    write_path(entries)
    after = read_raw_path()
    there = any(path_key(one) == path_key(plan['folder']) for one in path_entries(after))
    lines = []
    if plan['add']:
        lines.append(f"Added {plan['folder']} to your user PATH.")
    if plan['drop']:
        lines.append(f"Removed {len(plan['drop'])} entries from your user PATH (the old value is saved in {backup}):")
        lines += [f'  {entry}   <- {why}' for entry, why in plan['drop']]
    lines.append(f"The registry now holds {len(path_entries(after))} entries, {len(after)} characters; the launcher folder is {'in it' if there else 'NOT in it (something is wrong: look at the Log)'}.")
    lines.append(REOPEN)
    return lines


def write_path(entries):
    if not WINDOWS:
        raise RuntimeError('The PATH of a Linux user is not written as a list; Linux uses a link (see add and heal).')
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, 'Path', 0, winreg.REG_EXPAND_SZ, ';'.join(entries))
    announce()


def announce():
    """Tell the running Windows that the environment changed (new terminals see it)."""
    import ctypes
    result = ctypes.c_long()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, 'Environment', 2, 5000, ctypes.byref(result))


# ---- the two variables of the shortcuts (Z 2.20.17) --------------------------------------------------------------------------------------
def python_path(root, windowless=False):
    """Zygote's own Python in its environment (.venv for a deployed folder): python.exe, or pythonw.exe when windowless. Raises when it is not there."""
    root = Path(root)
    env = root / '.venv' if (root / 'deploy.json').is_file() else root / '.zygote' / 'env'
    path = env / 'Scripts' / ('pythonw.exe' if windowless else 'python.exe')
    if not path.is_file():
        raise RuntimeError(f'{path} was not found. Run the setup for your system first (the setup folder) so that Zygote builds its environment.')
    return path


def wanted_variables(root):
    """The three values this Zygote would write: its folder, its python.exe and its pythonw.exe."""
    return {ENV_LOCATION: str(Path(root).resolve()), ENV_PYTHON: str(python_path(root).resolve()), ENV_PYTHONW: str(python_path(root, True).resolve())}


def read_variable(name):
    """One of the user's variables as Windows holds it (Windows only; None when it is not set)."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
        try:
            return winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            return None


def write_variable(name, value):
    """Z 2.20.25.88 (Luis, Add environment variable): ONE user variable written for this user (HKCU\\Environment), then Windows is told. Windows only; elsewhere loud, nothing written."""
    if not WINDOWS:
        raise RuntimeError('Add environment variable is built for Windows only so far; nothing was written.')
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(value))
    announce()


def variables_current(root):
    """True when both variables hold what this Zygote would write now. Other systems: True (they have no such variables yet)."""
    if not WINDOWS:
        return True
    return all(read_variable(name) is not None and same(read_variable(name), value) for name, value in wanted_variables(root).items())


def set_variables(root):
    """ONE press of Setup (the person's authorization): write ZYGOTE_LOCATION, ZYGOTE_PYTHON and ZYGOTE_PYTHONW for this user, in this process (no setx, no batch file), then tell Windows.
    Returns the sentence for the Log. Windows only for now: another system says so and writes nothing."""
    if not WINDOWS:
        return 'The Zygote variables (ZYGOTE_LOCATION, ZYGOTE_PYTHON, ZYGOTE_PYTHONW) are written on Windows only for now; nothing was written here.'
    import winreg
    values = wanted_variables(root)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_SET_VALUE) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    announce()
    return f'{ENV_LOCATION} = {values[ENV_LOCATION]}, {ENV_PYTHON} = {values[ENV_PYTHON]} and {ENV_PYTHONW} = {values[ENV_PYTHONW]} are set for this user. {REOPEN} Shortcuts may need a sign-out and sign-in first.'


def link_file():
    return Path.home() / '.local' / 'bin' / 'zygote'


def same(first, second):
    return os.path.normcase(os.path.normpath(str(first))) == os.path.normcase(os.path.normpath(str(second)))


def is_zygote_bin(entry):
    """An entry that looks like the command folder of some Zygote (whether or not it still exists)."""
    parts = Path(entry).parts
    return len(parts) >= 2 and parts[-2:] == ('.zygote', 'bin')


# ---- add and heal ----------------------------------------------------------------------------------------------------------------------
def add(root):
    """Put root's command on the PATH. Returns the sentence that says so. Raises when root has no command file."""
    folder = bin_dir(root)
    if not (folder / COMMAND).is_file():
        raise RuntimeError(f'{folder / COMMAND} is missing; this is not a complete Zygote folder.')
    if not WINDOWS:
        return add_link(folder)
    entries = read_path()
    kept = [entry for entry in entries if not same(entry, folder) and not (is_zygote_bin(entry) and not (Path(entry) / COMMAND).is_file())]
    write_path(kept + [str(folder)])
    return f'The command "zygote" now starts the Zygote in {Path(root)}. {REOPEN}'


def add_link(folder):
    link = link_file()
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to((folder / COMMAND).resolve())
    return f'The command "zygote" now starts the Zygote in {folder.parent.parent}. (It is a link at {link}; ~/.local/bin must be on your PATH.) {REOPEN}'


def heal(root):
    """The move check, at every start. Returns the sentence for the Log when a stale entry was replaced, else None (nothing stale, or no command at all:
    Setup is what adds the command the first time, and a second Zygote that is still there is left alone)."""
    folder = bin_dir(root)
    if not (folder / COMMAND).is_file():
        return None
    if not WINDOWS:
        link = link_file()
        if link.is_symlink() and not link.exists():
            link.unlink()
            return add_link(folder).replace('now starts', 'was moved; now starts', 1)
        return None
    entries = read_path()
    if any(same(entry, folder) for entry in entries):
        return None
    stale = [entry for entry in entries if is_zygote_bin(entry) and not (Path(entry) / COMMAND).is_file()]
    if not stale:
        return None
    write_path([entry for entry in entries if entry not in stale] + [str(folder)])
    return f'Zygote was moved: the command "zygote" pointed at {stale[0]}. It now points at {Path(root)}. {REOPEN}'


def registry_entries():
    """Windows: the folders of the system PATH and of the user's PATH as Windows holds them now (a program installed after this program started is in them
    and not in its own PATH). Empty on other systems."""
    if not WINDOWS:
        return []
    import winreg
    found = []
    for hive, name in ((winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'), (winreg.HKEY_CURRENT_USER, 'Environment')):
        try:
            with winreg.OpenKey(hive, name) as key:
                text, _ = winreg.QueryValueEx(key, 'Path')
        except OSError:
            continue
        found += [os.path.expandvars(part) for part in text.split(';') if part]
    return found


def find_command():
    """Where the PATH finds `zygote` right now (a folder), or None. Used by Setup's report."""
    import shutil
    found = shutil.which('zygote')
    return Path(found).resolve().parents[2] if found else None


def separate_copy_notice(root, found=None):
    """The sentence for the Log when the `zygote` command starts a DIFFERENT Zygote than this one (a test copy that a self-extracting package unpacked beside the
    real one), else None. `found` is where the command points (tests hand it in; a library lookup, no process). Nothing is changed."""
    found = find_command() if found is None else found
    if found is None or same(found, root):
        return None
    return (f'This Zygote ({Path(root)}) is a separate copy: the zygote command still starts the one in {Path(found)}. '
            f'When the test is over, delete this folder; to make this one the real Zygote instead, run the setup for your system in it (the setup folder).')


if __name__ == '__main__':
    print(heal(Path(__file__).resolve().parents[1]) or 'Nothing to heal.', file=sys.stderr)
