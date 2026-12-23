"""Z 2.20.25.75 (Luis, Dec 21, HANDOFF from VFlow: Environment group + Link project that uses it). The ENVIRONMENT VARIABLES of a project, so a link made on one machine works after a pull on another:
the machine-specific part (where the folder is) leaves the link and goes into a per-machine list.

TWO RECORDS, as the project's own rule says (core.PROJECT_KEYS / PERSONAL_KEYS):
  - the NAMES travel with the project (.zygote/config/project.json, key "environment": [{"name", "inside"?}]): after a pull the names arrive.  "inside" (optional) is a folder INSIDE the project that the variable
    points at, written relative to the project: it lets a pulled name get a default folder on any machine (the project's home variable plus that folder).
  - the FOLDERS belong to this computer (.zygote/user/zygote.json, key "environment_folders": {name: folder}): a pull never overwrites them and they never reach GitHub. The machine's folder wins.
The project's own HOME variable (NAME_HOME, the project name in capitals) is never stored: it is always the folder the project sits in.
A variable that points OUTSIDE the project gets NO guess (no ../ climbing): its folder stays empty, plainly marked, until the person sets it.
The link scan (scan_links) only READS; it runs on the status-upkeep thread (ui_ux/upkeep.py) and hands its answer to the window, which writes (apply_scan). Standard library only; no function inside a function."""
import json
import os
import re
from pathlib import Path

import pathsetup
from functional import core
from functional.core import ZygoteError

NAMES_KEY = 'environment'
FOLDERS_KEY = 'environment_folders'
NOTED_KEY = 'environment_noted'                                    # this computer: the names whose "new variables" note was already shown (once, not on every start)
LINKS_KEY = 'link_folders'                                         # the project: the folders (relative to it) that held links
START_LINK_FOLDERS = ('Libs', 'app_tree/tools')                    # where the scan looks until the project has its own list
NEVER_SET = (core.ENV_LOCATION, core.ENV_PYTHON, core.ENV_PYTHONW)   # Zygote's own: a project's variable never overrides these
NAME_SHAPE = re.compile(r'^[A-Z][A-Z0-9_]*$')
SKIP_FOLDERS = {'__pycache__', '.git', 'node_modules', 'site-packages', 'venv', '.venv', 'env'}
SCAN_DEPTH = 4                                                      # folders below a listed folder that the scan walks
MAX_LINK_BYTES = 65536                                              # a link file is tiny: a bigger JSON is not one and is not read


PROTECTED_KEY = 'protected'                                        # Z 2.20.25.88 (Luis): in a name's entry: true = the VALUE (an API key, say) is kept outside the project, in the user's credentials file
CREDENTIALS_FILE = 'credentials.json'                              # in the user's Zygote folder (pathsetup.USER_FOLDER), outside every project: {project name: {NAME: value}}


def clean_name(text):
    """A name made of letters, digits and underscore, in capitals: 'Parser Ada!' -> 'PARSER_ADA'. Empty after cleaning: said plainly."""
    cleaned = re.sub(r'[^A-Za-z0-9_]+', '_', str(text)).strip('_').upper()
    if not cleaned:
        raise ZygoteError(f'"{text}" has no letters or digits, so no variable name can be made from it.')
    return cleaned if not cleaned[0].isdigit() else '_' + cleaned


def home_variable(project):
    """The project's own home variable: the project name in capitals, cleaned, then _HOME (VFLOW_HOME for VFlow). Always the folder the project sits in."""
    return clean_name(core.project_name(project)) + '_HOME'


def folder_prefix(folder):
    """The LOCKED prefix of a variable made from a folder drop: the name of the folder the link is made in, in capitals, then an underscore (PARSERS_)."""
    return clean_name(Path(folder).name) + '_'


