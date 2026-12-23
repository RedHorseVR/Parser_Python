"""Z 2.20.25.83 (Luis, Dec 21): the OS LAUNCHER of a project. A plain launcher script per system lives INSIDE the app folder, app/OS_launcher/<Windows|Linux|Mac>/<project name>.<bat|sh|command>, beside the code,
so someone who holds only the app folder reads a few plain lines and sees how the program starts (the project's own Python in app_tree/env, the requirements in app_tree/requirements.txt, the entry point).
Zygote writes it from the template in app/data (never typed by hand): Setup writes it first, and every Save in Project settings writes it again, so the entry point in it is always the one the settings say.
Run does not use it (Run reads the settings and starts the program as before). Add to path puts THIS folder on the PATH, so the project's name typed in a prompt starts the program.
WINDOWS ONLY SO FAR: Linux and Mac are asked before they are built (Luis); they say so, loudly, and write nothing.
FLAGGED EXCEPTIONS (Luis allowed them, with this reason: only the launcher knows which Python to start before any code runs): the Windows launcher has a few decisions (a first word that starts with -- runs in the prompt;
anything else starts with no console; a missing piece is named and nothing starts) and a banner of its values when it fails. It takes no other input. Zygote writes a script here (a launcher, not a pipeline)."""
from pathlib import Path

from functional import core, env_vars, os_open
from functional.core import ZygoteError

LAUNCHER_REL = 'app/OS_launcher'
FOLDERS = {'windows': 'Windows', 'linux': 'Linux', 'mac': 'Mac'}              # the subfolder of each system
SUFFIXES = {'windows': '.bat', 'linux': '.sh', 'mac': '.command'}
BUILT = ('windows',)                                                         # the systems whose launcher is written so far
TEMPLATE = Path(__file__).resolve().parents[1] / 'data' / 'os_launcher_windows.bat'
PYTHON_RUNNERS = ('python', 'pythonw', 'py', 'python3')                      # a runner of this family means a Python project: the launcher uses the project's own Python
ENV_REL = 'app_tree/env'
REQUIREMENTS_REL = 'app_tree/requirements.txt'


def env_python(project, kind=None):
    """The Python inside the project's own environment (app_tree/env) for this system: where it is expected, whether it is there or not."""
    kind = kind or os_open.system_kind()
    folder, name = ('Scripts', 'python.exe') if kind == 'windows' else ('bin', 'python')
    return core.clean_path(project) / ENV_REL / folder / name


def launcher_name(project):
    """The project's name for the launcher file: line two of VERSION.txt (the project's full name; the state's name when the file has none), safe for a file name, lower case (VFlow -> vflow). Never typed in code."""
    name = core.project_name_line(project) or core.project_name(project)
    return core.BAD_NAME_CHARACTERS.sub('_', name).strip(' .').replace(' ', '_').lower() or 'program'


def launcher_folder(project, kind=None):
    return core.clean_path(project) / LAUNCHER_REL / FOLDERS[kind or os_open.system_kind()]


def launcher_file(project, kind=None):
    kind = kind or os_open.system_kind()
    return launcher_folder(project, kind) / (launcher_name(project) + SUFFIXES[kind])


def variable_lines(project):
    """Z 2.20.25.85 (Luis): the project's variables as `set` lines for the launcher (this run only: the launcher has setlocal). The names and folders come from the Environment group (env_vars.values), never typed here.
    A folder inside the project is written from %ROOT% (the launcher stays valid when the project moves); a folder outside is this machine's path. A value with a character that would break the script is refused, never changed."""
    root = core.clean_path(project)
    lines = []
    for name, folder in env_vars.public_values(project).items():      # Z 2.20.25.88: a protected variable (a secret) is never written into the launcher
        if any(one in folder for one in '%"^!'):
            raise ZygoteError(f'The folder of {name} ({folder}) has a character (% " ^ !) that a Windows launcher cannot hold safely. Change the folder in Project settings, then save again.')
        try:
            inside = Path(folder).relative_to(root)
            value = '%ROOT%' + ('' if str(inside) == '.' else '\\' + str(inside).replace('/', '\\'))
        except ValueError:
            value = folder.replace('/', '\\')
        lines.append(f'set "{name}={value}"')
    return '\n'.join(lines)


def variable_echoes(project):
    """Z 2.20.25.97 (Luis, via the VFlow handoff): one `echo NAME  %NAME%` line per variable of variable_lines, same order, for the banner every console start prints (what the run uses is seen). Protected variables are not in the list, so a secret is never echoed."""
    return '\n'.join(f'echo {name:<14} %{name}%' for name in env_vars.public_values(project))


