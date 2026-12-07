"""Combine - the second pass of --combine: runs of linear rows become inline boxes. It runs on the finished rows, after the parser has mapped everything, just before they are written to disk; the check then reads the written file back, so a block the export cannot read back to the same code fails loudly.
Linear rows run straight through with nothing inside them (set, process, output, event): FlowToPy derives that list from what opens and closes, nothing is typed here. A compound row (input and its end, branch and its bend, loop and its lend, path), a note or a generic row is never touched, and meeting one ends a run.
A run is two or more rows in a row whose kind is one of the types named after --combine (a bare --combine names DEFAULT; since 0.9.0 the combine also runs by default, and --no-combine switches it off). A run is written as ;@begininline, then each row as a generic row, then ;@endinline. Each generic row keeps what it was in its comment: the kind it had, then a space, then the comment it already had (just the kind when it had none). VFlow reads generic rows today, so VFlow needs no change; the kind in the comment is what lets it keep the names later.
A row that is followed by a generic row is the first line of a statement over several lines (a string): it is not collapsed, so the lines of that statement stay together."""

import collections

from FlowFile import BEGIN_INLINE, END_INLINE, NOTE, Row
from FlowToPy import LINEAR

DEFAULT = ("set", "process", "output", "event")  #   declared by Luis (0.9.0): the combine is on by default for these four, in any mix; a bare --combine means the same; --no-combine turns it off
Result = collections.namedtuple("Result", "rows runs rows_in_runs")


def unknown(types):
    """The named types that are not linear kinds."""
    return [name for name in types if name not in LINEAR]


def eligible(rows, index, types):
    """True when the row at index may be part of a run."""
    if rows[index].kind not in types:
        return False
    after = rows[index + 1] if index + 1 < len(rows) else None
    return after is None or after.kind != "generic"


def generic_row(row):
    """The row as it is written inside an inline box: generic, with its old kind in front of its comment."""
    comment = row.kind if row.comment is None else row.kind + " " + row.comment
    return Row("generic", row.text, comment)


def collapse(rows, types):
    """The rows with every run of two or more rows of the named types wrapped in an inline box."""
    found = []
    runs = 0
    inside = 0
    index = 0
    while index < len(rows):
        end = index
        while end < len(rows) and eligible(rows, end, types):
            end += 1
        if end - index >= 2:
            found.append(Row(NOTE, BEGIN_INLINE, None))
            found.extend(generic_row(row) for row in rows[index:end])
            found.append(Row(NOTE, END_INLINE, None))
            runs += 1
            inside += end - index
            index = end
        else:
            found.append(rows[index])
            index += 1
    return Result(found, runs, inside)
