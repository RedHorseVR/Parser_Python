# PARSER_PYTHON_0.4.0

One area: the second pass `--combine`, plus two small pins from the 0.3.0 test. Luis's voice design of 2026-12-04.

## --combine
`python app\parse_Python.py <file.py> --combine [types]`
- **When**: after the parser has mapped everything to flow rows and before they are written. It is a second pass over the finished rows, not part of the parse. The round-trip check then runs on the written file, so a block the export cannot read back to the same code fails loudly. The pre-combine rows live in memory only; no extra file.
- **What**: each run of two or more consecutive rows whose kind is one of the named types is wrapped in `;@begininline` and `;@endinline`. A single row is left alone.
- **Types**: the linear kinds only: `set`, `event`, `process`, `output`. The list is derived in `FlowToPy.py` (everything that does not open, close or divide something), never typed. A bare `--combine` means `set` (declared by Luis). `--combine set process` lets sets and processes mix in one run. A compound row (input and end, branch and bend, loop and lend, path), a note, or a generic row is never touched and ends a run. A type that is not linear (`--combine branch`) is said, and nothing is parsed.
- **Rows inside a box**: they are written as `generic` rows so VFlow reads them with no change. Each row's comment is its old kind, a space, then the comment it already had (just the kind when it had none): `generic(end_line = node.end_lineno - 1);// set  keep`. The export (`FlowToPy.py`) reads the first word of a generic row's comment inside an inline box as the kind it had and writes the row as it was.
- **Where the file goes**: put the file BEFORE `--combine` (or end the types with another flag, as in `--combine set --open file.py`). `--combine set file.py` takes `file.py` as a type and says so.
- **Not collapsed**: the first row of a statement over several lines (a string) is followed by generic rows; it is not put in a run, so those lines stay together.
- The output line: `combine    63 rows of set in 23 inline boxes`.

## Pins from the 0.3.0 test
- The overwrite question reads `This will overwrite test.py.vfc. Yes or no?`; the install question ends `Yes or no?`.
- The Zygote marker file, the "buttons are off" note and the marker's dependency entry are removed (Luis: the buttons are not needed). The question is printed as it is.

## Doctrine, flagged
1. **Comment convention in a generic row** (new): inside an inline box a generic row whose comment starts with a linear kind word is read as that kind. A hand-made generic row with a comment that starts with such a word (`set`, `event`, `process`, `output`) would be read as that kind. Flagged; the export of such a row is the same text either way except the comment.
2. **A comment-only row** (a `set` row with no text) counts as a `set` and is collapsed with its neighbours; a run of two comment lines becomes a box. Flagged; say if comment lines should end a run.
3. No new subprocess, no timer, no function in a function, nothing started.

## Not done / VFlow side
- Whether VFlow draws `;@begininline` as one box and keeps the kind names: untested here (VFlow's reader is not in this project). Luis: feed the files to VFlow, let VFlow work out keeping the names, then the parser drops the comment workaround.
- Deployed launcher name in capitals, marker file: Zygote's side, see the handoff.

## Tests
96 in test_parser.py (13 new, marker tests removed): the linear list derived, runs, single rows, mixed types, compound rows ending runs, multi-line statement rows, the export identical before and after, every sample and the parser's own files round trip with all four kinds combined, argument forms, a non-linear type, a file after the types. Real runs also done on test.py, test1.py and four parser files with `--combine set event process output`: all PERFECT.
