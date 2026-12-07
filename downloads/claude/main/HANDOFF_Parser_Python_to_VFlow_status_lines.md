FROM Primary (Parser_Python) FOR VFlow
# Parser_Python 0.7.0 to 0.9.0: status lines VFlow can read, what exit 0 means, and inline boxes by default

Source: Luis's design talk of 2026-12-06. VFlow starts the parser through the system (blocking), then looks for `<code file>.vfc`. VFlow reads no output today. From 0.7.0 the parser prints lines made to be read, and from 0.8.0 it can finish a broken file as RECOVERED. Nothing here is needed for the old way to keep working: VFlow can keep ignoring the output and still gets its flow file.

## 1. What VFlow has to change to read the lines (VFlow's side)
Start the parser with its standard output captured (a pipe) and read it line by line while it runs, instead of a plain system call that waits and reads nothing. It stays an independent OS process with its own Python (that is Luis's bridge: nothing is imported). The parser sends every line at once (flush), so a line is there as it is printed. One process, started by the user's action as before; the parser reads no input (stdin closed is fine).

## 2. The lines (match on the FIRST WORD, never on the friendly text)
| first word | when | example |
|---|---|---|
| `PROGRESS` | while the file is walked; steps of 5 percent, each once, never going back; first `PROGRESS 0%`, last `PROGRESS 100%` | `PROGRESS 45%` |
| `PARSED:` | LAST line of a clean parse; the round trip was checked and is PERFECT | `PARSED: 146 rows written to C:\x\a.py.vfc, the round trip is PERFECT` |
| `RECOVERED:` | LAST line when Black could not read the file but it looks like Python; the flow file IS written, NOT verified (0.8.0) | `RECOVERED: 11 rows written to C:\x\a.py.vfc, 4 lines could not be parsed (blank generic rows marked 'recovered line'), not verified` |
| `FAILED (<step>):` | LAST line of a failure; steps: read, black, parse, combine, write, check, needs, start, detect, recover | `FAILED (detect): this does not look like Python (0% Python) and Black cannot read it: ...` |

Other lines (`parse_Python <path>`, `  detect     91% Python`, `  recover ...`, `  parse ...`, `  check ...`) are for people; do not parse them. The percent is lines of the source (as Black writes it), so a bar filled left to right from the PROGRESS number is honest for a long file.

## 3. Exit code (Luis: zero is good, anything else is bad)
- 0: a flow file was written. The LAST line says which: PARSED (verified) or RECOVERED (not verified).
- 1: nothing usable (the last line is FAILED). 2: arguments that cannot be used.
So exit 0 no longer means "verified": 0.4.1 said so, 0.8.0 changes it. A host that wants to show "recovered" reads the last line's first word.

## 4. What a RECOVERED flow file holds (0.8.0)
- Every piece the parser could read is a normal row.
- Every statement it could not read is one BLANK generic row for each of its lines: `generic(` + the end mark + ` recovered line: <the line exactly as written, leading white space kept>`. The text of the row is empty; the original line is in the COMMENT, so nothing is lost and VFlow's swap can bring the text into the box.
- A broken block header (`if x ==:`) is a row of the same kind as a header with NO text and the same comment (kind branch, then path, then bend), so its body stays in the diagram. VFlow should accept `branch`, `path` rows with an empty text. This is the one thing I could not test here: please open a recovered file (a sample is in Parser_Python test: any file with a broken line) and tell me if VFlow draws it.
- Marker to find them: the comment starts with `recovered line: `. VFlow may highlight those rows.
- If Python's parser cannot be made to take the text even with the broken statements cut out, the WHOLE text is recovered: every line a blank generic row with the line in the comment. The console says why.
- Not recovered: a text below 50 percent Python (Detect.MIN_PYTHON, my choice) ends `FAILED (detect)`, no flow file.

## 5. Inline boxes by default (0.9.0, Luis's decision by voice)
- Every parse now wraps each run of two or more linear rows (set, process, output, event, in any mix) in `;@begininline` ... `;@endinline`. Each row inside is written as a generic row, and its comment starts with its old type (`// set`, `// process`, ...), then any comment it already had.
- VFlow draws the run as ONE box; the old types sit in the box's multi-line comment. This is expected, not a bug: a file dropped into VFlow now gets boxes where it got flat rows before.
- Off switch: `--no-combine` after the file name (then no boxes). `--combine [types]` still chooses the types; a bare `--combine` now means all four.
- If VFlow starts the parser itself, it needs to pass nothing for the default; add `--no-combine` only if the user wants flat rows.
- Not tested here: how VFlow draws the boxes and the multi-line comment.

## 6. Debugging a failed second parse (Luis: the first parse works, the second on the flow fails, the .vfc was deleted, cause unknown)
- Capture ALL of the parser's output (every line, not only the last) and write it to VFlow's log when the exit code is not 0. The last line is `FAILED (<step>): <why>`; the lines before it show how far the parse got (`detect NN% Python` is printed before Black runs).
- The step names where it broke: read, black, parse, combine, write, check, needs, start, detect, recover.
- Please send me that full output for the failing run (or the log file). Without it I cannot tell the cause; from the parser side nothing is kept between runs, and it overwrites `<file>.vfc` with no question.

## 7. Questions for VFlow
1. Can VFlow start the parser with the output captured and read it line by line (section 1)?
2. Does VFlow draw a row with empty text and a comment (blank generic, and empty branch/path)?
3. Does a dropped file now show inline boxes with the type comments as expected (section 5)?
4. Still open from the export fingerprint handoff: the stamp format (`;@exportfingerprint sha256 <hex>` in the export header). Unchanged by this.

Parser version: 0.9.0 (0.7.0 carries the PROGRESS and PARSED lines; 0.8.0 adds RECOVERED and detect; 0.9.0 makes the combine the default).
