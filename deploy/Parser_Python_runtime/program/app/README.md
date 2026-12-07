# app

The program. Start: `python parse_Python.py <file.py>` (parse, print, stop), runs of linear rows are wrapped in inline boxes by default (0.9.0), `--no-combine` (switch that off), `<file.py> --combine [types]` (choose the types), `--open <file.py>` (then open the flow file by the system's association), `--version`. No file: it says so, shows the help and waits for Enter.

| file | job |
|---|---|
| parse_Python.py | the entry: Black, the AST pass, the file, the check |
| PyComments.py | reads the comments and strings the AST does not keep |
| PyToFlow.py | the AST as flow rows (the parser) |
| FlowFile.py | how a row is written and read, and the footer |
| FlowToPy.py | the rows as Python (the check's half; VFlow carries a copy of these rules) |
| RoundTrip.py | Black on both sides, and the difference |
| Needs.py | what `app_tree\dependencies.json` says is required, and what is not installed |
| Console.py | the yes/no question and "press Enter to close" |
| Detect.py | a quick look: how much of a text is Python (a percent; never stops a parse by itself) |
| Recover.py | the parse of a text Black will not take: broken statements become blank generic rows marked `recovered line:` |
| Progress.py | the PROGRESS lines: how far into the file, in steps of five percent |
| Combine.py | the second pass of --combine: runs of linear rows become inline boxes |
| Install.py | the install question for what is missing, and its ONE pip process per confirmed package |
| OpenFile.py | open a file by the system's association (the one platform-specific place) |

`extras` holds older versions (the comment route).

## Exit code and failure line (0.4.1)
Exit 0 only for a clean, verified parse. Exit 1: the parse did not finish or was cancelled. Exit 2: arguments that cannot be used. The LAST line printed on a failure is `FAILED (<step>): <why>` (steps: read, black, parse, combine, write, check, needs, start). No question waits for input: a closed or missing console counts as NO.

## Detect and recover (0.8.0)
Every text goes through Detect first: `detect NN% Python` (100 when Python's parser takes it; otherwise a count of the lines that look like Python, the ones that look foreign, and the rest). Then Black. If Black takes it, the parse is as before (PARSED). If Black fails and the percent is 50 or more, Recover reads what can be read: Python's parser says where it breaks, the whole statement is cut out and replaced by a placeholder, and the strict path (Black, the AST, PyToFlow) does the rest, so there is one mapping of Python to rows. Each cut statement becomes one blank generic row for each of its lines; the comment is `recovered line: ` and the line exactly as written, leading white space kept. A broken block header keeps its body: its row (branch, path, bend) has no text and the same comment. The check is not run; the last line is `RECOVERED: <n> rows written to <flow file>, <k> lines could not be parsed (...), not verified`; exit 0. Below 50 percent the last line is `FAILED (detect): this does not look like Python (...)`. If Python's parser cannot be made to take the text even with the broken statements cut, the whole text is recovered line by line and the run says why.

## Output a program can read (0.7.0)
While the file is walked the parser prints `PROGRESS 0%`, `PROGRESS 5%` ... `PROGRESS 100%`: the percent is the line of the statement being written over the lines of the source (as Black writes it); a step is printed once, at most 21 lines, each sent at once (a program that reads the pipe sees it live). The last line of a clean parse is `PARSED: <n> rows written to <flow file>, the round trip is PERFECT`; the last line of a failure is still `FAILED (<step>): <why>`. A host matches on the first word (PROGRESS, PARSED, FAILED), not on the friendly text.

## Missing requirement: the window (0.5.0)
If a required package is missing and nobody can type at a console (VFlow's run, pythonw), a window lists the requirements with checkboxes and one Install button. Install runs one `pip install` at a time into the Python that runs the parser. Closing the window ends the run with exit 1 and `Not installed: <names>. Needs: <names>.` In a terminal the typed yes/no question is kept.

## Overwriting the flow file (0.6.0)
No question is asked. An existing `<file>.vfc` is replaced. If the code file carries VFlow's export stamp (`;@exportfingerprint sha256 <hex>` in a comment) and the flow file on disk does not match it, the flow was edited after the export: it is kept once as `<file>.bak.vfc` (one backup, replaced each time) before the overwrite. A code file with no stamp is just overwritten. See Stamp.py.
