"""Z 2.19.126.34: LAST_SENT.zip, the ONE kept copy of the exact ZIP Zygote last gave a chat. The same class for Main and for every helper (a different chatbot is only a different chat folder).

It is the base of a merge (what the chat started from) and the source of the versions the buttons and bubbles state: never a note, always the real file.
  * stage(original): BEFORE the ZIP is attached, a copy is made beside the old one (LAST_SENT_PENDING.zip) and checked against the original (SHA-256, and it must open as a ZIP). A copy that
    fails is tried again a few times in the same press (a fixed number, no waiting, no timer); then the send STOPS, loudly. The old base is untouched.
  * promote(): only when the send is CONFIRMED (the page shows the ZIP, or the page took the merged ZIP) the pending copy replaces the old base. A send that never got there (the network
    dropped) leaves the old base as it was. The checksum is kept in DATA (the computer's own record, key last_sent), never in a name.
  * a missing copy is a plain fact (present() is False): nothing is guessed from a record of what was sent.
Both file names are stable (no version, no time); the pending file is a ZIP that is overwritten at the next send, and nothing happens because it exists."""
import hashlib
import os
import shutil
import zipfile
from pathlib import Path

from functional import core

NAME = 'LAST_SENT.zip'
PENDING = 'LAST_SENT_PENDING.zip'
CORE_NAME = 'LAST_CORE.zip'                      # Z 2.20.25.99 (Luis, DOCTRINE: never rebuild when you don't have to): the core ZIP of the last CORE-ONLY send, kept as it was sent; LAST_SENT.zip is left untouched
CORE_PENDING = 'LAST_CORE_PENDING.zip'
OLD_NAME = 'SENT.zip'                            # before Z 2.19.126.34 (helpers only): moved once to LAST_SENT.zip by migrate_old
KEY = 'last_sent'                                # in the computer's own record (.zygote\user\zygote.json): {chat id: {sha256, version, core, when}}
TRIES = 3                                        # the copy is attempted this many times in ONE press (no pause between them)
CORE_FOLDER = '.zygote/core'                     # the core copy inside a project ZIP
CORE_VERSION = CORE_FOLDER + '/VERSION.txt'


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


