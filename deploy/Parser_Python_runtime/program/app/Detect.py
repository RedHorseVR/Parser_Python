"""Detect - a quick look at a text: how much of it looks like Python. A static look at the lines (the words that start them and the signs that end them); nothing is run and nothing is imported. It never stops a parse by itself: it gives a percent, and the parser decides what to do with it.
100 when Python's own parser takes the whole text. Otherwise each line that holds anything but a comment is one of: Python-looking (a block header ending in a colon, an import, return, pass, raise, a decorator, an assignment, a call), foreign (a `;` or a brace at the end, a `//` comment, a `function` or `var` or `#include` start), or unknown. The percent is Python-looking lines, plus a quarter of the unknown ones, over all of them. It is a guess for a fragment: short pieces of code are valid in many languages."""

import ast
import collections
import re

Verdict = collections.namedtuple("Verdict", "percent parses")  #   parses: Python's own parser took the whole text
MIN_PYTHON = 50  #   below this percent a text that Black cannot read is not recovered: it is not Python
UNKNOWN_WEIGHT = 0.25  #   an unknown line counts this much as Python


class Lines:
    """What one line of text looks like."""

    HEADER = re.compile(r"^\s*(?:async\s+)?(?:def|class|if|elif|else|for|while|try|except|finally|with|match|case)\b[^;{}]*:\s*(?:#.*)?$")
    KEYWORD = re.compile(r"^\s*(?:import\s+\w|from\s+[\w.]+\s+import\b|return\b|pass\s*(?:#.*)?$|break\s*(?:#.*)?$|continue\s*(?:#.*)?$|raise\b|yield\b|assert\b|del\b|global\b|nonlocal\b|await\b)")
    DECORATOR = re.compile(r"^\s*@[\w.]+")
    ASSIGN = re.compile(r"^\s*[A-Za-z_][\w.]*(?:\[[^\]]*\])?\s*(?:\*\*|//|>>|<<|[-+*/%|&^@])?=(?!=)\s*[^\s;{]")
    CALL = re.compile(r"^\s*[A-Za-z_][\w.]*\(.*\)\s*(?:#.*)?$")
    FOREIGN = re.compile(r"(?:[;{]\s*$|^\s*}\s*$|//|^\s*(?:function|var|let|const|public|private|static|void|int|echo|using|package)\b|^\s*#\s*(?:include|define)\b|<\?php|^\s*</?\w+[^>]*>\s*$)")

    @classmethod
    def kind(cls, line):
        """'python', 'foreign', 'unknown' for a line; None for a blank line or one that holds only a comment."""
        text = line.strip()
        if not text or text.startswith("#") and not cls.FOREIGN.search(line):
            return None
        if cls.FOREIGN.search(line):
            return "foreign"
        for pattern in (cls.HEADER, cls.KEYWORD, cls.DECORATOR, cls.ASSIGN, cls.CALL):
            if pattern.search(line):
                return "python"
        return "unknown"


class Detector:
    @staticmethod
    def parses(text):
        try:
            ast.parse(text)
        except (SyntaxError, ValueError):
            return False
        return True

    @classmethod
    def verdict(cls, text):
        """The Verdict for a text."""
        if cls.parses(text):
            return Verdict(100, True)
        kinds = [Lines.kind(line) for line in text.split("\n")]
        kinds = [kind for kind in kinds if kind is not None]
        if not kinds:
            return Verdict(0, False)
        score = kinds.count("python") + UNKNOWN_WEIGHT * kinds.count("unknown")
        return Verdict(int(round(100 * score / len(kinds))), False)
