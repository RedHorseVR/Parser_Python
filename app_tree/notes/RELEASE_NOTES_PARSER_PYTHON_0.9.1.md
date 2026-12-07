# PARSER_PYTHON_0.9.1

One area: the combine defaults. Source: Luis's voice decisions of 2026-12-06 (after 0.9.0).

## What changed
1. **Default and bare `--combine` = set and process only** (0.9.0 had all four). Output and event rows are combined only when named: `--combine set process output event`.
2. **A comment-only row does not end a run**, whatever types are named. It is written inside the box as an empty generic row holding the comment (its old kind, `set`, stays first in the comment so the export is exact). A run is boxed only when it has two or more rows and at least one row of a named type, so comments alone never make a box when `set` is not named.
3. `--no-combine` unchanged.

## Checked in the code
The parser writes a comment-only line as a set with no text and the comment (Luis guessed "a set"): confirmed.

## Doctrine
No exception. Luis approved the recovery exception and the 50% cutoff earlier (voice).

## Tests
192 (new: comment row passes through a run; output combined only when named; comments alone make no box).
