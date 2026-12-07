# PARSER_PYTHON_0.3.0

One area: how the parser talks to the person. Luis's voice design of 2026-12-04 (test log items 1 to 48).

## Changed
- **The panel is gone.** `app\Panel.py` and `app\PanelSession.py` are removed (REMOVE them from the working folder). Status prints to the console, the same on the command line and inside Zygote. `--no-panel` is gone with it (it now counts as an unknown argument).
- **`--open`**: `parse_Python.py --open <file.py>` opens the flow file the way the system opens it, after a PERFECT parse only (a flow file that is not perfect is not opened, and the console says so). Zygote adds it when its Output File Runner tick is on (Zygote's side).
- **`--version`**: prints the first line of `.zygote\VERSION.txt` and stops. It parses nothing.
- **No input file** (no arguments, or arguments it does not know): it says there is no input file, shows the format and the help, and waits for Enter before it closes. Nothing is a default.
- **Overwrite question**: if `<file.py>.vfc` is already there the console asks `... already exists. Overwrite it? [YES/NO]`, naming the file. NO (or no answer): "Cancelled: nothing was parsed and nothing was changed." and exit code 1. This also means no install is asked in a cancelled run.
- **Missing component**: the console asks `Black is needed and is not installed. Install it now? This runs: <python> -m pip install black [YES/NO]`. YES runs ONE pip process into the Python that is running the parser, then the original run goes on. NO stops and prints the pip line. What is missing is read from `app_tree\dependencies.json` (Needs.py), never listed in code. Works from the command line and in a deployed copy.
- **Question marker (Zygote buttons)**: every YES/NO question is printed the same way, with a marker word in front when the Zygote core data file gives one, so Zygote's Run can show Yes and No buttons. The parser has no code that detects Zygote. See "Provisional" below.
- **Declared dependency**: `dependencies.json` lists the marker file (`.zygote\core\app\data\console_questions.json`). The drag-and-drop entry (tkinterdnd2) is gone with the panel.

## New files
`app\Console.py` (YES/NO question, wait for Enter), `app\Install.py` (the install question and the one pip process), `app\OpenFile.py` (open by association). `app\Needs.py` stays.

## Doctrine, flagged (exceptions are written down)
1. **Missing marker file does not stop a run** (declared exception to fail-loud; reason: a convenience file must not kill a parse). The parser prints one loud note naming the file, asks in plain words, and carries on. Typing YES/NO still works.
2. **OpenFile.py is the one platform-specific place** (declared exception; reason: no single Python call opens a file by association on Windows, macOS and Linux). Nothing else looks at the platform; a test checks it.
3. **Subprocesses**: pip, one per confirmed package, started only by the typed YES (approved 2026-12-04); `--open`, one `open`/`xdg-open` process on macOS/Linux and none on Windows, only when `--open` is typed. No loop, no retry, no timer, nothing left running. The pip run is waited for; the opener is the user's (the parser does not track it).
4. **A console with no input** (closed stdin) answers NO to every question and says so, and does not wait for Enter. Nothing starts without a typed YES, and nothing hangs.
5. An answer that is not YES, Y, NO or N is taken as NO and the console says so.

## Provisional (decide with Zygote)
The marker file's name and format (`.zygote\core\app\data\console_questions.json`, one key `"marker"`) are NOT decided. They are written once in `Console.py` (MARKER_FILE, MARKER_KEY). This project does not write into the protected core, so until the core ships the file the parser prints its note and asks in plain words.

## Not done in this build
- The deployed start launcher named in capitals (PARSER_PYTHON.bat) is Zygote's Deploy, not this project (see the handoff, section 5).
- Whether Zygote's Run can take typed input or shows Yes/No buttons is Zygote's side (handoff 1g, 1h).

## Tests
83 in test_parser.py (20 new, 11 panel tests removed): Asker, Install, OpenFile, main route, overwrite/open/missing-component runs, doctrine checks (no timer, no Tk, no function in a function, platform in one module). Real runs also done: `--version`, no input, overwrite yes/no/closed stdin, `--open`, and Black missing in a clean environment (NO printed the pip line; YES installed Black and went on to a PERFECT parse).
