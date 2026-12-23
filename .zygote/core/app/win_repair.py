"""Z 2.20.25.44 (Luis): the Windows repair scan, a function of Setup (the rocket). Standard library only, so it runs before the environment exists.

A project that came from another computer (a clone, a copied folder) can hold that computer's absolute paths: an environment whose pyvenv.cfg names a Python that is not here (or the
Windows Store alias, or a path with a stray quote), launchers that name a drive and a folder. The only two places a project may name this computer are the variables ZYGOTE_LOCATION and
ZYGOTE_PYTHON. This scan names every other place it finds. What it can rebuild it rebuilds (a dead environment is deleted and built again by Setup); what it cannot rebuild it names, and
changes nothing. A file that is locked is named in words and the scan goes on. Pressed by the person (Setup), never automatic. Windows first; the same function ports to MacOS and Linux."""
import os
import re
from pathlib import Path

SKIP = {'.git', 'Libs', 'node_modules', '__pycache__', 'test_files', 'downloads'}   # folders that are never part of the project's own setup
MAX_DEPTH = 5
DRIVE_PATH = re.compile(r'(?<![A-Za-z0-9_])[A-Za-z]:\\[A-Za-z0-9_][^\s"\'<>|]*')           # C:\Users\... (a drive letter and a folder name)
LAUNCHER_SUFFIXES = {'.bat', '.cmd', '.ps1'}
PATH_KEYS = ('home', 'executable', 'base-executable', 'base-prefix')


def cfg_values(config):
    """The key = value lines of a pyvenv.cfg as a dict (a file that cannot be read is a loud error of the caller)."""
    found = {}
    for line in Path(config).read_text(encoding='utf-8', errors='replace').splitlines():
        if '=' in line:
            key, value = line.split('=', 1)
            found[key.strip()] = value.strip()
    return found


def cfg_problem(config):
    """None when the environment's pyvenv.cfg names a Python that is here; else the plain words of why not: a path with a quote in it, the Windows Store alias, or a path that is not on this computer."""
    values = cfg_values(config)
    for key in PATH_KEYS:
        value = values.get(key)
        if not value:
            continue
        if '"' in value or "'" in value:
            return f'{key} is {value}, a path with a stray quote in it'
        if 'windowsapps' in value.lower():
            return f'{key} is {value}, the Windows Store alias (Zygote never uses anything built in from Microsoft)'
        if key in ('home', 'executable') and not Path(value).exists():
            return f'{key} is {value}, which is not on this computer'
    return None


def walk(root):
    """Every file of the project's own setup places, depth limited, never into SKIP folders. Yields Path."""
    root = Path(root)
    base = len(root.parts)
    for folder, names, files in os.walk(root):
        names[:] = [name for name in names if name not in SKIP]
        if len(Path(folder).parts) - base >= MAX_DEPTH:
            names[:] = []
        for name in files:
            yield Path(folder) / name


def find_environments(root):
    """[(environment folder, reason)] for every pyvenv.cfg of the project whose Python is not usable here."""
    found = []
    for path in walk(root):
        if path.name == 'pyvenv.cfg':
            try:
                reason = cfg_problem(path)
            except OSError as error:
                reason = f'its pyvenv.cfg could not be read ({error})'
            if reason:
                found.append((path.parent, reason))
    return found


def find_absolute_paths(root):
    """[(file, first absolute path)] in the project's launchers (.bat, .cmd, .ps1). Only named: this scan never edits a launcher it did not make."""
    found = []
    for path in walk(root):
        if path.suffix.lower() in LAUNCHER_SUFFIXES and not (path.parent.parent / 'pyvenv.cfg').is_file():     # Z 2.20.25.47: the activate files a venv writes itself (Scripts\\activate.bat) are Python's, not the project's
            try:
                match = DRIVE_PATH.search(path.read_text(encoding='utf-8', errors='replace'))
            except OSError:
                continue
            if match:
                found.append((path, match.group(0)))
    return found


POSIX_PATH = re.compile(r'(?:^|[\s"\'=])(/(?:usr|home|opt|etc|var|Users|mnt|tmp)/[^\s"\'<>|]*)')      # /home/x/..., /Users/x/... typed into a command


def find_command_paths(root):
    """Z 2.20.25.46 (Luis): [(command file, first absolute path)] in the command files of the project (commands\\*.json and .zygote\\commands\\*.json). A token in angle brackets (<vflow_path>, <file>) is not a path and is never named: only a literal
    drive path or a literal system folder typed into the "command" is. A file that is not valid JSON is named by the loud error of the command loader, not here."""
    import json
    found = []
    for folder in (Path(root) / 'commands', Path(root) / '.zygote' / 'commands'):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob('*.json')):
            try:
                command = str(json.loads(path.read_text(encoding='utf-8')).get('command', ''))
            except (OSError, ValueError, AttributeError):
                continue
            plain = re.sub(r'<[^<>]*>', '', command)
            match = DRIVE_PATH.search(plain) or POSIX_PATH.search(plain)
            if match:
                found.append((path, match.group(1) if match.re is POSIX_PATH else match.group(0)))
    return found


def empty_first(path):
    """Empty the file in place, then delete it if that works. Returns 'deleted' or 'emptied' (a file that is open elsewhere stays, empty: as good as none). OSError when it cannot even be emptied."""
    path = Path(path)
    with open(path, 'w', encoding='utf-8'):
        pass
    try:
        path.unlink()
    except OSError:
        return 'emptied'
    return 'deleted'


def remove_tree(folder):
    """Delete a folder with everything in it. A locked file is named and skipped; the rest goes. Returns the list of words for each file that stayed."""
    stayed = []
    folder = Path(folder)
    for here, names, files in os.walk(folder, topdown=False):
        for name in files:
            path = Path(here) / name
            try:
                path.unlink()
            except OSError as error:
                stayed.append(f'{path} could not be removed ({error}); it is in use')
        for name in names:
            try:
                (Path(here) / name).rmdir()
            except OSError:
                pass                                       # not empty because a file in it stayed: that file is already named
    try:
        folder.rmdir()
    except OSError:
        pass
    return stayed


def repair(root):
    """The scan and the repair. Returns the lines for the Log, one thing per line. A dead environment is removed (it is built again straight after)."""
    lines = []
    problems = find_environments(root)
    for env, reason in problems:
        lines.append(f'Found a dead Python environment: {env} ({reason}). Removing it; Zygote builds it again.')
        for stayed in remove_tree(env):
            lines.append(stayed)
        lines.append(f'{env} {"is gone" if not Path(env).exists() else "still has files (named above); Setup will say if the environment cannot be built"}.')
    for path, found in find_absolute_paths(root):
        lines.append(f'{path} names {found}, an absolute path. Zygote only names it: use ZYGOTE_LOCATION or ZYGOTE_PYTHON there.')
    if not problems and len(lines) == 0:
        lines.append('Windows repair scan: no dead environment and no absolute path in the launchers.')
    return lines
