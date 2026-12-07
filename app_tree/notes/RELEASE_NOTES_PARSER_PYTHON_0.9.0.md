# PARSER_PYTHON_0.9.0

One area: the combine is ON by default. Source: Luis's voice design talk of 2026-12-06 (the flow chart should be compact by default).

## What changed
1. **Default reversed (flagged, Luis said yes).** Before: no flag, nothing combined. Now: every parse wraps each run of two or more linear rows (set, process, output, event, in any mix) in `;@begininline` ... `;@endinline`. Each row becomes generic and keeps its old type first in its comment (`// set`); VFlow draws one box with a multi-line comment saying what each object was.
2. **`--no-combine`** switches it off. `--no-combine` with `--combine` is unusable arguments (exit 2, help shown).
3. **`--combine [types]`** still chooses the types; a bare `--combine` now means the same four as the default (it meant set only before).
4. The round trip still runs on the combined file and stays PERFECT.

## Effect to know
A drop from VFlow now writes inline boxes. Original types live only in the row comments until VFlow reads them.

## Doctrine
No exception; no new process or file.

## Tests
191 (3 new: default on, --no-combine flat, both flags refused; argument tests updated).
