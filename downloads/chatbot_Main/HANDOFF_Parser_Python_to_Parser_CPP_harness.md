FROM Primary (Parser_Python) FOR Parser_CPP
# Parser_CPP: take the Parser_Python harness, replace the language

Source: Luis's voice talk of 2026-12-07. Luis starts a NEW project, Parser_CPP, parallel to Parser_Python. He has a prototype C parser outside Zygote that starts with a folder of files. He will generate a ZIP of Parser_Python (0.9.1) and give it to you together with this handoff. The aim: keep everything in the interface and harness exactly as it is, and replace only the language Python with C++ (the name he gave is "parse CPP"). Parser_Python goes on as it is.

Read START_HERE.md and the doctrine in the ZIP first, as always. This file only tells you what to keep, what to replace, and what is open.

## 0. Decisions Luis has made (voice, 2026-12-07). These replace anything below that says otherwise.
1. **Route: a tree, like Parser_Python (the "app tree model"), not the prototype's comment route.** Version 1 reads the code as a tree, writes rows, writes the .vfc and runs the round-trip check. The prototype (Parser_CPP.zip from Luis: cppParser.py, 827 lines, plus test samples) works by comments: clang-format, then regexes insert `// beginif`, `// endif` ... comments, then the comments are mapped to rows. It has no tree and no round-trip check. Use it for its row mapping (`get_VFC_type`: set, process, input, output, event), its clang-format settings (`.clang-format`, `vfc.yaml`) and its test samples, not as the design. **Tree source: libclang (Luis: "Clang is the one that works the best", and the prototype is wired to clang already).** The new chat lists every dependency (the Python `libclang` package, which carries the clang library in its wheel; clang-format) and shows the list to Luis for approval BEFORE building. Things to check and tell Luis: libclang needs compile arguments to parse well (language mode per extension: .c as C, .cpp and .h and .ino as C++), a file with missing includes still gives a tree with diagnostics, and it must run in-process (a library call, not a subprocess).
2. **clang-format: AUTHORIZED, ONE process per file, started only from the parse, nothing running between files.** (It installs with `pip install clang-format`; list it in `dependencies.json`. The prototype starts it with `os.popen`; use one clean start with a timeout and the exit code checked.) Any other subprocess must be proposed first.
3. **Input extensions: all four: .cpp, .c, .h, .ino.**
4. **Plain C and C++ are ONE project.** The prototype's two launchers (C++Parse.bat, cParse.bat) both ran the same program, so there is one parser. Luis's todo "make a .c parser that does ASM" is later work, not this build.
5. **Entry file: `parse_CPP.py`** (matches parse_Python.py). Project name: Parser_CPP.
6. **The prototype's `extras` (the older Arduino parsers inoCommentParser.py and _inoCommentParser.py, prettyClang.py, the xmind, Prompt.txt, testnewcode.py) go into the Zygote extras folder of the project.** Luis: not used right away, but good to carry.
7. **Do not carry over:** the old `.git` folder, `BackupVFC`, the `_` backup copies (`_ascii.c`, `_VFCMAIN.cpp`, `___VFCMAIN.cpp` ...), the `.lnk`, the odd empty files (`ascii.cascii.c`, `ascii.c_ascii.c`), and the `.bat` launchers (they parse arguments, have hard-coded paths and `pause`; the launcher rule says launchers stay dumb). Keep the test samples (`test/Winproc.cpp`, `VFCMAIN.cpp`, `VFC99.cpp`, `ascii.c`, `.ino` files) as test inputs.
8. The prototype has no Zygote shape (no app, app_tree, .zygote); the harness ZIP (Parser_Harness.zip, Parser_Python 0.9.1 without core and config) supplies it.

## 1. What the harness is (keep all of it)
A command-line program VFlow starts through the system. It reads a code file, writes `<code file>.vfc` next to it (a VFlow flow file), and checks itself by a round trip: code -> normalized text -> tree -> rows -> .vfc -> exported back to code -> compared with the normalized text. An empty difference is PERFECT. The file given is never changed.

