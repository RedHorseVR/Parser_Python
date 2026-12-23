# PARSER_PYTHON_0.10.2 (2026-12-21)

## Delete first
- `language.json` at the project root (it moved in 0.10.1 and is still there; nothing reads it).
- Any `env` folder or `requirements.txt` at the root.

## What changed (the Stem Parser Harness 0.1.3)
- The project's own environment is built on the FIRST run even when nothing is missing (Black already on the computer, for example). One button press in the window, or one typed YES at the console; two processes, once (`python -m venv`, then `pip install -r app_tree/requirements.txt`). Why: VFlow's link starts the parser with `app_tree/env`'s Python and stops when the folder is empty; this project never built one on a machine that already had Black. `app/ProjectEnv.py` is the harness copy: the only change is that `route` no longer returns early when nothing is missing.
- `--version` prints three lines and exits 0: the project name (line two of `.zygote/VERSION.txt`), the version (line one), the Zygote IDE version (`.zygote/core/VERSION.txt`, line one). A line that cannot be read prints `?`. With a file or another switch it is one line and exit 2. It runs before the environment is looked at.
- `.zygote/VERSION.txt` has two lines: the version, then `Parser_Python`.
- DOCTRINE Part 4, exception 3, now says the build also happens when nothing is missing (flagged change, Luis 2026-12-21).
- Tests: 223 (version lines, `?` for absent files, the one-line exit 2, nothing missing builds an environment, an empty requirements file). The tests that run `main` answer the environment window with NO, so no window opens.

## Not exercised
- The real Windows build (venv, pip), a real button press, a real VFlow link drop.
