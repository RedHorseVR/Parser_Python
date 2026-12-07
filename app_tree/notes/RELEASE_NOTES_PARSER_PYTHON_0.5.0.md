# PARSER_PYTHON_0.5.0

One area: what happens when a required package is missing. Source: HANDOFF "A start check of the parser's dependencies, and a panel with one install button" (VFlow 2.0.282). Version is a minor bump: a new module with a window and a new process rule.

## The cause
VFlow ran `app/parse_Python.py` with its own Python (`...\.zygote\env\Scripts\pythonw.exe`), which has no Black and no console, so the console question "install Black?" could never be answered and the run ended with NO.

## What changed
1. **Start check (reads only).** Every start, before parsing, the declared requirements (`app_tree/dependencies.json`, type runtime, kind required, with imports) are checked with `importlib.util.find_spec` in the Python that runs the parser. No process is started by the check.
2. **The window (new `InstallPanel.py`).** Opens only when something is missing AND the console cannot answer (input is not a terminal: closed, a pipe, or no stdin object as with pythonw). It shows the Python running the parser (`sys.executable`), every requirement with a checkbox (missing: ticked and marked MISSING; found: not ticked, with the file it was found at), and ONE button: Install. The log under the button shows every pip line.
3. **Install.** Runs `<sys.executable> -m pip install <package>` once per ticked missing package, one after the other, each waited for. Then the check runs again; if nothing is missing the window closes and the parse goes on (exit 0 when PERFECT). A failure stays in the window with pip's lines; nothing is retried (a second press is the person's).
4. **Not installed.** Window closed (the red X) or Install not pressed or install failed: exit 1 and the last line `FAILED (needs): Not installed: <names>. Needs: <names>.` (the `FAILED (needs):` start is the 0.4.1 contract VFlow already reads). Closing during an install stops that pip and waits for it.
5. **Unchanged.** A terminal console keeps the typed yes/no question. No display or no tkinter: the console question as before (answers NO when closed).

## DOCTRINE EXCEPTION (flagged, with its reason)
Rule touched: minimize subprocesses / process creation only by an explicit user action. Reason: the parser must be able to install its own requirement when VFlow runs it without a console. Authority: Luis, by voice on 2026-12-05, written in the handoff. Limits as written there: (a) only after the person presses the Install button of that window, never automatic, never on a timer or retry; (b) only the packages named in the declared dependencies and ticked in the window; (c) ONE pip process at a time, started by that press, waited for, nothing left running; (d) into the Python that is running the parser, never another. The start check itself is automatic and only reads. Second exception inside the code: `InstallPanel.py` is the one file that names tkinter (the old "no Tk" test now allows exactly that file); no timer, no thread.

## Tests
130 in test_parser.py (19 new): console `can_answer`; screen routing (nothing missing opens nothing, the window's answer replaces the console question, no window keeps it); the not-installed last line and exit 1; real Pip process lines/exit code/stop; 9 window tests (missing ticked and found shown, this Python named, one pip for the ticked missing one, unticked not installed, failure stays and nothing retried, pip lines shown, close before install runs no pip, close during install stops it). The 9 window tests skip when there is no tkinter or no display.
Real runs (Python 3.12 venv without Black, virtual display): window closed -> exit 1 and the Not installed line; Install pressed (driven by code) -> real pip installed Black, parse PERFECT, exit 0; run again -> no window. Closed stdin (`<&-`) works. No display and no tty -> console question, NO, exit 1.

## Not exercised
A real human click on the window, Windows, and pythonw itself (a window opened by a pythonw process is the same Tk call).
