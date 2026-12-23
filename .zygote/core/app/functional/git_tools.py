"""Git for the open project, in two ways the person chooses in Settings > Git settings…: TortoiseGit (its windows, the way Commit has always worked) or the command line git.
Everything here is one program started on one press of one menu entry (never by itself, never in a loop). No Qt. A missing program or a refused command raises
ZygoteError with the program's own words."""
import os
import re
import shutil
import subprocess
from pathlib import Path

from functional import core

PROGRAMS = ('tortoise', 'commandline')
DEFAULT_PROGRAM = 'tortoise'                                  # the way Commit worked before the choice existed
TORTOISE_PLACES = ('%ProgramFiles%', '%ProgramFiles(x86)%')
REMOTE = 'origin'                                             # the one remote Zygote sets (more can be added with git itself)
BAD_BRANCH = re.compile(r'[\s~^:?*\[\\]|\.\.|@\{|^-|^/|/$|\.$|\.lock$|//')


def program():
    """The chosen program ('tortoise' or 'commandline'); this computer's choice, kept in Zygote's own settings."""
    chosen = core.load_settings().get('git_program', DEFAULT_PROGRAM)
    if chosen not in PROGRAMS:
        raise core.ZygoteError(f'The saved Git program {chosen!r} is not one of {", ".join(PROGRAMS)}. Choose it again in Settings > Git settings….')
    return chosen


def set_program(chosen):
    if chosen not in PROGRAMS:
        raise core.ZygoteError(f'Git program must be one of {", ".join(PROGRAMS)}, not {chosen!r}.')
    core.save_setting('git_program', chosen)


def tortoise_path():
    found = shutil.which('TortoiseGitProc.exe')
    if found:
        return found
    for place in TORTOISE_PLACES:
        folder = os.path.expandvars(place)
        candidate = Path(folder) / 'TortoiseGit' / 'bin' / 'TortoiseGitProc.exe'
        if '%' not in folder and candidate.is_file():
            return str(candidate)
    raise core.ZygoteError('TortoiseGitProc.exe was not found. Install TortoiseGit, add its bin folder to PATH, or choose the command line git in Settings > Git settings….')


def git_path():
    found = shutil.which('git')
    if not found:
        raise core.ZygoteError('git was not found. Install Git for Windows (git-scm.com), or choose TortoiseGit in Settings > Git settings….')
    return found


def run(project, args, timeout=60, env=None):
    """One git command in the project. Returns its output; raises with git's own words when it refuses."""
    try:
        done = subprocess.run([git_path(), '-C', str(project)] + list(args), capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace',
                              env=None if env is None else dict(os.environ, **env))
    except subprocess.TimeoutExpired as error:               # Z 2.19.126.89 (Luis): never silent: a git that waits (a sign-in window, the network) says so when the time is up
        said = ''.join((one.decode('utf-8', 'replace') if isinstance(one, bytes) else (one or '')) for one in (error.stdout, error.stderr))
        raise core.ZygoteError(f'git {" ".join(args)} did not finish in {timeout} seconds and was stopped. It may be waiting for a sign-in window or the network. It said: {said.strip() or "nothing"}') from error
    except OSError as error:
        raise core.ZygoteError(f'git {" ".join(args)} could not be started ({error}). Program tried: {git_path()}') from error
    text = (done.stdout + done.stderr).strip()
    if done.returncode != 0:
        raise core.ZygoteError(f'git {" ".join(args)} said (exit {done.returncode}): {text or "nothing"}')
    return text


def tortoise_available():
    """True when TortoiseGitProc.exe can be found (Z 2.19.126.89: Tortoise is preferred for Push and Pull whenever it is there)."""
    try:
        tortoise_path()
    except core.ZygoteError:
        return False
    return True


def start_tortoise(project, command):
    """Open one TortoiseGit window (/command:NAME) on the project and let go of it: the window is the person's, Zygote does not wait for it."""
    subprocess.Popen([tortoise_path(), f'/command:{command}', f'/path:{project}'])


def check_branch_name(name):
    name = (name or '').strip()
    if not name or BAD_BRANCH.search(name):
        raise core.ZygoteError(f'{name!r} is not a usable branch name (no spaces, no ~ ^ : ? * [ \\ .., not starting with - or ending with / . or .lock).')
    return name


def new_branch(project, name):
    """Make the branch from where the project is now and switch to it. Command line git only (TortoiseGit opens its own Create Branch window instead)."""
    run(project, ['switch', '-c', check_branch_name(name)])


def branches(project):
    """Z 2.20.25.10: the local branch names (one git call)."""
    return [one.strip() for one in run(project, ['branch', '--format=%(refname:short)']).splitlines() if one.strip()]


