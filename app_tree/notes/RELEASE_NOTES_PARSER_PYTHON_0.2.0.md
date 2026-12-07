# PARSER_PYTHON_0.2.0

The panel (one area: how the parser is run). Luis's design of 2026-12-04.
- `python app\parse_Python.py <file.py>` now opens a panel: a status line, a log, an Install button, a box for a program, a Run button, Close. It stays until you press Close. Declared default: the panel is on unless you give `--no-panel`.
- `python app\parse_Python.py --no-panel <file.py>` is the old command line: no window, it prints and stops. A missing Black is said and nothing is installed. No file name still prints the help.
- What is missing is read from `app_tree\dependencies.json` (required runtime entries that name their `imports`), never listed in the code (`app\Needs.py`). Black is the only one today. A missing need stops the parse, shows the exact command and offers Install; pressing it runs ONE `python -m pip install <package>`, then the parse carries on and the status says COMPLETE. A failed install says so and offers it again.
- Run: drop (needs the optional tkinterdnd2), type or Browse a program, press Run. One process per press, never automatic. A `.py` program runs with this Python, any other file is started as it is; the flow file (`<file.py>.vfc`, full path) is its one parameter. Run is on only when the parse is PERFECT.
- New files: `app\Needs.py`, `app\PanelSession.py` (every step, no window, tested), `app\Panel.py` (Tk). `dependencies.json` lists itself as required and tkinterdnd2 as optional.

## Doctrine, flagged (exceptions are written down)
1. The panel has no idle stop (Luis, 2026-12-04: the idle stop is removed from the doctrine; a button press ends things). No timer anywhere (a test checks the panel files for `.after(`).
2. Two new subprocesses, authorized in voice: Install (one pip process per press) and Run (one process per press). No loop, no retry.
3. The program started by Run belongs to the user: the panel does not track or stop it (VFlow has to stay open after the panel is closed).
4. The window does not answer while the parser or pip is running (one step at a time, no thread, no timer).

## Tests
63 in test_parser.py (21 new): Needs, every step of the session with a fake view, the route in main, the doctrine checks, and a real window test that is skipped where there is no Tk or screen.
Existing RunTests now give `--no-panel`.

## Not exercised
Drag and drop onto the box (tkinterdnd2 is not installed here). The panel on Windows and macOS (run here under Linux Tk 8.6 on a virtual screen).