def check_name(project, name):
    """A variable name the person may use: capitals, digits and underscore; not the home variable; not one of Zygote's own. Returns the name; otherwise a ZygoteError with the reason."""
    if not NAME_SHAPE.match(name or ''):
        raise ZygoteError(f'"{name}" is not a usable variable name: capital letters, digits and underscore, starting with a letter.')
    if name == home_variable(project):
        raise ZygoteError(f'{name} is this project\'s own home variable; it is always set. Pick another name.')
    if name in NEVER_SET:
        raise ZygoteError(f'{name} is Zygote\'s own variable and is never overridden. Pick another name.')
    return name


def entries(project):
    """The names of this project as [{'name', 'inside'?}], in the order they were declared. A plain string entry is read as a name."""
    found = []
    for one in core.load_state(project).get(NAMES_KEY, []):
        item = {'name': one} if isinstance(one, str) else dict(one)
        if isinstance(item.get('name'), str) and item['name']:
            found.append(item)
    return found


def names(project):
    return [one['name'] for one in entries(project)]


def stored_folders(project):
    return dict(core.load_state(project).get(FOLDERS_KEY, {}))


def credentials_path():
    return pathsetup.user_folder() / CREDENTIALS_FILE


def read_credentials():
    """Z 2.20.25.88: the whole credentials file, {project name: {NAME: value}}. No file yet: {}. A file that is not readable JSON is said loudly (never replaced by an empty one: it may hold the person's keys)."""
    path = credentials_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ZygoteError(f'The credentials file {path} cannot be read ({error}). Nothing was changed; fix or move the file.')
    if not isinstance(data, dict):
        raise ZygoteError(f'The credentials file {path} is not a list of projects. Nothing was changed.')
    return data


def write_credentials(data):
    path = credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding='utf-8')


def protected_names(project):
    return [item['name'] for item in entries(project) if item.get(PROTECTED_KEY)]


def is_protected(project, name):
    return name in protected_names(project)


def secret(project, name):
    """The value of a protected variable on this computer ('' when none was set here)."""
    return str(read_credentials().get(core.project_name(project), {}).get(name, ''))


def default_folder(project, item):
    """The folder a name gets on this computer when none was set: the project's home plus its 'inside' folder, when the name has one. Else '' (never a guess)."""
    inside = item.get('inside')
    return str(Path(project) / inside) if inside else ''


def folder_of(project, name):
    """The folder of one variable on THIS computer: what was set here, else its default, else ''."""
    if is_protected(project, name):
        return secret(project, name)                               # Z 2.20.25.88: a protected variable's value comes from the credentials file, never from the project
    set_here = stored_folders(project).get(name, '')
    if set_here:
        return set_here
    for item in entries(project):
        if item['name'] == name:
            return default_folder(project, item)
    return ''


def rows(project):
    """What the Environment group shows, below the home row: [(name, folder as set or defaulted here, '' when none)]."""
    return [(item['name'], folder_of(project, item['name'])) for item in entries(project)]


def values(project):
    """{name: folder} for the project's runs: the home variable first, then every variable that has a folder on this computer. Never one of Zygote's own."""
    found = {home_variable(project): str(core.clean_path(project))}
    for name, folder in rows(project):
        if folder and name not in NEVER_SET:
            found[name] = folder
    return found


def public_values(project):
    """Z 2.20.25.88: values() without the protected variables: what may be written into a file that travels or sits in the project (the OS launcher). A protected value is never written there."""
    secret_names = set(protected_names(project))
    return {name: folder for name, folder in values(project).items() if name not in secret_names}


def process_environment(project):
    """The environment of one run of the project: this process's own, with the project's variables ALWAYS overriding (never 'only if missing'), Zygote's own three never touched. For that run only."""
    environment = dict(os.environ)
    kept = {name: environment[name] for name in NEVER_SET if name in environment}
    environment.update(values(project))
    environment.update(kept)
    return environment


def unset(project):
    """The names that have no folder on this computer (their rows are marked until the person sets them)."""
    return [name for name, folder in rows(project) if not folder]


def save_names(project, items):
    state = core.load_state(project)
    state[NAMES_KEY] = [dict(one) for one in items]
    core.save_state(project, state)


