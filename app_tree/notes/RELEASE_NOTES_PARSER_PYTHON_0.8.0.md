# PARSER_PYTHON_0.8.0

One area: text that Black will not take. Source: Luis's design talk of 2026-12-06 (voice): pasted fragments and half-written code must still give a flow file; VFlow is where the user fixes the rest.

## What changed
1. **Detect.py (new): a quick look at the text, always.** `detect NN% Python` is printed for every file. 100 when Python's own parser takes it. Otherwise lines are counted: Python-looking (block header ending in a colon, import, return, pass, raise, a decorator, an assignment, a call), foreign (a `;` or brace at the end, `//`, `function`/`var`/`#include` starts) and unknown; the percent is Python-looking lines plus a quarter of the unknown ones, over all. Nothing is run or imported. It never stops a parse by itself.
2. **Recover.py (new): the path when Black fails.** Black runs as before; if it takes the text, nothing changes (PARSED). If it fails and the text is 50 percent Python or more:
   - Python's parser says the line where it breaks; the whole statement that holds it (the tokenizer says which lines) is cut out and replaced by one placeholder statement at the same indentation, and the text is parsed again, until it parses;
   - then the ONE strict path takes over (Black, the AST, PyToFlow.Walker). There is no second mapping of Python to rows (doctrine: one code path);
   - each placeholder becomes one blank generic row for each line it replaced; the comment is `recovered line: ` followed by the line exactly as written, leading white space kept (so a later fix, or VFlow's swap, can restore the indentation);
   - a block header that was cut (`if x ==:`) becomes a branch row with no text and the same comment, so its body keeps its place in the diagram;
   - when Python's parser cannot be made to take the text, or Black refuses the cut text, the WHOLE text is recovered: each line a blank generic row. The run says why.
3. **Not verified.** The round trip is not run on a recovered parse (the broken lines export flat, an indentation mistake would make it lie). The line `check      not run: ...` says so.
4. **The last line and the exit code.** `RECOVERED: <n> rows written to <flow file>, <k> lines could not be parsed (blank generic rows marked 'recovered line'), not verified`, exit 0 (Luis: zero is good, anything else is bad; the word on the last line says which). A text below 50 percent that Black cannot read ends `FAILED (detect): this does not look like Python (N% Python) and Black cannot read it: <Black's message with its line and column>`, exit 1, nothing written. The percent 50 is a constant (`Detect.MIN_PYTHON`) and is MY choice: tell me if it should be higher or lower.
5. `--open` opens a recovered flow file too (the editor is where it is fixed). `--combine` works on it.
6. **A walk failure on clean Python stays a failure** (FAILED (parse)): that is a parser bug and recovery would hide it.

## Doctrine exception (flagged, with the reason)
Fail-loud says "best fallback is no fallback". This is a fallback. Reason, in Luis's words: for broken or partial text there is always a path; recoverable structure becomes flow code; the editor is where the rest is fixed. What keeps it from being silent: the `RECOVERED` word on the last line, `detect` and `recover` lines on the console, every broken line kept in a comment marked `recovered line:`, no round trip claimed. Needs Luis's approval of the flag.

## For VFlow
Exit 0 no longer means "verified". VFlow reads the last line (first word PARSED, RECOVERED or FAILED) if it wants to tell them apart, and can show the rows whose comment starts `recovered line:`. See the handoff `HANDOFF_Parser_Python_to_VFlow_status_lines.md`.

## Tests
188 in test_parser.py (34 new over 0.7.0): Detect (parses, undefined names, broken Python, loose else, JavaScript, C, plain words, comments, runs nothing); Recover (pieces, an unclosed bracket, a good statement around a broken one, indentation kept in the comment, a broken header keeps its body, a statement over lines gives one row each, an unclosed bracket at the end, a loose else, a header with no body (middle and end), an indented line for no reason, nothing lost, the whole text when the cut text cannot be taken or Black refuses it, the placeholder never reaches a row); the whole run (exit 0, RECOVERED last, PROGRESS first, rows and comments in the file, no round trip, a clean file is not recovered, JavaScript ends FAILED (detect) with no file, the source is untouched, --open, a walk failure is still a failure, --combine). Four older tests used broken Python as their "not Python" file; they now use JavaScript (a broken Python file is recovered since this build).

## Not exercised
VFlow opening a file with a blank branch row (`branch();//` with a comment). The Detector on other languages than the few tried. Windows.
