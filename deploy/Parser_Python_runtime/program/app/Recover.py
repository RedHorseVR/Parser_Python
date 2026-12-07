"""Recover - the parse of a text that Black will not take: the pieces that are Python become rows, each piece that is not becomes a blank generic row with the line in its comment.
Nothing is guessed and nothing is dropped. Python's parser says where the first break is; the whole statement that holds that line (the lines it spans, from the tokenizer) is cut out and replaced by one placeholder statement at the same indentation, and the text is parsed again, until it parses. Then the one strict path takes over (Black, the AST, PyToFlow.Walker): this module only prepares the text and, after the walk, turns the placeholders back into rows. There is no second mapping of Python to rows.
	a placeholder statement          a generic row with no text, one for each line it replaced; its comment is `recovered line: ` and the original line as it was written, leading white space kept
	a block header that was cut      the header row of an `if` (branch, path, bend) with no text and the same comment, so the body stays where it was
When Python's parser cannot be made to take the text (a break it gives no line for, a piece cut twice, Black refusing the prepared text), the whole text is recovered: each line is a blank generic row with the line in its comment.
A recovered parse is not verified: the broken lines export flat, so the round trip is not run on it."""

import ast
import collections
import io
import re
import tokenize

from FlowFile import Row

MARK = "recovered line: "
PLACEHOLDER = "__recovered_%d__"
FOUND = re.compile(r"__recovered_(\d+)__")
BLOCK_LINE = re.compile(r"on line (\d+)")
INDENT_WORDS = ("unexpected indent", "unindent does not match", "inconsistent use of tabs")
HEADER_END = re.compile(r":\s*(?:#.*)?$")
SKIPPED = (tokenize.NL, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER)

Result = collections.namedtuple("Result", "rows formatted recovered why")  #   the rows, the text as Black wrote it, the number of lines recovered, and "" or why the whole text had to be recovered


class Pieces:
    @staticmethod
    def of(lines):
        """[(first line, last line)] of each statement (a statement over several lines is one piece), numbered from 1. Where the tokenizer gives up (a bracket or a string that never closes), each line after the last whole statement is a piece."""
        pieces, first, done = [], None, 0
        try:
            for token in tokenize.generate_tokens(io.StringIO("\n".join(lines) + "\n").readline):
                if token.type in SKIPPED:
                    continue
                if token.type == tokenize.NEWLINE:
                    pieces.append((first if first is not None else token.start[0], token.start[0]))
                    first, done = None, token.start[0]
                elif first is None:
                    first = token.start[0]
        except (tokenize.TokenError, SyntaxError):
            for number in range(done + 1, len(lines) + 1):
                if lines[number - 1].strip() and not lines[number - 1].lstrip().startswith("#"):
                    pieces.append((number, number))
        return pieces


class Cutter:
    """The text with the pieces that Python cannot read cut out."""

    def __init__(self, text):
        self.original = text.split("\n")
        self.lines = list(self.original)
        self.pieces = Pieces.of(self.original)
        self.cut_pieces = {}  #   index of a piece -> the number of its placeholder
        self.recovered = {}  #   number of a placeholder -> the original lines it replaced

    def text(self):
        return "\n".join(self.lines)

    def piece_at(self, line):
        """The index of the piece that holds this line; the last piece above it when none does (the end of the text); None when there is none."""
        found = None
        for index, (first, last) in enumerate(self.pieces):
            if first <= line <= last:
                return index
            if first <= line:
                found = index
        return found

    def indent_of(self, index, error):
        """The white space put in front of a placeholder: that of the piece itself, or, when the break is an indentation, that of the piece above it."""
        first = self.pieces[index][0]
        if any(word in str(error.msg) for word in INDENT_WORDS) and index > 0:
            first = self.pieces[index - 1][0]
        text = self.lines[first - 1]
        return text[: len(text) - len(text.lstrip())]

    def cut(self, index, error, plain=False):
        """Replace the piece by a placeholder statement. False when the piece was cut before."""
        if index in self.cut_pieces and not plain:
            return False
        first, last = self.pieces[index]
        if index in self.cut_pieces:  #   a placeholder header that has no body: now a plain statement
            number = self.cut_pieces[index]
            self.lines[first - 1] = self.lines[first - 1].replace("if %s:" % (PLACEHOLDER % number), PLACEHOLDER % number)
            return True
        number = len(self.recovered) + 1
        originals = self.original[first - 1 : last]
        header = bool(HEADER_END.search(originals[-1])) and not plain
        name = PLACEHOLDER % number
        self.lines[first - 1] = self.indent_of(index, error) + ("if %s:" % name if header else name)
        for line in range(first + 1, last + 1):
            self.lines[line - 1] = ""
        self.cut_pieces[index] = number
        self.recovered[number] = originals
        return True

    def mend(self, error):
        """Cut what the error points at. False when nothing can be cut."""
        if error.lineno is None:
            return False
        plain = False
        line = error.lineno
        block = BLOCK_LINE.search(str(error.msg))
        if "expected an indented block" in str(error.msg) and block:
            line, plain = int(block.group(1)), True  #   the header that has no body is the piece to cut
        index = self.piece_at(line)
        if index is None:
            return False
        return self.cut(index, error, plain)

    def run(self):
        """Cut until the text parses. True when it does."""
        for _ in range(len(self.pieces) + 1):
            try:
                ast.parse(self.text())
                return True
            except (SyntaxError, ValueError) as error:
                if not isinstance(error, SyntaxError) or not self.mend(error):
                    return False
        return False


class Rows:
    """The rows of the cut text, with the placeholders turned into recovered rows."""

    @staticmethod
    def blank(line):
        return Row("generic", "", MARK + line)

    @classmethod
    def turned(cls, rows, recovered):
        """The rows with each placeholder row replaced: a statement by one blank generic row for each original line, a header by the same kind of row with no text (its first line in the comment) and the other lines after it."""
        out = []
        for row in rows:
            found = FOUND.search(row.text)
            if not found or int(found.group(1)) not in recovered:
                out.append(row)
                continue
            lines = [line for line in recovered[int(found.group(1))] if line.strip()]
            if row.kind in ("set", "event"):
                out.extend(cls.blank(line) for line in lines)
            else:
                out.append(Row(row.kind, "", MARK + lines[0]))
                out.extend(cls.blank(line) for line in lines[1:])
        return out

    @classmethod
    def whole(cls, text):
        return [cls.blank(line) for line in text.split("\n") if line.strip()]


def count(recovered):
    return sum(len([line for line in lines if line.strip()]) for lines in recovered.values())


def recover(text, black, walk):
    """The Result for a text Black would not take. black: the function that writes text as Black does; walk: the function that turns formatted text into rows (it prints the progress). Nothing is raised: when the cut text cannot be taken, the whole text is recovered and the Result says why."""
    cutter = Cutter(text)
    why = "Python's parser could not be made to take the text with its broken statements cut out"
    if cutter.run():
        try:
            formatted = black(cutter.text())
            rows = Rows.turned(walk(formatted), cutter.recovered)
            return Result(rows, formatted, count(cutter.recovered), "")
        except Exception as problem:
            why = "the text with its broken statements cut out could not be read: %s" % " ".join(str(problem).split())
    rows = Rows.whole(text)
    return Result(rows, text, len(rows), why)
