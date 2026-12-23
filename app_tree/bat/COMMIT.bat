@echo off
setlocal EnableExtensions

rem Scope this commit to EXACTLY the project folder (two folders above app_tree\bat).
rem Do not climb to the repository root and do not broaden the TortoiseGit path.
for %%I in ("%~dp0..\..") do set "PROJECT_DIR=%%~fI"
pushd "%PROJECT_DIR%" >nul 2>&1 || (
  echo Could not open project folder:
  echo "%PROJECT_DIR%"
  pause
  exit /b 2
)

rem THE VERSION IS READ, NEVER TYPED.
rem VERSION.txt is the one place a release number lives; this reads it.
set "PROJECT_VERSION="
for /f "usebackq delims=" %%V in ("%PROJECT_DIR%\.zygote\VERSION.txt") do if not defined PROJECT_VERSION set "PROJECT_VERSION=%%V"
if not defined PROJECT_VERSION (
  echo.
  echo Could not read .zygote\VERSION.txt in:
  echo "%PROJECT_DIR%"
  echo.
  pause
  popd
  exit /b 4
)

rem Validate only that this exact folder is somewhere inside a Git working tree.
git -C "%PROJECT_DIR%" rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 (
  echo.
  echo This project folder is not inside a Git working tree:
  echo "%PROJECT_DIR%"
  echo.
  echo A new project has no repo until its first build is done: that is normal. Create the repo from the first build,
  echo then adapt this file to it - see START_HERE.md, "After the first build" - then run it again.
  echo COMMIT.bat will not search upward for another project and will not use C:\.
  echo.
  pause
  popd
  exit /b 3
)

set "TG="
for %%P in (TortoiseGitProc.exe) do if not "%%~$PATH:P"=="" set "TG=%%~$PATH:P"
if not defined TG if exist "%ProgramFiles%\TortoiseGit\bin\TortoiseGitProc.exe" set "TG=%ProgramFiles%\TortoiseGit\bin\TortoiseGitProc.exe"
if not defined TG if defined ProgramFiles(x86) if exist "%ProgramFiles(x86)%\TortoiseGit\bin\TortoiseGitProc.exe" set "TG=%ProgramFiles(x86)%\TortoiseGit\bin\TortoiseGitProc.exe"
if not defined TG (
  echo.
  echo TortoiseGitProc.exe was not found.
  echo Install TortoiseGit or add its bin folder to PATH, then run COMMIT.bat again.
  echo.
  pause
  popd
  exit /b 2
)