def save_folders(project, folders):
    state = core.load_state(project)
    state[FOLDERS_KEY] = {name: folder for name, folder in folders.items() if folder}
    core.save_state(project, state)


def set_environment(project, folders, removed=(), protected=None):
    """Save: the variables of the Environment group. A name that is not declared yet is checked and ADDED (Z 2.20.25.77: the Add variable button); a name in `removed` is taken out of the list and its folder
    on this computer is forgotten; an empty folder clears the folder. A name that is both in `folders` and in `removed` stays (it was added again).
    Z 2.20.25.88 (Luis): `protected` = the names whose VALUE is a secret (None: the flags stay as they are). A protected name keeps only its NAME and flag in the project; its value goes to the credentials file
    outside every project and never into the project's own records. Un-protecting moves the value back to the folders list."""
    items = entries(project)
    known = [one['name'] for one in items]
    for name in folders:
        if name not in known:
            check_name(project, name)
            items.append({'name': name})
    gone = [name for name in removed if name not in folders]
    items = [one for one in items if one['name'] not in gone]
    if protected is not None:
        for one in items:
            if one['name'] in folders and one['name'] in protected:
                one[PROTECTED_KEY] = True
            elif one['name'] in folders:
                one.pop(PROTECTED_KEY, None)
    if gone or len(items) != len(known) or protected is not None:
        save_names(project, items)
    secret_names = {one['name'] for one in items if one.get(PROTECTED_KEY)}
    kept = stored_folders(project)
    for name in gone:
        kept.pop(name, None)
    credentials = read_credentials()
    mine = dict(credentials.get(core.project_name(project), {}))
    for name in gone:
        mine.pop(name, None)
    for name, folder in folders.items():
        if name in secret_names:
            kept.pop(name, None)
            if folder:
                mine[name] = str(folder)
            else:
                mine.pop(name, None)
        else:
            mine.pop(name, None)
            if folder:
                kept[name] = str(folder)
            else:
                kept.pop(name, None)
    save_folders(project, kept)
    if mine:
        credentials[core.project_name(project)] = mine
    else:
        credentials.pop(core.project_name(project), None)
    if credentials or credentials_path().is_file():
        write_credentials(credentials)


def declare(project, name, folder):
    """A link was made with a tag: the name joins the project's list (once) and its folder is set on this computer. The folder INSIDE the project is recorded as 'inside' so a pull on another machine can default it."""
    check_name(project, name)
    items = entries(project)
    item = next((one for one in items if one['name'] == name), None)
    if item is None:
        item = {'name': name}
        items.append(item)
    place = core.clean_path(folder)
    try:
        item['inside'] = Path(place).relative_to(core.clean_path(project)).as_posix()
    except ValueError:
        item.pop('inside', None)
    save_names(project, items)
    kept = stored_folders(project)
    kept[name] = str(place)
    save_folders(project, kept)


def same_place(one, other):
    return os.path.normcase(os.path.normpath(str(one))) == os.path.normcase(os.path.normpath(str(other)))


def conflict(project, name, folder):
    """The sentence when this name already points at ANOTHER folder on this computer (a link tagged with it would resolve to the wrong place), else ''."""
    have = folder_of(project, name)
    if have and not same_place(have, folder):
        return f'{name} already points at {have}, but this project is in {folder}. Pick another name, or put both projects in one folder.'
    return ''


def link_folders(project):
    """The folders (relative to the project) the scan looks in: the project's own list, until it has one the start list."""
    listed = core.load_state(project).get(LINKS_KEY)
    return list(START_LINK_FOLDERS) if listed is None else list(listed)


def remember_link_folder(project, folder):
    """A link was made in this folder: it joins the list of folders to scan (a folder outside the project cannot be listed)."""
    try:
        rel = Path(core.clean_path(folder)).relative_to(core.clean_path(project)).as_posix()
    except ValueError:
        return False
    listed = link_folders(project)
    if rel in listed:
        return False
    state = core.load_state(project)
    state[LINKS_KEY] = listed + [rel]
    core.save_state(project, state)
    return True


