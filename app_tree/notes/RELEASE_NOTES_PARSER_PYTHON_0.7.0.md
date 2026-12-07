# PARSER_PYTHON_0.7.0

One area: what the parser prints for a program that reads it. Source: Luis's design talk of 2026-12-06 (voice). VFlow starts the parser through the system and can read standard output; it fills a status bar from what is printed. The same lines work on a command line and for the parser as a product of its own.

## What changed
1. **PROGRESS lines.** `PROGRESS 0%` when the walk starts, then `PROGRESS 5%`, `PROGRESS 10%` ... `PROGRESS 100%`. The percent is lines: the line of the statement being written, over the number of lines of the source as Black writes it. A step is printed once and never goes back; a statement that jumps over steps prints the step it reached. At most 21 lines for any file. (Luis: five percent steps; one percent is too fine.)
2. **The PARSED line.** The last line of a clean parse is `PARSED: <n> rows written to <flow file>, the round trip is PERFECT`. The last line of a failure is still `FAILED (<step>): <why>` (0.4.1). A host should match on the first word.
3. **Every line is sent at once** (`flush`, and line buffering switched on in main), so a program that reads the pipe sees PROGRESS while the parse is running and not all at the end.
4. **Exit codes unchanged:** 0 clean, 1 failed, 2 arguments that cannot be used.

## How it is built
New `Progress.py` (a small class: total lines, a print function). `PyToFlow.Walker` takes an optional progress and tells it the first line of every statement (`block`); with none given it is silent, so every other caller is unchanged. `parse_Python.walk_with_progress` ties them together.

## For VFlow
VFlow reads this only if it starts the parser with the output captured (a pipe), not with a plain system call that waits and reads nothing. That is VFlow's change; it is in the handoff `HANDOFF_Parser_Python_to_VFlow_status_lines.md`.

## Doctrine
No exception. No new process, no file, no timer.

## Tests
154 in test_parser.py (11 new): steps of five percent and no step twice; never goes back; at most 21 lines for 100 000 lines; a line past the end is the end; an empty text does not divide by zero; the walker tells the line of each statement; a walk with no progress is silent; a clean run prints PROGRESS first, ends with PARSED and the steps only go up; PARSED is last also after --open; a failure ends with FAILED and prints no PARSED; every line is flushed. Two older tests that replaced the walk were updated for its new argument; the line limit in the cut-difference test is 50 because the PROGRESS lines come first.

## Not exercised
A host reading the pipe live (VFlow). Windows.