def switch_branch(project, name):
    """Z 2.20.25.10 (Luis): switch to an existing branch (one git call; git refuses in its own words when changes would be lost)."""
    run(project, ['switch', check_branch_name(name)])


def commit_all(project, message):
    """Command line commit of everything in the project folder (new files too). Two git calls: add, then commit."""
    message = (message or '').strip()
    if not message:
        raise core.ZygoteError('A commit needs a message.')
    core.ensure_temp_ignored(project)
    run(project, ['add', '-A', '--', '.'])
    return run(project, ['commit', '-m', message])


def check_remote_name(project, remote):
    """Only a remote the repository already has (no arbitrary address: Z 2.20.25.43, Luis; that is what failed on Ada)."""
    if remote not in remotes(project):
        raise core.ZygoteError(f'{remote!r} is not a remote of this repository. Save the address in Git settings first (it becomes {REMOTE}).')
    return remote


def remotes(project):
    """The names of the remotes the repository has (one git call)."""
    return [one.strip() for one in run(project, ['remote']).splitlines() if one.strip()]


def remote_branches(project, remote):
    """The branch names the remote is known to have here (what the last fetch saw), without the remote's name in front (one git call)."""
    names = run(project, ['branch', '-r', '--format=%(refname:short)']).splitlines()
    prefix = remote + '/'
    return [one.strip()[len(prefix):] for one in names if one.strip().startswith(prefix) and not one.strip().endswith('/HEAD')]


def pull(project, remote=REMOTE, branch=''):
    """Z 2.19.126.80: bring the remote's commits in. One git call, fast-forward or a plain merge; it never asks in a terminal. A refusal is git's own words.
    Z 2.20.25.43: the remote and its branch can be chosen (a branch name empty = the current branch's own)."""
    if not remote_url(project):
        raise core.ZygoteError('No remote address is set. Set it in Git > Git settings….')
    check_remote_name(project, remote)
    args = ['pull', remote] + ([check_branch_name(branch)] if branch else [])
    return run(project, args, timeout=180, env={'GIT_TERMINAL_PROMPT': '0'})


def last_step(project):
    """What the last git step was, from git's own record of where HEAD has been (the reflog): {'entry', 'kind', 'what'}. Raises when there is no earlier place to go back to."""
    lines = run(project, ['reflog', '-n', '2', '--format=%gd|%h|%gs']).splitlines()
    if len(lines) < 2:
        raise core.ZygoteError('There is no earlier step to go back to: this repository has only one entry in its record.')
    entry, short, what = lines[0].split('|', 2)
    kind = 'commit' if what.startswith('commit') else 'checkout' if what.startswith('checkout') else 'other'
    return {'entry': entry, 'short': short, 'kind': kind, 'what': what}


def undo_words(step):
    if step['kind'] == 'commit':
        return f'Undo the commit "{step["what"]}": the commit goes away and its changes stay in your files (nothing in your files is lost).'
    if step['kind'] == 'checkout':
        return f'Go back to the place you were before: "{step["what"]}".'
    return (f'Undo "{step["what"]}": the project goes back to how it was before that step. Changes in your files that are not committed are LOST; '
            'files Git does not track (new, never added) stay.')


def undo_step(project, step):
    """Go back one step. A commit: soft (the changes stay). A checkout: back to the earlier place. Any other step (a pull, a merge, a reset): hard, back to the earlier state."""
    if step['kind'] == 'commit':
        return run(project, ['reset', '--soft', 'HEAD@{1}'])
    if step['kind'] == 'checkout':
        return run(project, ['switch', '-'])
    return run(project, ['reset', '--hard', 'HEAD@{1}'])


REMOTE_URL = re.compile(r'\[remote "%s"\][^\[]*?^\s*url\s*=\s*(\S.*?)\s*$' % REMOTE, re.MULTILINE | re.DOTALL)


def remote_url(project):
    """The address of the remote, read from the repository's own config file (no program is started: the menu asks this every time it is drawn). '' = none."""
    config = Path(project) / '.git' / 'config'
    if not config.is_file():
        return ''
    found = REMOTE_URL.search(config.read_text(encoding='utf-8', errors='replace'))
    return found.group(1) if found else ''


def init_repo(project):
    """Make a repository in the project folder (no file of the project is changed; the first branch is main)."""
    if core.has_git(project):
        raise core.ZygoteError('This project already has a .git folder.')
    return run(project, ['init', '-b', 'main'])


