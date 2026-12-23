"""Z 2.20.25.83 (Luis, Dec 21): the project's OWN Python environment, app_tree/env, built from app_tree/requirements.txt by Setup (the person pressed it: the setup rocket, or the project's setup script).
Zygote's own environment (.zygote/env, from .zygote/config/requirements.txt) is bootstrap.py's; this one is the PROJECT's: the program the project builds runs in it (the OS launcher and nothing else read it).
Standard library only (Setup runs it before and after the windows exist). What was installed is recorded as data inside app_tree/env/INSTALLED.json (the requirements hash, the date, the Python version);
the environment is built again only when it is missing, its Python is gone, or the requirements changed. A failure stops loudly with the tail of what pip said: there is no fallback.
SUBPROCESSES (declared, Luis allowed 'Setup builds the environment'): at most TWO per press of Setup, and only when the environment is missing or stale: ensurepip, then ONE pip install. venv itself is made in this process."""
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ENV_REL = 'app_tree/env'
REQUIREMENTS_REL = 'app_tree/requirements.txt'
RECORD_NAME = 'INSTALLED.json'


def env_python_of(env):
    return Path(env) / ('Scripts' if os.name == 'nt' else 'bin') / ('python.exe' if os.name == 'nt' else 'python')


class ProjectEnv:
    """The environment of one project folder: where it is, whether it is current, and how it is built."""

    def __init__(self, root):
        self.root = Path(root)
        self.env = self.root / ENV_REL
        self.requirements = self.root / REQUIREMENTS_REL
        self.record = self.env / RECORD_NAME

    def python(self):
        return env_python_of(self.env)

    def has_requirements(self):
        return self.requirements.is_file()

    def want(self):
        """The hash of the requirements file as it is now."""
        return hashlib.sha256(self.requirements.read_bytes()).hexdigest()

    def recorded(self):
        if not self.record.is_file():
            return None
        try:
            return json.loads(self.record.read_text(encoding='utf-8')).get('requirements_sha256')
        except ValueError as error:
            raise RuntimeError(f'{self.record} is not readable ({error}). Delete the folder {self.env} and run Setup again.') from error

    def stale_reason(self):
        """None when the environment is there and matches the requirements; else the plain sentence for what is wrong. Needs requirements (the caller asks has_requirements first)."""
        if not self.python().is_file():
            return f'{ENV_REL} has no Python of its own yet.'
        if self.recorded() != self.want():
            return f'{REQUIREMENTS_REL} changed since the environment was built (or it was never recorded).'
        return None


class ProjectEnvBuild:
    """The work of making app_tree/env: create it if needed, install the requirements, record what was done. The same shape as bootstrap.Build (run, output, error), so bootstrap.StatusWindow can show it.
    `command_runner(command)` runs ONE child and returns its lines (tests give a stand-in; the default is quiet: no console window on Windows)."""

    def __init__(self, project_env, command_runner=None):
        self.project_env = project_env
        self.output = []
        self.error = None
        self.command_runner = command_runner or self.run_quietly

    def run(self):
        try:
            self.build()
        except Exception as error:                      # shown by the window, then raised again by the caller
            self.error = error

    def run_quietly(self, command):
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        lines = [line.rstrip() for line in process.stdout]
        if process.wait() != 0:
            raise RuntimeError(f'{" ".join(str(word) for word in command[1:5])} failed:\n' + '\n'.join(lines[-12:]))
        return lines

    def build(self):
        one = self.project_env
        if not one.has_requirements():
            raise RuntimeError(f'There is no {REQUIREMENTS_REL}: nothing to build the environment from.')
        want = one.want()
        if not one.python().is_file():
            self.output.append(f'Building the project environment in {one.env}')
            if one.env.exists():
                for child in one.env.iterdir():                  # only the generated environment is cleared; never the folder's README
                    if child.name != 'README.md':
                        shutil.rmtree(child) if child.is_dir() else child.unlink()
            venv.EnvBuilder(with_pip=False).create(one.env)      # pip is put in by the runner below: venv's own child would open a console window on Windows
            self.output.extend(self.command_runner([str(one.python()), '-m', 'ensurepip', '--upgrade', '--default-pip']))
        self.output.append(f'Installing from {one.requirements}')
        self.output.extend(self.command_runner([str(one.python()), '-m', 'pip', 'install', '-r', str(one.requirements)]))
        one.record.write_text(json.dumps({
            'requirements_sha256': want,
            'installed': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
            'python': sys.version.split()[0],
        }, indent=2) + '\n', encoding='utf-8')