The contract with VFlow (match on the FIRST word of a line; the rest is for people):
- `PROGRESS <n>%` in steps of 5, each once, 0 to 100, percent of the source lines; each line flushed at once.
- `PARSED: <n> rows written to <flow>, the round trip is PERFECT` (last line of a clean parse).
- `RECOVERED: <n> rows written to <flow>, <k> lines could not be parsed (...), not verified` (last line, exit 0).
- `FAILED (<step>): <why>` (last line of a failure). Steps: read, black (Parser_CPP: the formatter step, keep the idea, rename if you must and tell VFlow), parse, combine, write, check, needs, start, detect, recover.
- Exit codes: 0 = a flow file was written (PARSED verified, or RECOVERED not verified); 1 = failed; 2 = arguments that cannot be used. Luis: "zero is good, anything else is bad".
- Arguments: `<file>`, `--open <file>`, `--version`, `--combine [types]`, `--no-combine`. No file: help, wait for Enter, exit 0. Unusable arguments: help, exit 2.
- Overwrites `<file>.vfc` with no question. If the code file carries VFlow's export stamp (`;@exportfingerprint sha256 <hex>`) and the flow file on disk does not match it, the old flow file is kept once as `<file>.bak.vfc` first. (The stamp format is still a PROPOSAL waiting on VFlow; the comment sign is the language's own: for C++ the stamp line would be a `//` comment. Settle this with VFlow.)
- Missing requirements are read from `app_tree/dependencies.json`; a console asks yes/no, or a small Tk window with checkboxes and one Install button when nobody can type (VFlow's run). One pip process per confirmed package.
- The combine pass (on by default since 0.9.0, set and process only since 0.9.1): runs of two or more linear rows are wrapped in `;@begininline` ... `;@endinline`, each row becomes generic with its old kind first in its comment; a comment-only row never ends a run. `--no-combine` switches it off.
- Detect and recover (0.8.0, approved by Luis as a doctrine exception, 50% cutoff approved): a quick percent of how much of the text looks like the language; when the formatter cannot read the text and it looks like the language, broken statements become blank generic rows whose comment is `recovered line: ` plus the line as written; the round trip is not run; below 50% it is `FAILED (detect)`.

## 2. File by file: keep, replace, or write new
KEEP as they are (language free; copy and rename only what names Python):
- `FlowFile.py` (how a row is written and read, the footer), `Combine.py`, `Progress.py`, `Console.py`, `Install.py`, `InstallPanel.py`, `Needs.py`, `OpenFile.py`, `SameProgram.py`, `Stamp.py` (check the comment sign), `app/README.md` layout, `app_tree/bat/*` (COMMIT.bat and launchers; launchers stay dumb), `app_tree/tests/` structure.
- `parse_Python.py` is the entry: the order of the steps and every printed line stay; only the language steps inside change. Rename the file (Luis's name for the project: Parser_CPP; the entry name is his to confirm).

REPLACE (this is the language):
- The formatter step (Python: Black, line length 100, in memory). C++ needs one canonical shape of the source. clang-format is the obvious candidate. It is a PROGRAM, not a library: using it means a subprocess. Luis has authorized ONE process per file (section 0).
- The tree (Python: `ast`, which ships with Python). C++ has no such thing. Luis chose libclang (section 0); tree-sitter stays a fallback idea only if libclang cannot be installed from pip on his machine. Luis has a prototype C parser outside Zygote: ask him for it; it may decide this. Whatever you pick goes in `dependencies.json`.
- `PyToFlow.py` (the AST as rows) -> the C++ walker. `PyComments.py` (comments the AST does not keep) -> likely a tokenizer/scan step for `//` and `/* */`.
- `FlowToPy.py` (rows back to code, the check's half) -> rows back to C++. VFlow carries a copy of these export rules, so a change in how rows map to code must be told to VFlow in a handoff.
- `Detect.py` (regexes for Python-looking lines) and `Recover.py` (cuts a broken statement, uses `ast.parse` to find the error line) -> C++ versions. Recover's idea carries over (find the broken statement, replace by a placeholder, parse the rest, turn the placeholders back into blank generic rows) but the error finder is yours to design; tree-sitter reports error nodes, which makes it easier.
- `RoundTrip.py` (Black on both sides and the difference) -> the same idea with the C++ formatter.
- Tests: keep the structure and the style (each fixed bug gets a regression test; tests run before any build is handed over).

## 3. Rows (what the parser writes)
Row kinds in the .vfc: set, process, output, event (linear); input and its end, branch with path and bend, loop and its lend (compound); generic (the line exactly as it is); notes (`;` lines such as inline-box marks). `FlowFile.KINDS` is the list. Map C++ statements onto these the way Python's were: assignment and calls as set/process/output, `if` as branch/path/bend, loops as loop/lend, a function or class as the block kinds Python's def and class use. Where C++ has something Python does not (preprocessor lines, `#include`, `#define`, templates, namespaces, `switch`, `do { } while`, `goto`, labels, macros), say so to Luis and VFlow before inventing a row kind: a generic row holding the line is always allowed, and is the safe default. The preprocessor is the hardest part: the round trip must reproduce it exactly.

Be honest early about the round trip: C++ cannot be parsed fully without the build's include paths and defines. Decide with Luis what PERFECT means here (probably: the text of the file only, no includes expanded, no macros expanded) and write that into the notes.

## 4. Rules that apply (Luis's doctrine; the ZIP carries DOCTRINE.md)
- ONE area per iteration; ask before continuing when something needs deciding. Do not build until Luis says "build zip".
- A returned ZIP is named exactly like the ZIP he sent, with the version raised, and the message that delivers it says PULL REQUEST in capital letters. A handoff's FIRST line is "FROM <this chat> FOR <the chat or project that gets it>".
- Every build reply: first a numbered gaps list (what could not be tested), then numbered tests starting with WHERE in capitals, then the regression-test list, then which easy pins were bagged. COMMIT.bat is updated on every version bump. Warn when files must be removed. Tests run before any build is handed over. Say what could not run in the sandbox (Windows, a real VFlow).
- Never define a function inside a function (use a class or a utility module). Launchers stay dumb. No marker files. Minimize subprocesses: propose before building (count and limits). No Windows-only code (OpenFile.py is the one declared platform-specific place). Best fallback is no fallback: recovery is the one declared exception and stays loud.
- Exceptions to the doctrine are flagged with a written reason before approval.
- Log only while Luis tests by voice; build when he says build zip.

## 5. Open items
1. Dependencies: list them for Luis before building (libclang from pip, clang-format from pip); confirm the pip `libclang` wheel loads on his Windows Python.
2. What PERFECT means for C++ (the file's own text only, no includes or macros expanded, probably). Write it into the notes and tell Luis.
3. Row mapping for what Python does not have: preprocessor lines, templates, namespaces, `switch`, `do { } while`, `goto`, labels, macros, Arduino `setup`/`loop`. A generic row holding the line is the safe default; the prototype already maps `#include` and `#define` to event rows and function headers to process or input rows (see its `get_VFC_type`); say what you keep.
4. VFlow side (a separate handoff to VFlow when the contract is settled): a C++ language key in the Parsers section, the export rules for C++ rows, and the stamp comment sign (`//`).
5. VFlow still has to read the output through a pipe (see HANDOFF_Parser_Python_to_VFlow_status_lines.md), and the inline boxes with comments are untested in VFlow. Parser_Python 0.9.1 is the reference build.

Where Parser_Python stopped: version 0.9.1, 192 tests passing, delivered as Parser_Python_12-06-1438_PARSER_PYTHON_0.9.1_KNOO.zip; waiting on Luis's test of it in VFlow.