def set_remote(project, url):
    """Set (or change) the address the project pushes to. An empty address removes it."""
    url = (url or '').strip()
    had = bool(remote_url(project))
    if not url:
        return run(project, ['remote', 'remove', REMOTE]) if had else ''
    return run(project, ['remote', 'set-url' if had else 'add', REMOTE, url])


PENDING_KEY = 'git_remote_wanted'                              # Z 2.20.25.42: this computer's record of the address the box held while there was no origin to hold it (never in a ZIP)


def web_address(text):
    """True when the text is an http(s) address (the only kind the browser button can open)."""
    from urllib.parse import urlparse
    parts = urlparse((text or '').strip())
    return parts.scheme in ('http', 'https') and bool(parts.netloc)


def address_problem(text):
    """'' when the text is empty or can be a repository address; else the sentence saying why it cannot. A web address needs the owner AND the repository in its path
    (https://host/owner/repo.git); https://host/owner is an account page, where a repository is created. Anything that is not a web address (a folder, a server path) is taken as given."""
    from urllib.parse import urlparse
    text = (text or '').strip()
    if not text or not web_address(text):
        return ''
    if len([one for one in urlparse(text).path.split('/') if one]) < 2:
        return 'That is an account page, not a repository: create the repository there, then paste its address here (https://host/owner/repository.git).'
    return ''


def owner_address(url):
    """The address of the account a repository address belongs to: the repository name at the end is taken off. A web address with one path part is already an account; no web address gives ''."""
    from urllib.parse import urlparse
    url = (url or '').strip()
    if not web_address(url):
        return ''
    parts = urlparse(url)
    names = [one for one in parts.path.split('/') if one]
    if not names:
        return ''
    return f'{parts.scheme}://{parts.netloc}/' + '/'.join(names[:1] if len(names) == 1 else names[:-1])


def default_remote_address():
    """The default address for a new project's Git settings: the account part of Zygote's OWN origin (read from the installed Zygote's repository, never written in code). '' when Zygote has none."""
    return owner_address(remote_url(core.ZYGOTE_ROOT))


def pending_remote(project):
    """The address kept for a project that has no origin yet, or None when none was kept (an empty text kept on purpose is ''). One computer record, read from a file."""
    kept = core.load_state(project)
    return kept[PENDING_KEY] if PENDING_KEY in kept else None


def keep_pending_remote(project, text):
    state = core.load_state(project)
    state[PENDING_KEY] = (text or '').strip()
    core.save_state(project, state)


def forget_pending_remote(project):
    state = core.load_state(project)
    if PENDING_KEY in state:
        del state[PENDING_KEY]
        core.save_state(project, state)


def remote_shown(project):
    """What the Git settings box shows and the GitHub button opens: origin when the repository has one (the one owner of the address); else the address kept for this project; else the
    default (the account of Zygote's own origin). One entry, so the box and origin cannot differ."""
    if core.has_git(project) and remote_url(project):
        return remote_url(project)
    kept = pending_remote(project)
    return default_remote_address() if kept is None else kept


def has_commits(project):
    """True when the repository has at least one commit: a file read of HEAD and the branch's ref (no program). Detached HEAD counts as having commits. No repository: False."""
    git = Path(project) / '.git'
    head = git / 'HEAD'
    if not head.is_file():
        return False
    text = head.read_text(encoding='utf-8', errors='replace').strip()
    if not text.startswith('ref:'):
        return bool(text)
    ref = text.split(':', 1)[1].strip()
    if (git / ref).is_file():
        return True
    packed = git / 'packed-refs'
    return packed.is_file() and any(line.strip().endswith(' ' + ref) for line in packed.read_text(encoding='utf-8', errors='replace').splitlines())


def create_repo(project):
    """Git > Create repo (the first step of the Git settings box): make the repository here and say so. The address is a separate step (Save in Git settings writes it as origin).
    Returns the words of what was done (for the Log and the window)."""
    init_repo(project)
    return (f'Repository made in {project} (the .git folder; the first branch is main). The next step is the first Commit; Push needs a remote address '
            f'(Git settings: paste it, press Save).')


def save_remote(project, text):
    """The one way a typed address is kept (Git settings OK). Returns the words of what was done.
    - empty: origin is removed (when there is one) and the box stays empty on purpose;
    - an account page (not a repository): kept as the place to create the repository; origin is NOT changed;
    - a repository address: written as origin when the project has a repository; else kept for the repository to be made."""
    text = (text or '').strip()
    has = core.has_git(project)
    if not text:
        if has and remote_url(project):
            set_remote(project, '')
        keep_pending_remote(project, '')
        return 'Remote address: none.'
    problem = address_problem(text)
    if problem:
        keep_pending_remote(project, text)
        return f'Kept {text} as the place to create the repository. {problem} Origin was not changed.'
    if has:
        if text != remote_url(project):
            set_remote(project, text)
        forget_pending_remote(project)
        return f'Remote address: {text} (saved as {REMOTE} in the repository).'
    keep_pending_remote(project, text)
    return f'Remote address kept for the repository you create: {text}.'


