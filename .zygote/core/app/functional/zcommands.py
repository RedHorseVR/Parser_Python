"""Z 2.20.25.100 (Luis): the pure part of the chat commands (ZYGOTE SHOW_*, ZYGOTE SHOW <folder>): where a SHOW command points. A chatbot may only BROWSE: the folder it names must lie inside the
workbench (the project's top folder); anything else is refused with the plain reason, never shown and never guessed. No window, no process, no file is touched here."""
from pathlib import Path

from functional import core

SHOW_FIXED = ('SHOW_WORKBENCH', 'SHOW_TEMP', 'SHOW_DOWNLOADS', 'SHOW_ZIPS', 'SHOW_TEST_FILES')      # the fixed navigation commands (each needs a procedure below)
SHOW_ANY = 'SHOW'                                                                                    # the catch-all: a folder inside the workbench
TEST_FILES_PLACES = ('app_tree/test_files', 'test_files')                                            # where a project keeps its test files (the first that exists)


def inside(root, folder):
    """True when `folder` is the workbench or lies inside it (links resolved, so a link that leads out is outside)."""
    real_root, real = Path(root).resolve(), Path(folder).resolve()
    return real == real_root or real.is_relative_to(real_root)


def show_target(project, words, param=''):
    """The folder a SHOW command points at (a Path inside the workbench that exists). Anything else raises ZygoteError with the reason."""
    root = core.clean_path(project)
    if words == 'SHOW_WORKBENCH':
        folder = root
    elif words == 'SHOW_TEMP':
        folder = root / core.temp_rel(root)
    elif words == 'SHOW_DOWNLOADS':
        folder = core.downloads_folder(root)
    elif words == 'SHOW_ZIPS':
        folder = core.zip_folder(root)
    elif words == 'SHOW_TEST_FILES':
        found = [root / place for place in TEST_FILES_PLACES if (root / place).is_dir()]
        if not found:
            raise core.ZygoteError(f'This project has no test files folder ({" or ".join(TEST_FILES_PLACES)}).')
        folder = found[0]
    elif words == SHOW_ANY:
        text = str(param or '').strip().strip('"\'')
        if not text:
            raise core.ZygoteError('SHOW needs a folder after it (a folder inside the workbench).')
        wanted = Path(text)
        folder = core.clean_path(wanted if wanted.is_absolute() else root / wanted)
    else:
        raise core.ZygoteError(f'{words} is not a SHOW command.')
    if not inside(root, folder):
        raise core.ZygoteError(f'{folder} is outside the workbench ({root}). A chat command may only show folders inside the workbench.')
    if not folder.is_dir():
        raise core.ZygoteError(f'{folder} is not a folder of this project (it is not there).')
    return folder
