# PARSER_PYTHON_0.6.0

One area: what happens to a flow file that is already there. Source: Luis's design talk of 2026-12-06 (voice), after the typed yes/no question blocked his Zygote run (he typed yes and the run did not go on) and the Output File Runner could not start.

## What changed
1. **No overwrite question, no pop-up.** The code file is the source of truth; the .vfc is a view that is regenerated. An existing `<file>.vfc` is replaced and one line says `replaced   <name>.vfc`. Nothing waits for input on this path any more (the 0.4.1 rule that a closed console counts as NO still holds for the install question).
2. **The stamp mechanism (new `Stamp.py`), built now, idle until VFlow stamps exports.** Raw Python files carry no stamp, so every parse today is a plain overwrite. When a code file carries VFlow's stamp:
   - no flow file on disk: write it;
   - no stamp: overwrite, no backup;
   - stamp equals the fingerprint of the flow file on disk: the flow is what was exported, the outside change wins, overwrite;
   - stamp differs, or the flow file cannot be read: the flow was edited after the export. It is copied to `<file>.bak.vfc` (ONE backup, replaced every time, no numbers; Luis: numbering only if a real case shows up), then overwritten.
   The backup is made only after the parse has succeeded, just before the write, so a failed parse leaves no backup and leaves the old flow file.
3. **The stamp line is read and taken out of the text before the parse**, so it never becomes a comment row in the flow.
4. **Exit codes and the last line (0.4.1) are unchanged.** The `Cancelled` ending and the `overwrite` step are gone, since nothing can be cancelled.

## The format is a PROPOSAL (not agreed with VFlow yet)
A line containing `;@exportfingerprint sha256 <64 hex digits>`, as a comment in the export header, next to the export information (VFlow decides the exact spot). The fingerprint is sha256 of the flow file's text, UTF-8, newlines as `\n`. See HANDOFF_Parser_Python_to_VFlow_export_fingerprint.md. If VFlow's format differs, `Stamp.py` is the one place to change.

## Doctrine exceptions (flagged, with the reason)
- **A backup file** is written (minimal-files rule). Reason: an edited, never-exported flow would otherwise be lost. It exists only in that case, one file, replaced.
- **The old warning before an overwrite is dropped** (Luis's earlier rule). Reason: Luis's decision of 2026-12-06: the code file is the source of truth and asking blocks the one-step use; the backup covers the one case that can lose work.

## Not for this project
The Output File Runner (the tick and the runner in the project settings) is Zygote's: it starts the runner after the parser exits, only on exit code 0. VFlow's stamping on export is VFlow's.

## Tests
143 in test_parser.py (13 new, 5 rewritten for the removed question): the stamp is found and its line taken out, a half mark stays, capital hex, the fingerprint ignores line endings, the backup name; decide for new / fresh / same / edited / unreadable; raw file: no backup; matching stamp: replaced, no backup; mismatch: backup holds the edited flow; the next mismatch replaces the one backup (never numbered); stamp but no flow: just written; the stamp line is not in the flow and the source is untouched; a failed parse keeps no backup; nothing is asked on a second run. Real runs with the console input closed: fresh 0, raw again 0, stamped and matching 0 (no backup), hand-edited flow plus stamp: backup kept and parse PERFECT.

## Not exercised
A stamp made by VFlow (it does not write one yet): the stamped path ran with stamps made by this project's own code, so a different format on VFlow's side needs a small change in Stamp.py. Windows.