set "MSG=%TEMP%\PROJECT_COMMIT_%RANDOM%_%RANDOM%.txt"
>"%MSG%" echo %PROJECT_VERSION%
>>"%MSG%" echo.
rem ---------------------------------------------------------------------------
rem RELEASE NOTES - rewritten with every version bump, describing THAT build.
rem One line per change, newest first, in the order someone reviewing the diff would want it.
rem ---------------------------------------------------------------------------
>>"%MSG%" echo - PARSER_PYTHON_0.8.0: detect and recover. Every text gets a quick Python percent (new Detect.py). When Black cannot read it and it looks like Python, new Recover.py cuts out each broken statement, the strict path reads the rest, and each broken line becomes a blank generic row with the comment recovered line: plus the line as written; the last line is RECOVERED: ..., exit 0, the round trip is not run. Not Python: FAILED (detect). 188 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.8.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.9.0: the combine is on by default (runs of set, process, output, event in any mix become inline boxes, old type kept in each comment). --no-combine switches it off. 191 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.9.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.9.1: combine default and bare --combine are set and process only (output, event when named); comment-only rows never end a run. 192 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.9.1.md
>>"%MSG%" echo - PARSER_PYTHON_0.10.2: stem harness 0.1.3. app_tree/env is built on the first run even when nothing is missing; --version prints name, version and Zygote version; VERSION.txt has two lines. 223 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.10.2.md
>>"%MSG%" echo - PARSER_PYTHON_0.10.1: language.json moved to app_tree/language/PYTHON/, app_tree/user added. 219 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.10.1.md
>>"%MSG%" echo - PARSER_PYTHON_0.10.0: stem harness retrofit: language.json, extension window, combine breakers, own environment in app_tree/env with requirements beside it, window position in the footer. 217 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.10.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.7.0: output a program can read. PROGRESS lines in steps of five percent (percent of the source lines, each sent at once) while the file is walked, and the last line of a clean parse is PARSED: n rows written to file, the round trip is PERFECT. New Progress.py; the walker tells it the line of each statement. 154 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.7.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.6.0: no overwrite question (the code file is the source of truth). Existing .vfc is replaced; new Stamp.py reads VFlow's export fingerprint line from the code file (idle until VFlow stamps), keeps one backup file.bak.vfc when the flow was edited after the export, takes the stamp line out before parsing. 143 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.6.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.5.0: VFlow dependency panel. At every start the declared requirements are checked (read only); when one is missing and the console cannot answer, a window lists them with checkboxes and one Install button that runs ONE pip at a time into the running Python (doctrine exception, Luis's written authority, only on the press). Closed window or failed install exits 1 with Not installed: names. Needs: names. A terminal keeps the typed question. New InstallPanel.py. 130 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.5.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.4.1: VFlow failure report. Exit 0 only for a clean verified parse; every failure exits non-zero and the last line is one plain sentence FAILED (step): why, with the line of the source where a check difference starts; the printed difference is cut to 8 lines. No question can hang when the console has no input (closed stdin or no stdin object counts as NO). 111 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.4.1.md
>>"%MSG%" echo - PARSER_PYTHON_0.4.0: --combine [types]: a second pass wraps each run of two or more linear rows (set by default; event, process, output can be named) in ;@begininline / ;@endinline, each row a generic row with its old kind first in its comment; the export reads it back and the check runs on the written file. Overwrite question reads plainly (This will overwrite X. Yes or no?); the Zygote marker file, its note and its dependency entry are removed. 96 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.4.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.3.0: the panel is removed (Panel.py and PanelSession.py deleted); status prints to the console. New --open (open the flow file by the system's association after a perfect parse) and --version; no --no-panel. No input file: says so, shows the format and help, waits for Enter. Overwrite question (YES/NO) before an existing .vfc; missing component asks YES/NO and installs with ONE pip process per confirmed package. Question marker word from the Zygote core data file (provisional name); a missing file is said and the run goes on. 83 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.3.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.2.0: the panel. parse_Python.py opens a window by default (status, log, Install, program box, Run); --no-panel is the plain command line. Missing needs are read from dependencies.json; Install = one pip process per press; Run = one process per press with the .vfc as its parameter; no timer, no idle stop. 63 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.2.0.md
>>"%MSG%" echo - PARSER_PYTHON_0.1.5: SameProgram (are two Python files the same program with only things moved around, by AST). Notes: RELEASE_NOTES_PARSER_PYTHON_0.1.5.md
>>"%MSG%" echo - PARSER_PYTHON_0.1.4: one tab for each level of four spaces inside a var box; the export reads a tab as one level. Notes: RELEASE_NOTES_PARSER_PYTHON_0.1.4.md
>>"%MSG%" echo - PARSER_PYTHON_0.1.3: RUN.bat does not pause at the end. Notes: RELEASE_NOTES_PARSER_PYTHON_0.1.3.md
>>"%MSG%" echo - PARSER_PYTHON_0.1.2: the white space in front of a var box is left off its rows and the export indents from where the box stands; read_rows can return the begin and end marks; 36 tests. Notes: RELEASE_NOTES_PARSER_PYTHON_0.1.2.md
>>"%MSG%" echo - Vars: a list, dictionary, set or tuple assigned over several lines is written between the notes ;@beginvar and ;@endvar, each line a generic row. VFlow draws it as one box; the legacy tool skips the notes.
>>"%MSG%" echo - Black runs at 100 on both sides of the check (RoundTrip.LINE_LENGTH).
>>"%MSG%" echo - New test_files\test1.py: legal Python that runs, with every structure the parser handles. RUN.bat pauses at the end.
>>"%MSG%" echo - Notes: RELEASE_NOTES_PARSER_PYTHON_0.1.1.md and RELEASE_NOTES_PARSER_PYTHON_0.1.0.md, and SYNC_exporter_with_VFlow.md for what VFlow must take from FlowToPy.py.
>>"%MSG%" echo - Tests: app_tree\tests\test_parser.py (42), RUN_TESTS.bat. The parser parses itself and every sample file; all round trip.
>>"%MSG%" echo - New RUN.bat: runs app\parse_Python.py with what you give it (no file name: help).
>>"%MSG%" echo - Check: the flow file is read back, exported by FlowToPy.py, run through Black and compared with the Black source; a difference is printed and saved as file.py.roundtrip.txt.
>>"%MSG%" echo - New parser: Black, then one AST pass writes the .vfc rows; no commented copy of the source. The old comment route is kept in app\extras.
rem IMPORTANT: /path is PROJECT_DIR, not the parent Git root.
"%TG%" /command:commit /path:"%PROJECT_DIR%" /logmsgfile:"%MSG%" /closeonend:2
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo TortoiseGit returned error code %RC%.
  pause
)
del /q "%MSG%" >nul 2>&1
popd
exit /b %RC%