def leading_tag(text):
    """The variable named at the start of a link's path (<NAME>/Parser_Ada -> NAME), or ''."""
    found = core.LINK_TAG.match(text) if isinstance(text, str) else None
    return found.group(1) if found else ''


def link_files(folder):
    """Every .json under one listed folder, to SCAN_DEPTH levels, without the folders that hold other people's files (environments, Git). Reading nothing here: names only."""
    base = Path(folder)
    depth0 = len(base.parts)
    for here, dirs, files in os.walk(base):
        dirs[:] = sorted(one for one in dirs if one not in SKIP_FOLDERS and not one.startswith('.'))
        if len(Path(here).parts) - depth0 >= SCAN_DEPTH:
            dirs[:] = []
        for name in sorted(files):
            if name.lower().endswith('.json'):
                yield Path(here) / name


def read_link_tag(path):
    """(is it a project link, the tag it names or ''). A file that is not JSON, too big or not a link is (False, ''); a read problem is raised for the scan to say."""
    if path.stat().st_size > MAX_LINK_BYTES:
        return False, ''
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('kind') != core.LINK_KIND:
        return False, ''
    return True, leading_tag(data.get('path'))


def scan_folder(base, rel):
    """One listed folder: (the tags its links name, how many links it holds, the lines to say). Anything missing or unreadable is said and skipped; the scan goes on."""
    tags, count, lines = [], 0, []
    for path in link_files(base):
        try:
            is_link, tag = read_link_tag(path)
        except (OSError, ValueError) as error:
            lines.append(f'Link scan: {path.name} in {rel} could not be read ({error}); skipped.')
            continue
        if is_link:
            count += 1
            if tag:
                tags.append(tag)
    return tags, count, lines


def scan_links(project):
    """READ ONLY (runs on the upkeep thread): the tags the link files of the listed folders name, the folders that still hold links, and the lines to say in the Log. Runs nothing, writes nothing.
    A folder of the PROJECT'S OWN list that is gone, or holds no link now, drops off (said); a folder of the start list that is simply not there is not an event."""
    project = Path(project)
    own = core.load_state(project).get(LINKS_KEY)
    tags, kept, lines = [], [], []
    for rel in link_folders(project):
        base = project / rel
        if not base.is_dir():
            if own is not None:
                lines.append(f'Link scan: the folder {rel} is gone; it is dropped from the list.')
            continue
        found, count, said = scan_folder(base, rel)
        lines += said
        if count:
            kept.append(rel)
            tags += found
        elif own is not None:
            lines.append(f'Link scan: no link file is left in {rel}; it is dropped from the list.')
    return {'project': str(project), 'tags': list(dict.fromkeys(tags)), 'folders': kept, 'lines': lines}


def apply_scan(project, answer):
    """On the window's own thread: write what the scan found (new names added to the project's list, the folder list kept as the scan saw it). Returns the NEW names. Nothing is written when nothing changed."""
    known = set(names(project)) | {home_variable(project)}
    new = [tag for tag in answer['tags'] if tag not in known and tag not in NEVER_SET]
    state = core.load_state(project)
    folders_changed = state.get(LINKS_KEY) != answer['folders'] and (state.get(LINKS_KEY) is not None or answer['folders'])
    if not new and not folders_changed:
        return []
    if new:
        state[NAMES_KEY] = [dict(one) for one in entries(project)] + [{'name': tag} for tag in new]
    if folders_changed:
        state[LINKS_KEY] = list(answer['folders'])
    core.save_state(project, state)
    return new


def to_note(project):
    """The names that need the person's eye now (no folder on this computer) and were not shown before: the window opens Project settings on the Environment group with a note, ONCE per name."""
    noted = set(core.load_state(project).get(NOTED_KEY, []))
    return [name for name in unset(project) if name not in noted]


def mark_noted(project, shown):
    state = core.load_state(project)
    state[NOTED_KEY] = sorted(set(state.get(NOTED_KEY, [])) | set(shown))
    core.save_state(project, state)