class LastSent:
    """The copy of one chat (Main when `helper` is None)."""

    def __init__(self, project, helper=None):
        self.project, self.helper = project, helper
        self.folder = core.record_folder(project, helper)          # Z 2.19.126.42: .zygote/zip/<chat id>, protected; never under downloads
        self.path = self.folder / NAME
        self.pending = self.folder / PENDING
        self.core_path = self.folder / CORE_NAME
        self.core_pending = self.folder / CORE_PENDING
        self.core_expected = None                # the checksum of the proven pending CORE copy (a core-only send in progress)
        self.core_staged = None                  # the core version of that pending copy
        self.expected = None                     # the checksum of the proven pending copy (memory: the send in progress)
        self.want = None                         # the checksum of the original a plain send copies

    @property
    def chat_id(self):
        return self.helper or core.MAIN_CHAT_ID

    def present(self):
        return self.path.is_file()

    # ---- what it says (read from the file itself) ---------------------------------------------------------------------------
    def member_line(self, member):
        """The first line of one file inside the saved ZIP, or None when the copy is missing, unreadable, or has no such file. Nothing is guessed."""
        if not self.present():
            return None
        try:
            with zipfile.ZipFile(self.path) as zf:
                names = zf.namelist()
                top = next((name.split('/', 1)[0] + '/' for name in names if name.endswith(member) and name.count('/') > member.count('/')), '')
                text = zf.read(top + member).decode('utf-8', errors='replace').strip().splitlines() if (top + member) in names else []
        except (OSError, zipfile.BadZipFile, KeyError):
            return None
        return text[0].strip() if text else None

    def version(self):
        """The version this chat holds: the first line of .zygote\\VERSION.txt of the saved ZIP (the reader the title bar and every pull use), None when there is no copy."""
        if not self.present():
            return None
        try:
            return core.inspect_zip(self.path)['version']
        except core.ZygoteError:
            return None

    def core_version(self):
        """The Zygote core this chat holds. After a CORE-ONLY send: the version of LAST_CORE.zip, the core ZIP that was sent (Z 2.20.25.99: the project ZIP is not rebuilt for it). Otherwise the first line of .zygote\\core\\VERSION.txt
        of the saved ZIP (None: no copy, or the ZIP carries no core)."""
        sent = self.record().get('core_sent')
        if isinstance(sent, dict) and sent.get('version') and self.core_path.is_file():
            return sent['version']
        return self.member_line(CORE_VERSION)

    # ---- the record (data) --------------------------------------------------------------------------------------------------
    def record(self):
        found = (core.load_state(self.project).get(KEY) or {}).get(self.chat_id)
        return found if isinstance(found, dict) else {}

    def write_record(self, sha):
        state = core.load_state(self.project)
        every = dict(state.get(KEY) or {})
        every[self.chat_id] = {'sha256': sha, 'version': self.version(), 'core': self.core_version(), 'when': core.now().isoformat(timespec='seconds')}
        state[KEY] = every
        core.save_state(self.project, state)

    def forget_record(self):
        state = core.load_state(self.project)
        every = dict(state.get(KEY) or {})
        if every.pop(self.chat_id, None) is not None:
            state[KEY] = every
            core.save_state(self.project, state)

    def check(self):
        """Raises (loud) when the saved copy is not the file that was recorded: a copy that changed on the disk must never be a merge base."""
        if not self.present():
            raise core.ZygoteError(f'There is no {NAME} for this chat ({self.folder}).')
        want = self.record().get('sha256')
        if want and sha256_of(self.path) != want:
            raise core.ZygoteError(f'{self.path} is not the file that was saved (its checksum differs from the one recorded). It is not used as a base: press Pull, then Push ZIP once to make a new one.')

    # ---- the gated send -----------------------------------------------------------------------------------------------------
    def stage(self, original):
        """Copy `original` beside the old base and prove the copy (checksum equal, opens as a ZIP). Returns the checksum. Raises ZygoteError when TRIES attempts did not give a proven copy
        (the pending copy is removed; the old base is untouched)."""
        original = Path(original)
        if not original.is_file():
            raise core.ZygoteError(f'The ZIP to send is not there: {original}.')
        self.core_expected = self.core_staged = None
        self.want = sha256_of(original)
        return self.attempts(self.make_copy, self.check_copy, original)

    def stage_core(self, core_zip):
        """Z 2.19.126.35, Push CORE; changed Z 2.20.25.99 (Luis, DOCTRINE: never rebuild when you don't have to). A core-only send changes ONLY the core, so only the core ZIP is kept: a proven copy of it (checksum equal,
        opens as a ZIP) beside LAST_SENT.zip, which is not read, rebuilt or compared. It becomes LAST_CORE.zip when the send is confirmed (promote). Needs the old copy to exist (a chat that was never sent a
        project has no base: loud). Returns the checksum."""
        core_zip = Path(core_zip)
        if not core_zip.is_file():
            raise core.ZygoteError(f'The core ZIP to send is not there: {core_zip}.')
        if not self.present():
            raise core.ZygoteError(f'There is no {NAME} for this chat ({self.folder}): a core-only send has no base to follow. Press Pull, then Push ZIP once.')
        self.expected = None
        self.core_expected = None
        self.core_staged = None
        want = sha256_of(core_zip)
        problem = ''
        for _attempt in range(TRIES):
            try:
                core.fix_folder_case(self.folder)
                self.folder.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(core_zip, self.core_pending)
                with zipfile.ZipFile(self.core_pending) as zf:
                    if zf.testzip() is not None:
                        problem = 'the copy of the core ZIP does not open as a ZIP'
                        continue
                    names = zf.namelist()
                    stray = next((name for name in names if not name.endswith('/') and not name.replace('\\', '/').startswith(CORE_FOLDER + '/')), None)
                    if stray is not None:
                        self.core_pending.unlink(missing_ok=True)
                        raise core.ZygoteError(f'The core ZIP holds {stray}, which is not in the core folder: nothing is sent.')
                    first = zf.read(CORE_VERSION).decode('utf-8', errors='replace').strip().splitlines() if CORE_VERSION in names else []
                if sha256_of(self.core_pending) != want:
                    problem = 'the copy of the core ZIP is not the same as the original (checksums differ)'
                    continue
                self.core_expected, self.core_staged = want, (first[0].strip() if first else None)
                return want
            except (OSError, zipfile.BadZipFile) as error:
                problem = str(error)
        self.core_pending.unlink(missing_ok=True)
        raise core.ZygoteError(f'The core ZIP was NOT sent: a proven copy of it could not be saved in {self.folder} ({problem}) after {TRIES} tries. Nothing was changed.')

    def attempts(self, make, verify, source):
        """The ONE gate of both sends: `make(source)` writes the pending copy, `verify(source)` returns '' when it is proven or the reason it is not. TRIES attempts in this press, no waiting."""
        problem = ''
        for _attempt in range(TRIES):
            try:
                core.fix_folder_case(self.folder)
                self.folder.mkdir(parents=True, exist_ok=True)
                make(source)
                problem = verify(source)
                if not problem:
                    self.expected = sha256_of(self.pending)
                    return self.expected
            except (OSError, zipfile.BadZipFile) as error:
                problem = str(error)
        self.pending.unlink(missing_ok=True)
        self.expected = None
        raise core.ZygoteError(f'The ZIP was NOT sent: a proven copy of it could not be saved as {NAME} in {self.folder} ({problem}) after {TRIES} tries. Nothing was changed.')

    def make_copy(self, original):
        shutil.copyfile(original, self.pending)

    def check_copy(self, _original):
        if sha256_of(self.pending) != self.want:
            return 'the copy is not the same as the original (checksums differ)'
        with zipfile.ZipFile(self.pending) as zf:
            if zf.testzip() is not None:
                return 'the copy does not open as a ZIP'
        return ''

    def promote(self):
        """The send is confirmed. A full send: the pending copy becomes the base (and a core copy kept from an earlier core-only send is gone: the new base carries the core). A core-only send (Z 2.20.25.99): the
        pending CORE copy becomes LAST_CORE.zip and the record says which core the chat holds; LAST_SENT.zip is not touched. A pending copy that is gone or changed is loud, and the old base (now a lie: the
        chat holds the new ZIP) is removed so nothing merges against it."""
        if self.core_expected is not None:
            return self.promote_core()
        problem = ''
        if not self.pending.is_file():
            problem = 'the pending copy is gone'
        elif self.expected is None or sha256_of(self.pending) != self.expected:
            problem = 'the pending copy is not the one that was proven'
        if problem:
            self.discard()
            raise core.ZygoteError(f'The ZIP was sent, but {NAME} could not be made ({problem}). The old copy was removed so it is not used as a base: press Pull, then Push ZIP once.')
        core.replace_with_retry(self.pending, self.path)
        self.core_path.unlink(missing_ok=True)                                 # the new base carries its own core
        self.write_record(self.expected)
        self.expected = None
        return self.version()

    def promote_core(self):
        """The confirmed core-only send: LAST_CORE.zip is the proven core copy; the record names its checksum and core version. The project part of LAST_SENT.zip is left as it is."""
        problem = ''
        if not self.core_pending.is_file():
            problem = 'the pending core copy is gone'
        elif sha256_of(self.core_pending) != self.core_expected:
            problem = 'the pending core copy is not the one that was proven'
        if problem:
            self.discard()
            raise core.ZygoteError(f'The core ZIP was sent, but {CORE_NAME} could not be made ({problem}). The old copy was removed so it is not used as a base: press Pull, then Push ZIP once.')
        core.replace_with_retry(self.core_pending, self.core_path)
        state = core.load_state(self.project)
        every = dict(state.get(KEY) or {})
        one = dict(every.get(self.chat_id) or {})
        one['core_sent'] = {'sha256': self.core_expected, 'version': self.core_staged}
        one['core'] = self.core_staged
        one['when'] = core.now().isoformat(timespec='seconds')
        every[self.chat_id] = one
        state[KEY] = every
        core.save_state(self.project, state)
        self.core_expected = self.core_staged = None
        return self.version()

    def discard(self):
        """The base and the pending copy are gone (a Reset, a failed promotion)."""
        self.pending.unlink(missing_ok=True)
        self.path.unlink(missing_ok=True)
        self.core_pending.unlink(missing_ok=True)
        self.core_path.unlink(missing_ok=True)
        self.forget_record()
        self.expected = None
        self.core_expected = self.core_staged = None

    # ---- the one-time move of the old name --------------------------------------------------------------------------------------
    @classmethod
    def migrate_old(cls, project):
        """Every chat folder of the project that holds SENT.zip (the name before this build) and no LAST_SENT.zip: the file is renamed and its checksum recorded. Returns the paths moved (the owner says so)."""
        moved = []
        root = core.downloads_folder(project)
        if not root.is_dir():
            return moved
        for old in sorted(root.glob(f'*/{OLD_NAME}')):
            code = old.parent.name[len(core.CHAT_PREFIX):] if old.parent.name.startswith(core.CHAT_PREFIX) else old.parent.name      # Z 2.19.126.47: the folder is chatbot_<code>
            helper = None if code.lower() == core.MAIN_CHAT_ID.lower() else code
            one = cls(project, helper)
            new = one.path
            if new.exists():
                continue
            one.folder.mkdir(parents=True, exist_ok=True)
            os.replace(old, new)
            moved.append(new)
            one.write_record(sha256_of(new))
        return moved