def launcher_text(project, entry):
    """The Windows launcher: the template with the project's name and entry point put in (one backslash path from the project root). A character that would break the script is refused, never changed."""
    if any(one in entry for one in '%"^!'):
        raise ZygoteError(f'The entry point {entry} has a character (% " ^ !) that a Windows launcher cannot hold safely. Rename the file, then save Project settings again.')
    try:
        text = TEMPLATE.read_text(encoding='utf-8')
    except OSError as error:
        raise ZygoteError(f'{TEMPLATE} is missing ({error}). It is the template of the Windows launcher; update the core.') from error
    return text.replace('@@VARIABLES@@', variable_lines(project)).replace('@@VARIABLE_ECHOES@@', variable_echoes(project)).replace('@@NAME@@', launcher_name(project) + '.bat').replace('@@ENTRY@@', entry.replace('/', '\\'))


def is_python_runner(runner):
    return Path(str(runner).replace('\\', '/')).stem.lower() in PYTHON_RUNNERS


def write_launchers(project):
    """Write the launcher of this system from the project's Runtime settings. Returns the sentence the Log says. Loud (ZygoteError, nothing written) when the system has no launcher built yet, when there is no entry point,
    or when the runner is not a Python one (other languages are asked before they are built). Zygote's own folder has none."""
    project = core.clean_path(project)
    kind = os_open.system_kind()
    if project == core.ZYGOTE_ROOT:
        return "Zygote's own folder has no OS launcher: nothing written."
    if kind not in BUILT:
        raise ZygoteError(f'The launcher for {FOLDERS[kind]} is not built yet (Windows first; Linux and Mac are asked before they are built). Nothing was written.')
    saved = core.run_settings(project, 'runtime')
    if not saved['entry']:
        raise ZygoteError('No launcher written: the Runtime settings have no entry point yet. Set one in Project settings, then save.')
    if not is_python_runner(saved['runner']):
        raise ZygoteError(f'No launcher written: the Runtime runner is {saved["runner"] or "empty"}. The launcher is built for Python runners (python, pythonw, py) so far; other languages are asked before they are built.')
    text = launcher_text(project, saved['entry'])
    path = launcher_file(project, kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\r\n') as handle:
        handle.write(text)
    kept = keep_out(project)
    return f'Launcher written: {path.relative_to(project).as_posix()} (starts {saved["entry"]}).' + (' ' + kept if kept else '')


def keep_out(project):
    """Z 2.20.25.85 (Luis): the launcher folder is machine-specific (paths of this computer), so it is out of Git (a line in the top .gitignore) and out of chatbot pushes (.zignore) from the first write: nobody ticks it by hand.
    Returns the sentence of what was added ('' when both were already there)."""
    project = core.clean_path(project)
    folder = project / LAUNCHER_REL
    said = []
    if core.set_zignore(project, folder, True):
        said.append('.zignore label')
    if core.set_gitignore(project, folder, True):
        said.append('line in .gitignore')
    return f'{LAUNCHER_REL} is kept out of chatbot pushes and Git (added: {", ".join(said)}).' if said else ''


def env_problem(project):
    """'' when the project's environment is there; else the plain sentence. The environment is app_tree/env with a Python in it, from app_tree/requirements.txt."""
    project = core.clean_path(project)
    if not (project / REQUIREMENTS_REL).is_file():
        return f'There is no {REQUIREMENTS_REL}: the project has no environment to build.'
    if not env_python(project).is_file():
        return f'The project environment is not built ({ENV_REL} has no Python). Run Setup (the setup rocket in the workbench).'
    return ''


def setup_needed(project):
    """The reasons Setup should run for this project, as sentences ([] when nothing is missing): the environment is not built (a requirements file is there and the environment has no Python), or the launcher of this system
    is not written (the Runtime settings have an entry point and this system's launcher is built). Zygote's own folder never asks. Only file checks: it starts nothing."""
    project = core.clean_path(project)
    if project == core.ZYGOTE_ROOT:
        return []
    reasons = []
    if (project / REQUIREMENTS_REL).is_file() and not env_python(project).is_file():
        reasons.append(f'the project environment ({ENV_REL}) is not built')
    kind = os_open.system_kind()
    if kind in BUILT and core.run_settings(project, 'runtime')['entry'] and not launcher_file(project, kind).is_file():
        reasons.append(f'the launcher ({launcher_file(project, kind).relative_to(project).as_posix()}) is not written')
    return reasons


def path_folder(project):
    """The folder Add to path puts on the PATH: this system's launcher folder, after the checks: the environment is built and the launcher is written. Loud with the reason and what to do (the PATH is never touched then)."""
    project = core.clean_path(project)
    kind = os_open.system_kind()
    if kind not in BUILT:
        raise ZygoteError('Add to path is built for Windows only so far. Linux and Mac are asked before they are built; nothing was changed.')
    problem = env_problem(project)
    if problem:
        raise ZygoteError(f'Add to path: {problem} Nothing was changed.')
    if not launcher_file(project, kind).is_file():
        raise ZygoteError(f'Add to path: the launcher {launcher_file(project, kind).relative_to(project).as_posix()} is not written. Run Setup, or save Project settings (both write it). Nothing was changed.')
    return str(launcher_folder(project, kind))