def push(project, local='HEAD', remote=REMOTE, remote_branch=''):
    """Send the commits to the remote. One git call. It never asks in a terminal: a sign-in the credential manager does not hold is a refusal in git's own words.
    Z 2.20.25.43 (Luis): the local branch, the remote and the remote branch can be chosen (a remote branch name empty = the same name as the local one; a name the remote does not
    have yet makes it, which is how a deploy branch is made). The first push also makes it the branch's upstream."""
    if not remote_url(project):
        raise core.ZygoteError('No remote address is set. Set it in Git > Git settings….')
    check_remote_name(project, remote)
    if local != 'HEAD':
        check_branch_name(local)
    target = f'{local}:{check_branch_name(remote_branch)}' if remote_branch else local
    return run(project, ['push', '-u', remote, target], timeout=180, env={'GIT_TERMINAL_PROMPT': '0'})


def auto_message(project):
    """The commit message Zygote makes (the same as COMMIT.bat): the version on the first line, an empty line, then the release lines of app_tree/bat/COMMIT.txt. '' when the version cannot be read
    (the person then types one)."""
    version = Path(project) / '.zygote' / 'VERSION.txt'
    if not version.is_file():
        return ''
    first = (version.read_text(encoding='utf-8', errors='replace').splitlines() or [''])[0].strip()
    lines = Path(project) / 'app_tree' / 'bat' / 'COMMIT.txt'
    body = lines.read_text(encoding='utf-8', errors='replace').strip() if lines.is_file() else ''
    return f'{first}\n\n{body}'.strip() if first else ''


def status_files(project):
    """The changed files of the project as [(path, tracked)]: tracked = Git already knows the file (a change, a deletion), not tracked = a new file. Z 2.20.25.47 (Luis): a file whose ONLY difference is its line endings
    is not listed (Git's own switch --ignore-cr-at-eol, the way TortoiseGit answers). Two git calls: status, then one numstat of the modified files."""
    text = run(project, ['status', '--porcelain=v1', '-z', '-uall'])
    found, parts = [], [one for one in text.split('\0') if one]
    skip = False
    for entry in parts:
        if skip:
            skip = False                                    # the old name of a rename
            continue
        code, path = entry[:2], entry[3:]
        if 'R' in code or 'C' in code:
            skip = True
        found.append((path, code, code != '??'))
    modified = [path for path, code, tracked in found if code.strip() in ('M', 'MM')]
    real = set()
    if modified:
        for line in run(project, ['diff', '--numstat', '--ignore-cr-at-eol', '-z', 'HEAD', '--'] + modified).split('\0'):
            if line.count('\t') >= 2:
                real.add(line.split('\t', 2)[2])
    return [(path, tracked) for path, code, tracked in found if code.strip() not in ('M', 'MM') or path in real]


def commit_files(project, message, files):
    """Command line commit of the chosen files only (new ones are added first). Two git calls: add, then commit of exactly those paths."""
    message = (message or '').strip()
    if not message:
        raise core.ZygoteError('A commit needs a message.')
    if not files:
        raise core.ZygoteError('Tick at least one file to commit.')
    core.ensure_temp_ignored(project)
    run(project, ['add', '-A', '--'] + list(files))
    return run(project, ['commit', '-m', message, '--'] + list(files))


def is_pushed(project):
    """True when the last commit is already on a remote branch (one git call): Zygote never takes back a commit the remote has."""
    return bool(run(project, ['branch', '-r', '--contains', 'HEAD']).strip())


def revert_file(project, path):
    """Z 2.20.5 (Luis): put ONE file back as the last commit has it. ONE git call, run only when the person presses Revert (authorized). The file is first saved into the undo folder
    (newest ten), so Undo revert can bring it back; when git refuses (a file Git does not track) the snapshot is taken away again and git's own words are raised. Returns the snapshot name."""
    path = Path(path)
    rel = core.project_relative(project, path)
    if not rel or not path.is_file():
        raise core.ZygoteError('Revert works on one file.')
    if not core.has_git(project):
        raise core.ZygoteError('This project has no .git folder.')
    name = core.write_file_snapshot(project, rel)
    try:
        run(project, ['checkout', 'HEAD', '--', rel])
    except core.ZygoteError:
        (core.snapshot_dir(project) / name).unlink(missing_ok=True)
        raise
    return name
