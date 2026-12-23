"""Tests of Parser_Python: the rows the parser writes, the exporter, the round trip check, and the parser parsing itself.
Run: python test_parser.py   (Black must be installed)"""

import glob
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
APP = os.path.join(ROOT, "app")
sys.path.insert(0, APP)

import Combine  # noqa: E402
import Console  # noqa: E402
import Detect  # noqa: E402
import EnvPanel  # noqa: E402
import ExtensionPanel  # noqa: E402
import FlowFile  # noqa: E402
import FlowToPy  # noqa: E402
import Install  # noqa: E402
import InstallPanel  # noqa: E402
import Language  # noqa: E402
import Needs  # noqa: E402
import OpenFile  # noqa: E402
import Progress  # noqa: E402
import ProjectEnv  # noqa: E402
import PyComments  # noqa: E402
import Recover  # noqa: E402
import Stamp  # noqa: E402
import RoundTrip  # noqa: E402
import SameProgram  # noqa: E402
import parse_Python  # noqa: E402
from FlowFile import Row  # noqa: E402


def rows(text):
    return parse_Python.rows_of(RoundTrip.black_text(text))


def kinds(text):
    return [row.kind for row in rows(text)]


def round_trip(text):
    """The Check of Python text, through a real flow file."""
    formatted = RoundTrip.black_text(text)
    folder = tempfile.mkdtemp()
    try:
        path = os.path.join(folder, "case.vfc")
        FlowFile.write_file(path, parse_Python.rows_of(formatted), "_case.py")
        return RoundTrip.check(formatted, path)
    finally:
        shutil.rmtree(folder)


class RowTests(unittest.TestCase):
    def test_statements_and_their_kinds(self):
        text = "import os\nx = 1\ndef f(a):\n    return a\nclass C:\n    pass\n"
        self.assertEqual(
            kinds(text), ["event", "set", "input", "set", "end", "input", "set", "end"]
        )

    def test_a_signature_that_black_cuts_over_lines_is_one_row(self):
        text = "def add_comments(self, filename: str, output_filename: Optional[str] = None, more: int = 1) -> str:\n    pass\n"
        found = rows(text)
        self.assertEqual(len([r for r in found if r.kind == "input"]), 1)
        self.assertTrue(found[0].text.startswith("def add_comments("))
        self.assertIn("filename: str,", found[0].text)
        self.assertTrue(found[0].text.endswith(") -> str:"))

    def test_if_elif_else(self):
        text = "if a:\n    x = 1\nelif b:\n    x = 2\nelse:\n    x = 3\n"
        self.assertEqual(
            kinds(text), ["branch", "path", "set", "path", "set", "path", "set", "bend"]
        )
        self.assertEqual([r.text for r in rows(text) if r.kind == "path"], ["", "elif b:", "else:"])

    def test_an_if_inside_an_else_is_not_an_elif(self):
        text = "if a:\n    x = 1\nelse:\n    if b:\n        x = 2\n"
        self.assertEqual([r.text for r in rows(text) if r.kind == "path"], ["", "else:", ""])

    def test_loops_with_else_and_try(self):
        text = "for i in y:\n    pass\nelse:\n    z = 1\ntry:\n    a()\nexcept E as e:\n    b()\nelse:\n    c()\nfinally:\n    d()\n"
        self.assertEqual(
            kinds(text),
            [
                "loop",
                "set",
                "path",
                "set",
                "lend",
                "branch",
                "path",
                "set",
                "path",
                "set",
                "path",
                "set",
                "path",
                "set",
                "bend",
            ],
        )

    def test_with_and_decorators(self):
        text = "@dec(1)\ndef f():\n    with open(a) as h:\n        pass\n"
        self.assertEqual(kinds(text), ["set", "input", "branch", "path", "set", "bend", "end"])
        self.assertEqual(rows(text)[0].text, "@dec(1)")

    def test_a_comment_after_code_is_the_comment_of_its_row_and_one_on_a_line_is_a_row(
        self,
    ):
        found = rows("# above\nx = 1  #  two spaces\n")
        self.assertEqual(found[0], Row("set", "", " above"))
        self.assertEqual(found[1], Row("set", "x = 1", "  two spaces"))

    def test_the_comment_of_a_header_is_on_the_header(self):
        self.assertEqual(rows("else_ = 1\nif a:  # why\n    pass\n")[1].comment, " why")

    def test_a_string_over_several_lines_keeps_its_lines_as_they_are(self):
        found = rows('def f():\n    x = """one\n  two\n\tthree"""\n    return x\n')
        self.assertEqual(
            [r.kind for r in found],
            ["input", "set", "generic", "generic", "set", "end"],
        )
        self.assertEqual(found[3].text, '\tthree"""')

    def test_a_comment_inside_a_statement_stays_where_it_is(self):
        text = "x = foo(\n    1,  # one\n    2,\n)\n"
        self.assertEqual([r.kind for r in rows(text)], ["set", "generic", "generic", "generic"])

    def test_non_ascii_text_is_cut_in_the_right_place(self):
        self.assertEqual(rows("x = 'é' + y\n")[0].text, 'x = "é" + y')

    def test_a_row_cannot_hold_the_end_mark(self):
        with self.assertRaises(FlowFile.FlowError):
            FlowFile.row_line(Row("set", 'x = ")' + ';//"', None))


class VarTests(unittest.TestCase):
    TEXT = 'x = 1\nENDS = [\n    "a",\n    "b",  # why\n]\nBEGINS = {\n    "k": 1,\n}\ny = []\n'

    def test_a_literal_over_lines_is_between_two_notes_and_each_line_is_a_generic_row(self):
        found = rows(self.TEXT)
        self.assertEqual(
            [r.kind for r in found],
            [
                "set",
                "note",
                "generic",
                "generic",
                "generic",
                "generic",
                "note",
                "note",
                "generic",
                "generic",
                "generic",
                "note",
                "set",
            ],
        )
        self.assertEqual(found[1].text, FlowFile.BEGIN_VAR)
        self.assertEqual(found[6].text, FlowFile.END_VAR)
        self.assertEqual(found[3].text, '\t"a",')

    def test_two_literals_in_a_row_stay_two_vars(self):
        found = [r.text for r in rows(self.TEXT) if r.kind == "note"]
        self.assertEqual(found, [";@beginvar", ";@endvar"] * 2)

    def test_the_white_space_in_front_of_a_var_is_left_off_and_the_export_puts_it_back(self):
        text = "def f():\n    y = [\n        1,\n        2,\n    ]\n    return y\n"
        found = rows(text)
        self.assertEqual([r.text for r in found if r.kind == "generic"], ["y = [", "\t1,", "\t2,", "]"])
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "a.vfc")
            FlowFile.write_file(path, found, "_a.py")
            self.assertEqual(FlowToPy.export(FlowFile.read_rows(path, notes=True)), text)
        finally:
            shutil.rmtree(folder)

    def test_a_literal_on_one_line_is_a_plain_row(self):
        self.assertEqual(kinds("y = [1, 2]\n"), ["set"])

    def test_the_notes_are_lines_of_the_file_that_the_reader_skips(self):
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "a.vfc")
            FlowFile.write_file(path, rows(self.TEXT), "_a.py")
            with open(path) as handle:
                text = handle.read()
            self.assertEqual(text.count(";@beginvar"), 2)
            self.assertEqual([r.kind for r in FlowFile.read_rows(path)].count("note"), 0)
        finally:
            shutil.rmtree(folder)

    def test_the_round_trip_is_perfect_with_vars(self):
        self.assertEqual(round_trip(self.TEXT).difference, [])
        self.assertEqual(
            round_trip("class A:\n    X = (\n        1,\n        2,\n    )\n").difference, []
        )

    def test_black_is_used_at_one_hundred(self):
        self.assertEqual(RoundTrip.LINE_LENGTH, 100)
        self.assertEqual(RoundTrip.black_text("x = foo(" + "a, " * 30 + "b)\n").count("\n"), 1)


class ScanTests(unittest.TestCase):
    def test_comments_and_hash_inside_strings(self):
        scan = PyComments.Scan('x = "a # b"  # real\n# alone\n')
        self.assertEqual(scan.trailing, {1: " real"})
        self.assertEqual(scan.standalone, {2: (0, " alone")})

    def test_the_colon_that_ends_a_header_is_outside_brackets(self):
        scan = PyComments.Scan("def f(a: int = {1: 2}) -> dict[str, int]:\n    pass\n")
        self.assertEqual(scan.colon_after(1, 0), (1, 41))


class ExportTests(unittest.TestCase):
    def test_a_path_stands_level_with_its_branch(self):
        text = FlowToPy.export(
            [
                Row("branch", "if a:", None),
                Row("path", "", None),
                Row("set", "x", None),
                Row("path", "else:", None),
                Row("set", "y", None),
                Row("bend", "", None),
            ]
        )
        self.assertEqual(text, "if a:\n    x\nelse:\n    y\n")

    def test_a_case_is_one_level_in_from_match(self):
        text = FlowToPy.export(
            [
                Row("branch", "match a:", None),
                Row("path", "case 1:", None),
                Row("set", "x", None),
                Row("bend", "", None),
            ]
        )
        self.assertEqual(text, "match a:\n    case 1:\n        x\n")

    def test_rows_that_do_not_close_are_refused(self):
        with self.assertRaises(FlowFile.FlowError):
            FlowToPy.export([Row("input", "def f():", None)])
        with self.assertRaises(FlowFile.FlowError):
            FlowToPy.export([Row("bend", "", None)])

    def test_the_file_is_read_back_as_the_rows_that_were_written(self):
        original = [
            Row("set", "x = 1", None),
            Row("set", "", ""),
            Row("set", "", "  two"),
            Row("generic", "   raw  ", None),
        ]
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "a.vfc")
            FlowFile.write_file(path, original, "_a.py")
            self.assertEqual(FlowFile.read_rows(path), original)
        finally:
            shutil.rmtree(folder)


class RoundTripTests(unittest.TestCase):
    CASES = {
        "else of a loop": "for i in y:\n    if i:\n        break\nelse:\n    z = 1\n",
        "try with everything": "try:\n    a()\nexcept (A, B) as e:\n    b()\nexcept C:\n    c()\nelse:\n    d()\nfinally:\n    e()\n",
        "comment above an elif": "if a:\n    x = 1\n# note\nelif b:\n    x = 2\n",
        "comment at the end of a block": "def f():\n    x = 1\n    # last\n\n\ndef g():\n    pass\n",
        "nested definitions are still valid": "class A:\n    def f(self):\n        def g():\n            return 1\n        return g\n",
        "docstring over lines": 'def f():\n    """One\n\n    Two\n    """\n    return 1\n',
        "string with tabs and less indent": 'def f():\n    return """\n\t\tx\ny\n"""\n',
        "long call with comments": "x = foo(\n    aaaaaaaaaaaaaaaaaaaa,  # one\n    # alone\n    bbbbbbbbbbbbbbbbbbbbbbbbbb,\n)\n",
        "match with a case in brackets": "match p:\n    case (\n        aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n        | bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n    ):\n        x = 1\n    case _:\n        x = 2\n",
        "async and decorators": "@a\n@b(1)\nasync def f():\n    async with x as y:\n        await z\n    async for i in q:\n        pass\n",
        "one line bodies": "if a: x = 1\nclass E(Exception): pass\n",
        "fstring over lines": "x = f'''a {b}\n  c'''\n",
        "main guard": "if __name__ == '__main__':\n    main()\n",
        "non ascii": "x = '\u00e9'  # caf\u00e9\n",
        "empty file": "",
        "only comments": "# a\n# b\n",
    }

    def test_each_case_comes_back_the_same(self):
        for name, text in self.CASES.items():
            with self.subTest(name):
                result = round_trip(text)
                self.assertEqual(result.problem, "")
                self.assertEqual(result.difference, [], "\n".join(result.difference))

    def test_a_real_difference_is_reported(self):
        self.assertTrue(RoundTrip.difference("a = 1\n", "a = 2\n"))
        self.assertEqual(RoundTrip.difference("a = 1\n\n\nb = 2\n", "a = 1\nb = 2\n"), [])
        self.assertEqual(
            RoundTrip.difference("if a:\n    pass\n    # c\n", "if a:\n    pass\n# c\n"),
            [],
        )


class SelfCheckTests(unittest.TestCase):
    """The parser parses itself, and the sample files."""

    def test_every_file_of_the_parser_round_trips(self):
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with self.subTest(os.path.basename(path)):
                with open(path, encoding="utf-8") as handle:
                    result = round_trip(handle.read())
                self.assertEqual(result.problem, "")
                self.assertEqual(result.difference, [], "\n".join(result.difference))

    def test_every_sample_file_round_trips(self):
        for path in sorted(glob.glob(os.path.join(ROOT, "test_files", "*.py"))):
            with self.subTest(os.path.basename(path)):
                with open(path, encoding="utf-8") as handle:
                    result = round_trip(handle.read())
                self.assertEqual(result.difference, [], "\n".join(result.difference))


class TestFileTests(unittest.TestCase):
    def test_test1_runs_and_round_trips(self):
        import runpy

        path = os.path.join(ROOT, "test_files", "test1.py")
        out = io.StringIO()
        with redirect_stdout(out):
            runpy.run_path(path, run_name="__main__")
        self.assertIn("hello you", out.getvalue())
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(round_trip(handle.read()).difference, [])


class RunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "case.py")
        self.source = "def f(a):\n    if a:\n        return 1\n    return 2\n"
        with open(self.path, "w") as handle:
            handle.write(self.source)

    def tearDown(self):
        shutil.rmtree(self.folder)

    def run_main(self, argv):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch("builtins.input", return_value="yes"):
            code = parse_Python.main(argv)
        return code, out.getvalue()

    def test_no_file_name_prints_help_and_nothing_else_happens(self):
        code, out = self.run_main(["parse_Python.py"])
        self.assertIn("parse_Python", out)
        self.assertEqual(os.listdir(self.folder), ["case.py"])

    def test_a_second_run_with_the_flow_file_present_overwrites_without_asking(self):
        self.run_main(["p", self.path])
        with mock.patch("builtins.input", side_effect=AssertionError("a question was asked")):
            out = io.StringIO()
            with redirect_stdout(out):
                code = parse_Python.main(["p", self.path])
        self.assertEqual(code, 0)
        self.assertNotIn("This will overwrite", out.getvalue())
        self.assertIn("replaced   case.py.vfc", out.getvalue())
        self.assertIn("PERFECT", out.getvalue())

    def test_a_run_writes_the_flow_file_and_never_changes_the_source(self):
        code, out = self.run_main(["p", self.path])
        self.assertEqual(code, 0)
        self.assertIn("PERFECT", out)
        with open(self.path) as handle:
            self.assertEqual(handle.read(), self.source)
        self.assertTrue(os.path.exists(self.path + ".vfc"))
        self.assertEqual(sorted(os.listdir(self.folder)), ["case.py", "case.py.vfc"])

    def test_the_footer_names_the_export_with_an_underscore(self):
        self.run_main(["p", self.path])
        with open(self.path + ".vfc") as handle:
            self.assertIn("; export _case.py", handle.read())

    def test_a_leftover_export_is_removed_when_the_next_run_starts(self):
        leftover = self.path + parse_Python.LEFTOVER
        with open(leftover, "w") as handle:
            handle.write("old")
        self.run_main(["p", self.path])
        self.assertFalse(os.path.exists(leftover))

    def test_a_file_that_is_not_python_stops_and_writes_no_flow_file(self):
        with open(self.path, "w") as handle:
            handle.write("function f(x) {\n  return x;\n}\nvar a = 1;\n")
        code, out = self.run_main(["p", self.path])
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.path + ".vfc"))

    def test_a_missing_file_is_said(self):
        code, out = self.run_main(["p", os.path.join(self.folder, "nope.py")])
        self.assertEqual(code, 1)
        self.assertIn("no such file", out)


class NeedsTests(unittest.TestCase):
    def declare(self, entries):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "dependencies.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"dependencies": entries}, handle)
        return Needs.Declaration(path)

    def test_the_project_declares_black_as_a_need_with_its_pip_package(self):
        needs = Needs.Declaration().required()
        black = [need for need in needs if "black" in need.modules]
        self.assertEqual(len(black), 1)
        self.assertEqual(black[0].package, "black==26.10.1")
        self.assertEqual(black[0].python, "3.10")

    def test_only_required_runtime_entries_with_imports_count(self):
        declaration = self.declare(
            [
                {"name": "a", "type": "runtime", "kind": "required", "path": "pip package aa", "imports": ["aa"]},
                {"name": "b", "type": "runtime", "kind": "optional", "path": "pip package bb", "imports": ["bb"]},
                {"name": "c", "type": "folder", "kind": "required", "path": "app"},
                {"name": "d", "type": "runtime", "kind": "required", "path": "python"},
            ]
        )
        self.assertEqual([need.name for need in declaration.required()], ["a"])

    def test_missing_lists_a_module_that_cannot_be_found_and_not_one_that_can(self):
        declaration = self.declare(
            [
                {"name": "here", "type": "runtime", "kind": "required", "path": "pip package json", "imports": ["json"]},
                {"name": "gone", "type": "runtime", "kind": "required", "path": "pip package nothing_here_xyz", "imports": ["nothing_here_xyz"]},
            ]
        )
        self.assertEqual([need.name for need in declaration.missing()], ["gone"])

    def test_a_missing_declaration_file_stops_loudly(self):
        with self.assertRaises(FileNotFoundError):
            Needs.Declaration(os.path.join(tempfile.gettempdir(), "no_such_dir_xyz", "d.json")).required()

    def test_the_install_command_is_one_pip_call_and_none_without_a_package(self):
        command = Needs.install_command(Needs.Need("n", "black", ("black",), ""))
        self.assertEqual(command, [sys.executable, "-m", "pip", "install", "black"])
        self.assertIsNone(Needs.install_command(Needs.Need("n", "", ("x",), "")))


BLACK_NEED = Needs.Need("Black", "black", ("black",), "the parser needs Black")


class FakeDeclaration:
    """missing() answers from a list that the test empties when the install 'worked'."""

    def __init__(self, missing):
        self.left = list(missing)

    def missing(self):
        return list(self.left)


class ScriptedAsker:
    """Stands in for the console: answers the questions it is given from a list, and remembers them."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.asked = []

    def ask(self, question):
        self.asked.append(question)
        return self.answers.pop(0)


def printed(function, *args):
    out = io.StringIO()
    with redirect_stdout(out):
        result = function(*args)
    return result, out.getvalue()


class AskerTests(unittest.TestCase):
    def ask(self, typed):
        with mock.patch("builtins.input", side_effect=typed):
            return printed(Console.Asker.ask, "Go on?")

    def test_yes_and_y_say_yes_in_any_case(self):
        for word in ("yes", "Y", " YES "):
            self.assertTrue(self.ask([word])[0], word)

    def test_no_and_anything_else_say_no_and_a_strange_word_is_said(self):
        self.assertFalse(self.ask(["no"])[0])
        result, out = self.ask(["maybe"])
        self.assertFalse(result)
        self.assertIn("not understood", out)

    def test_a_console_with_no_input_says_no_and_says_so(self):
        result, out = self.ask(EOFError())
        self.assertFalse(result)
        self.assertIn("no input", out)

    def test_a_console_with_no_stdin_object_says_no_and_does_not_fail(self):
        result, out = self.ask(RuntimeError("lost sys.stdin"))
        self.assertFalse(result)
        self.assertIn("no input", out)
        with mock.patch("builtins.input", side_effect=RuntimeError("lost sys.stdin")):
            printed(Console.wait_for_enter)

    def test_the_question_is_printed_as_it_is_with_nothing_added(self):
        _, out = self.ask(["yes"])
        self.assertEqual(out, "Go on?\n")

    def test_there_is_no_zygote_marker_or_buttons_note_anywhere(self):
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn("console_questions", text, path)
            self.assertNotIn("buttons are off", text, path)
        with open(os.path.join(ROOT, "app_tree", "dependencies.json"), encoding="utf-8") as handle:
            self.assertNotIn("console_questions", handle.read())

    def test_wait_for_enter_holds_for_one_input_and_goes_on_without_input(self):
        with mock.patch("builtins.input", return_value="") as reader:
            printed(Console.wait_for_enter)
            reader.assert_called_once()
        with mock.patch("builtins.input", side_effect=EOFError()):
            printed(Console.wait_for_enter)


class InstallTests(unittest.TestCase):
    def test_nothing_missing_asks_and_starts_nothing(self):
        asker = ScriptedAsker([])
        with mock.patch.object(Install.subprocess, "run") as run:
            result, _ = printed(Install.ensure, FakeDeclaration([]), asker)
        self.assertTrue(result)
        run.assert_not_called()
        self.assertEqual(asker.asked, [])

    def test_no_stops_prints_the_pip_line_and_starts_nothing(self):
        asker = ScriptedAsker([False])
        with mock.patch.object(Install.subprocess, "run") as run:
            result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), asker)
        self.assertFalse(result)
        run.assert_not_called()
        self.assertIn("pip install black", out)
        self.assertIn("pip install black", asker.asked[0])

    def test_yes_runs_one_pip_process_into_this_python_and_goes_on(self):
        declaration = FakeDeclaration([BLACK_NEED])
        asker = ScriptedAsker([True])

        def worked(command):
            declaration.left = []
            return mock.Mock(returncode=0)

        with mock.patch.object(Install.subprocess, "run", side_effect=worked) as run:
            result, _ = printed(Install.ensure, declaration, asker)
        self.assertTrue(result)
        run.assert_called_once_with([sys.executable, "-m", "pip", "install", "black"])

    def test_a_failed_install_says_so_and_stops(self):
        with mock.patch.object(Install.subprocess, "run", return_value=mock.Mock(returncode=3)):
            result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), ScriptedAsker([True]))
        self.assertFalse(result)
        self.assertIn("FAILED", out)
        self.assertIn("3", out)

    def test_an_install_that_did_not_bring_the_module_stops(self):
        with mock.patch.object(Install.subprocess, "run", return_value=mock.Mock(returncode=0)):
            result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), ScriptedAsker([True]))
        self.assertFalse(result)
        self.assertIn("still not found", out)

    def test_one_process_for_each_confirmed_package_and_none_for_a_no(self):
        other = Needs.Need("Other", "other", ("other",), "")
        declaration = FakeDeclaration([BLACK_NEED, other])
        asker = ScriptedAsker([True, False])

        def worked(command):
            declaration.left = [n for n in declaration.left if n.package != command[-1]]
            return mock.Mock(returncode=0)

        with mock.patch.object(Install.subprocess, "run", side_effect=worked) as run:
            result, _ = printed(Install.ensure, declaration, asker)
        self.assertFalse(result)
        self.assertEqual(run.call_count, 1)

    def test_a_need_with_no_pip_package_cannot_be_installed_here(self):
        asker = ScriptedAsker([])
        with mock.patch.object(Install.subprocess, "run") as run:
            result, out = printed(Install.ensure, FakeDeclaration([Needs.Need("X", "", ("x",), "")]), asker)
        self.assertFalse(result)
        run.assert_not_called()
        self.assertIn("no pip package", out)

    def test_a_missing_declaration_file_stops_loudly(self):
        declaration = Needs.Declaration(os.path.join(tempfile.gettempdir(), "no_such_dir_xyz", "d.json"))
        result, out = printed(Install.ensure, declaration, ScriptedAsker([]))
        self.assertFalse(result)
        self.assertIn("dependencies file is missing", out)


class OpenFileTests(unittest.TestCase):
    def test_the_command_for_each_system(self):
        self.assertIsNone(OpenFile.open_command("f.vfc", "win32"))
        self.assertEqual(OpenFile.open_command("f.vfc", "darwin"), ["open", "f.vfc"])
        self.assertEqual(OpenFile.open_command("f.vfc", "linux"), ["xdg-open", "f.vfc"])

    def test_linux_starts_one_process_and_windows_none(self):
        with mock.patch.object(OpenFile.sys, "platform", "linux"), mock.patch.object(OpenFile.subprocess, "Popen") as popen:
            result, _ = printed(OpenFile.open_by_association, "f.vfc")
        self.assertTrue(result)
        popen.assert_called_once_with(["xdg-open", "f.vfc"])
        with mock.patch.object(OpenFile.sys, "platform", "win32"), mock.patch.object(OpenFile.os, "startfile", create=True) as start, mock.patch.object(OpenFile.subprocess, "Popen") as popen:
            result, _ = printed(OpenFile.open_by_association, "f.vfc")
        self.assertTrue(result)
        start.assert_called_once_with("f.vfc")
        popen.assert_not_called()

    def test_a_system_that_cannot_open_it_is_said(self):
        with mock.patch.object(OpenFile.sys, "platform", "linux"), mock.patch.object(OpenFile.subprocess, "Popen", side_effect=FileNotFoundError("no xdg-open")):
            result, out = printed(OpenFile.open_by_association, "f.vfc")
        self.assertFalse(result)
        self.assertIn("FAILED", out)

    def test_only_this_module_looks_at_the_platform(self):
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            name = os.path.basename(path)
            if name in ("OpenFile.py", "SameProgram.py"):
                continue
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn("sys.platform", text, name)
            self.assertNotIn("os.startfile", text, name)


class MainRouteTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.py")
        with open(self.path, "w") as handle:
            handle.write("def f(a):\n    return a\n")

    def test_version_prints_three_lines_name_version_zygote_and_parses_nothing(self):
        code, out = printed(parse_Python.main, ["p", "--version"])
        with open(os.path.join(ROOT, ".zygote", "VERSION.txt"), encoding="utf-8") as handle:
            version, name = handle.read().splitlines()[:2]
        with open(os.path.join(ROOT, ".zygote", "core", "VERSION.txt"), encoding="utf-8") as handle:
            core = handle.readline().strip()
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [name, version, core])
        self.assertEqual(name, "Parser_Python")

    def test_version_lines_that_are_not_there_print_a_question_mark(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = os.path.join(folder, "none.txt")
            with mock.patch.object(parse_Python, "VERSION_FILE", missing), mock.patch.object(parse_Python, "CORE_VERSION_FILE", missing):
                code, out = printed(parse_Python.main, ["p", "--version"])
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["?", "?", "?"])

    def test_version_with_a_file_or_another_switch_is_one_line_and_exit_2_before_the_environment(self):
        with mock.patch.object(parse_Python.ProjectEnv, "route") as route:
            for argv in (["p", "--version", "a.py"], ["p", "a.py", "--version"], ["p", "--version", "--open"]):
                code, out = printed(parse_Python.main, argv)
                self.assertEqual(code, 2, argv)
                self.assertEqual(len(out.splitlines()), 1, argv)
        route.assert_not_called()

    def test_a_file_name_goes_to_the_command_line_without_open(self):
        with mock.patch.object(parse_Python, "command_line", return_value=0) as line:
            parse_Python.main(["p", "x.py"])
            line.assert_called_once_with("x.py", False, Combine.DEFAULT, screen=mock.ANY, chooser=mock.ANY)

    def test_open_goes_with_the_file_in_either_place(self):
        for argv in (["p", "--open", "x.py"], ["p", "x.py", "--open"]):
            with mock.patch.object(parse_Python, "command_line", return_value=0) as line:
                parse_Python.main(argv)
                line.assert_called_once_with("x.py", True, Combine.DEFAULT, screen=mock.ANY, chooser=mock.ANY)

    def test_no_input_says_so_shows_the_format_and_help_and_waits_for_enter(self):
        for argv in (["p"], ["p", "--open"], ["p", "--no-panel", "x.py"], ["p", "a", "b"], ["p", "--open", "--open", "x.py"], ["p", "x.py", "--combine", "--combine"], ["p", "--combine", "set"]):
            with self.subTest(argv):
                with mock.patch("builtins.input", return_value="") as reader:
                    code, out = printed(parse_Python.main, argv)
                self.assertEqual(code, 0 if len(argv) == 1 else 2)
                self.assertIn("There is no input file", out)
                self.assertIn("python app\\parse_Python.py <file.py>", out)
                self.assertIn("--open", out)
                reader.assert_called_once()
        self.assertEqual(os.listdir(self.folder), ["case.py"])

    def test_no_panel_is_gone(self):
        self.assertFalse(hasattr(parse_Python, "NO_PANEL"))
        self.assertFalse(hasattr(parse_Python, "open_panel"))
        for name in ("Panel.py", "PanelSession.py"):
            self.assertFalse(os.path.exists(os.path.join(APP, name)), name)

    def test_the_program_has_no_timer_and_tk_only_in_the_window_files(self):
        """The windows are InstallPanel, EnvPanel and ExtensionPanel (VFlow's pythonw run has no console), and WindowPlace asks Tk the screen size: tkinter is named there and nowhere else."""
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn(".after(", text, path)
            self.assertNotIn("threading", text, path)
            if os.path.basename(path) not in ("InstallPanel.py", "EnvPanel.py", "ExtensionPanel.py", "WindowPlace.py"):
                self.assertNotIn("tkinter", text, path)

    def test_no_function_is_defined_inside_a_function(self):
        import ast

        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.Lambda)):
                    for inner in ast.walk(node):
                        self.assertFalse(inner is not node and isinstance(inner, ast.FunctionDef), path)


class OverwriteAndOpenTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.py")
        self.source = "def f(a):\n    return a\n"
        with open(self.path, "w") as handle:
            handle.write(self.source)
        self.flow = self.path + ".vfc"

    def run_it(self, answers, wants_open=False):
        asker = ScriptedAsker(answers)
        code, out = printed(parse_Python.command_line, self.path, wants_open, None, asker)
        return code, out, asker

    def test_no_flow_file_yet_asks_nothing_and_writes_it(self):
        code, out, asker = self.run_it([])
        self.assertEqual(code, 0)
        self.assertEqual(asker.asked, [])
        self.assertTrue(os.path.exists(self.flow))

    def test_an_existing_flow_file_is_overwritten_and_nothing_is_asked(self):
        with open(self.flow, "w") as handle:
            handle.write("old")
        code, out, asker = self.run_it([])
        self.assertEqual(code, 0)
        self.assertEqual(asker.asked, [])
        self.assertIn("replaced   case.py.vfc", out)
        with open(self.flow) as handle:
            self.assertNotEqual(handle.read(), "old")

    def test_open_after_an_overwrite_still_opens_the_new_flow_file(self):
        with open(self.flow, "w") as handle:
            handle.write("old")
        with mock.patch.object(parse_Python.OpenFile, "open_by_association") as opener:
            self.run_it([], wants_open=True)
        opener.assert_called_once_with(self.flow)

    def test_open_opens_the_flow_file_after_a_perfect_parse_and_only_then(self):
        with mock.patch.object(parse_Python.OpenFile, "open_by_association") as opener:
            self.run_it([], wants_open=True)
            opener.assert_called_once_with(self.flow)
        with mock.patch.object(parse_Python.OpenFile, "open_by_association") as opener:
            os.remove(self.flow)
            self.run_it([], wants_open=False)
            opener.assert_not_called()

    def test_open_does_not_open_when_the_parse_is_not_perfect(self):
        with mock.patch.object(parse_Python, "run", side_effect=parse_Python.Failure("check", "different")), mock.patch.object(parse_Python.OpenFile, "open_by_association") as opener:
            code, out, _ = self.run_it([], wants_open=True)
        self.assertEqual(code, 1)
        self.assertIn("not opened", out)
        self.assertEqual(out.strip().split("\n")[-1], "FAILED (check): different")
        opener.assert_not_called()

    def test_a_missing_component_is_asked_before_the_parse_and_a_no_stops_it(self):
        with mock.patch.object(parse_Python.ProjectEnv, "route", return_value=None), mock.patch.object(parse_Python.Needs.Declaration, "missing", return_value=[BLACK_NEED]), mock.patch.object(Install.subprocess, "run") as run:
            code, out, asker = self.run_it([False])
        self.assertEqual(code, 1)
        run.assert_not_called()
        self.assertIn("pip install black", out)
        self.assertFalse(os.path.exists(self.flow))

    def test_a_missing_component_and_yes_installs_then_the_original_run_goes_on(self):
        state = {"missing": [BLACK_NEED]}

        def gone(self):
            return state["missing"]

        def worked(command):
            state["missing"] = []
            return mock.Mock(returncode=0)

        with mock.patch.object(parse_Python.ProjectEnv, "route", return_value=None), mock.patch.object(parse_Python.Needs.Declaration, "missing", gone), mock.patch.object(Install.subprocess, "run", side_effect=worked) as run:
            code, out, _ = self.run_it([True])
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 1)
        self.assertIn("PERFECT", out)
        self.assertTrue(os.path.exists(self.flow))


class CombineTests(unittest.TestCase):
    SAMPLE = (
        "import os\nimport sys\n\n\ndef f(node, self):\n    start_line = node.lineno - 1\n    end_line = node.end_lineno - 1  # keep\n"
        "    indent = self._get_indent(start_line)\n    # a note\n    print(indent)\n    if start_line:\n        a = 1\n        b = 2\n"
        '    c = """one\ntwo"""\n    d = 5\n    return end_line\n\n\nx = 1\n'
    )

    def collapsed(self, text, types=("set",)):
        return Combine.collapse(rows(text), types)

    def test_the_linear_kinds_are_derived_and_never_a_compound_row(self):
        self.assertEqual(sorted(Combine.LINEAR), ["event", "output", "process", "set"])
        for kind in ("input", "end", "branch", "path", "bend", "loop", "lend", "generic"):
            self.assertNotIn(kind, Combine.LINEAR)
        self.assertEqual(Combine.unknown(["set", "branch", "x"]), ["branch", "x"])

    def test_a_run_of_two_or_more_is_wrapped_and_a_single_row_is_left_alone(self):
        result = self.collapsed("a = 1\nb = 2\nprint(a)\n")
        self.assertEqual([r.kind for r in result.rows], ["note", "generic", "generic", "generic", "note"])
        self.assertEqual((result.runs, result.rows_in_runs), (1, 3))
        single = self.collapsed("a = 1\n")
        self.assertEqual([r.kind for r in single.rows], ["set"])
        self.assertEqual(single.runs, 0)

    def test_the_marks_are_the_begin_and_end_inline_notes(self):
        result = self.collapsed("a = 1\nb = 2\n")
        self.assertEqual((result.rows[0].text, result.rows[-1].text), (";@begininline", ";@endinline"))

    def test_each_row_keeps_its_kind_in_its_comment_then_a_space_then_its_own_comment(self):
        result = self.collapsed("a = 1\nb = 2  # tail\n# own\nc = 3\n")
        comments = [r.comment for r in result.rows if r.kind == "generic"]
        self.assertEqual(comments, ["set", "set  tail", "set  own", "set"])

    def test_only_the_named_types_run_and_a_mix_runs_together(self):
        text = "import os\na = 1\nb = 2\n"
        self.assertEqual(self.collapsed(text, ("set",)).rows_in_runs, 2)
        self.assertEqual(self.collapsed(text, ("event",)).runs, 0)
        both = self.collapsed(text, ("set", "event"))
        self.assertEqual((both.runs, both.rows_in_runs), (1, 3))

    def test_a_compound_row_ends_a_run_and_is_never_inside_one(self):
        text = "a = 1\nb = 2\nif a:\n    c = 3\n    d = 4\nwhile a:\n    e = 5\n    f = 6\ndef g():\n    h = 7\n    i = 8\n"
        result = self.collapsed(text)
        self.assertEqual(result.runs, 4)
        inside = False
        for row in result.rows:
            if row.kind == "note":
                inside = row.text == ";@begininline"
            elif inside:
                self.assertEqual(row.kind, "generic")
        self.assertFalse(inside)

    def test_the_first_line_of_a_statement_over_several_lines_is_not_collapsed(self):
        result = self.collapsed('a = 1\nb = 2\nc = """one\ntwo"""\nd = 4\ne = 5\n')
        self.assertEqual([r.text for r in result.rows if r.kind == "set"], ['c = """one'])

    def test_a_note_or_generic_row_ends_a_run(self):
        result = self.collapsed("a = 1\nb = 2\nv = [\n    1,\n    2,\n]\nc = 3\nd = 4\n")
        self.assertEqual(result.runs, 2)

    def test_the_export_is_the_same_before_and_after_the_combine(self):
        formatted = RoundTrip.black_text(self.SAMPLE)
        before = FlowToPy.export(parse_Python.rows_of(formatted))
        for types in (("set",), ("set", "event"), ("event",)):
            after = FlowToPy.export(Combine.collapse(parse_Python.rows_of(formatted), types).rows)
            self.assertEqual(before, after, types)

    def test_a_generic_row_in_an_inline_box_whose_comment_is_no_kind_stays_generic(self):
        rows_in = [Row("note", ";@begininline", None), Row("generic", "x = 1", "just a word"), Row("generic", "y = 2", None), Row("note", ";@endinline", None)]
        self.assertEqual(FlowToPy.export(rows_in), "x = 1\ny = 2\n")

    def test_every_sample_and_the_parser_itself_round_trip_with_every_linear_kind_combined(self):
        paths = sorted(glob.glob(os.path.join(ROOT, "test_files", "*.py"))) + sorted(glob.glob(os.path.join(APP, "*.py")))
        for path in paths:
            with self.subTest(os.path.basename(path)):
                with open(path, encoding="utf-8") as handle:
                    formatted = RoundTrip.black_text(handle.read())
                folder = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, folder)
                flow = os.path.join(folder, "case.vfc")
                collapsed = Combine.collapse(parse_Python.rows_of(formatted), Combine.LINEAR)
                FlowFile.write_file(flow, collapsed.rows, "_case.py")
                result = RoundTrip.check(formatted, flow)
                self.assertEqual(result.problem, "")
                self.assertEqual(result.difference, [], "\n".join(result.difference))

    def test_arguments_the_file_first_then_combine_and_its_types(self):
        read = parse_Python.read_arguments
        rule = Combine.Rule
        self.assertEqual(read(["x.py", "--combine"]), ("x.py", False, rule(("set", "process"), ())))
        self.assertEqual(read(["x.py", "--combine", "set", "event"]), ("x.py", False, rule(("set", "event"), ())))
        self.assertEqual(read(["--open", "x.py", "--combine", "set"]), ("x.py", True, rule(("set",), ())))
        self.assertEqual(read(["x.py", "--combine", "set", "--open"]), ("x.py", True, rule(("set",), ())))
        self.assertEqual(read(["x.py"]), ("x.py", False, rule(Combine.DEFAULT, ())))
        self.assertEqual(read(["x.py", "--no-combine"]), ("x.py", False, None))
        self.assertEqual(read(["x.py", "--nocombine"]), ("x.py", False, None))
        self.assertEqual(read(["--no-combine", "--open", "x.py"]), ("x.py", True, None))
        self.assertEqual(read(["x.py", "--no-combine", "output"]), ("x.py", False, rule(Combine.DEFAULT, ("output",))))
        self.assertEqual(read(["x.py", "--combine", "all", "--no-combine", "event"]), ("x.py", False, rule(("all",), ("event",))))
        self.assertIsNone(read(["x.py", "--no-combine", "--combine"]))
        self.assertIsNone(read(["x.py", "--no-combine", "--no-combine"]))
        self.assertIsNone(read(["--combine"]))
        self.assertIsNone(read(["x.py", "--combine", "--combine"]))
        self.assertIsNone(read(["x.py", "y.py", "--combine"]))

    def test_the_combine_is_on_by_default_for_sets_and_processes(self):
        self.assertEqual(Combine.DEFAULT, ("set", "process"))
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "case.py")
        with open(path, "w") as handle:
            handle.write("a = 1\nprint(a)\nb = 2\nreturn_value = b\n")
        code, out = printed(parse_Python.main, ["p", path])
        self.assertEqual(code, 0)
        self.assertIn("inline boxes", out)
        with open(path + ".vfc") as handle:
            text = handle.read()
        self.assertIn(";@begininline", text)
        self.assertIn("// set", text)

    def test_a_comment_only_row_does_not_end_a_run_and_output_is_combined_only_when_named(self):
        from FlowFile import Row
        rows_in = [Row("output", "a", None), Row("set", "", "a comment"), Row("output", "b", None)]
        self.assertEqual(Combine.collapse(rows_in, Combine.DEFAULT).runs, 0)
        found = Combine.collapse(rows_in, ("output",))
        self.assertEqual(found.runs, 1)
        self.assertEqual(found.rows_in_runs, 3)
        middle = found.rows[2]
        self.assertEqual((middle.kind, middle.text, middle.comment), ("generic", "", "set a comment"))
        lone = [Row("set", "", "c"), Row("output", "a", None), Row("output", "b", None)]
        self.assertEqual(Combine.collapse(lone, ("output",)).rows_in_runs, 3)
        only_comments = [Row("set", "", "c"), Row("set", "", "d")]
        self.assertEqual(Combine.collapse(only_comments, ("output",)).runs, 0)

    def test_no_combine_writes_flat_rows_and_the_check_is_perfect(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "case.py")
        with open(path, "w") as handle:
            handle.write("a = 1\nb = 2\nprint(a)\n")
        code, out = printed(parse_Python.main, ["p", path, "--no-combine"])
        self.assertEqual(code, 0)
        self.assertIn("PERFECT", out)
        self.assertNotIn("inline boxes", out)
        with open(path + ".vfc") as handle:
            self.assertNotIn(";@begininline", handle.read())

    def test_combine_and_no_combine_together_are_not_usable(self):
        with mock.patch("builtins.input", return_value=""):
            code, out = printed(parse_Python.main, ["p", "x.py", "--no-combine", "--combine"])
        self.assertEqual(code, 2)

    def test_a_file_after_the_types_is_taken_as_a_type_and_said(self):
        with mock.patch("builtins.input", return_value=""):
            code, out = printed(parse_Python.main, ["p", "--combine", "set", "x.py"])
        self.assertEqual(code, 2)
        self.assertIn("There is no input file", out)

    def test_a_type_that_is_not_linear_is_said_and_nothing_is_parsed(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "case.py")
        with open(path, "w") as handle:
            handle.write("a = 1\nb = 2\n")
        with mock.patch("builtins.input", return_value=""):
            code, out = printed(parse_Python.main, ["p", path, "--combine", "branch"])
        self.assertIn("linear rows only", out)
        self.assertIn("branch", out)
        self.assertEqual(os.listdir(folder), ["case.py"])

    def test_a_run_with_combine_writes_the_boxes_and_the_check_is_perfect(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "case.py")
        with open(path, "w") as handle:
            handle.write(self.SAMPLE)
        with mock.patch("builtins.input", return_value="yes"):
            code, out = printed(parse_Python.main, ["p", path, "--combine"])
        self.assertEqual(code, 0)
        self.assertIn("PERFECT", out)
        self.assertIn("inline boxes", out)
        with open(path + ".vfc") as handle:
            text = handle.read()
        self.assertIn(";@begininline", text)
        self.assertIn("generic(start_line = node.lineno - 1);// set", text)
        with open(path) as handle:
            self.assertEqual(handle.read(), self.SAMPLE)


class FailureReportTests(unittest.TestCase):
    """What a host that starts the parser with no console input (VFlow) relies on: exit 0 only for a clean verified parse, and a plain last line that says which step failed and why."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.py")
        self.write("a = 1\nb = 2\n")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def main(self, *extra):
        """main() the way a host calls it: the console has no input."""
        with mock.patch("builtins.input", side_effect=EOFError()):
            return printed(parse_Python.main, ["p", self.path] + list(extra))

    @staticmethod
    def last(out):
        return out.rstrip("\n").split("\n")[-1]

    def test_a_clean_parse_exits_0_and_a_closed_console_is_never_waited_on(self):
        code, out = self.main()
        self.assertEqual(code, 0)
        self.assertIn("PERFECT", out)
        self.assertTrue(os.path.exists(self.path + ".vfc"))

    def test_a_file_that_is_not_python_exits_1_and_the_last_line_says_detect_and_where_black_stopped(self):
        self.write("function f(x) {\n  return x;\n}\nvar a = 1;\n")
        code, out = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(self.last(out).startswith("FAILED (detect):"), self.last(out))
        self.assertIn("1:9", self.last(out))
        self.assertFalse(os.path.exists(self.path + ".vfc"))

    def test_a_file_that_is_not_text_exits_1_and_says_read(self):
        with open(self.path, "wb") as handle:
            handle.write(b"\xff\xfe\x00bad")
        code, out = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(self.last(out).startswith("FAILED (read):"), self.last(out))

    def test_a_missing_file_exits_1_and_says_read(self):
        os.remove(self.path)
        code, out = self.main()
        self.assertEqual(code, 1)
        self.assertEqual(self.last(out), "FAILED (read): no such file: %s" % self.path)

    def test_the_parser_failing_on_a_construct_exits_1_says_parse_and_where_inside_the_parser(self):
        with mock.patch.object(parse_Python, "rows_of", side_effect=ValueError("no row for this node")):
            code, out = self.main()
        self.assertEqual(code, 1)
        self.assertIn("FAILED (parse): ValueError: no row for this node", self.last(out))
        self.assertIn("inside the parser:", self.last(out))
        self.assertFalse(os.path.exists(self.path + ".vfc"))

    def test_a_parse_that_exports_back_different_exits_1_and_the_last_line_says_check_and_the_line(self):
        original = parse_Python.rows_of

        def dropped(text, progress=None):
            return [row for row in original(text, progress) if row.text != "b = 2"]

        with mock.patch.object(parse_Python, "rows_of", dropped):
            code, out = self.main()
        self.assertEqual(code, 1)
        last = self.last(out)
        self.assertTrue(last.startswith("FAILED (check):"), last)
        self.assertIn("different Python", last)
        self.assertIn("line 2 of the source as Black writes it: b = 2", last)
        self.assertIn("NOT PERFECT", out)

    def test_a_long_difference_is_cut_and_the_summary_is_still_the_last_line(self):
        self.write("".join("v%d = %d\n" % (n, n) for n in range(40)))
        original = parse_Python.rows_of

        def dropped(text, progress=None):
            return [row for row in original(text, progress) if not row.text.startswith("v")]

        with mock.patch.object(parse_Python, "rows_of", dropped):
            code, out = self.main()
        self.assertEqual(code, 1)
        self.assertIn("more lines of difference", out)
        self.assertTrue(self.last(out).startswith("FAILED (check):"))
        self.assertLessEqual(len(out.strip().split("\n")), 50)  #   the PROGRESS lines (at most 21) come first

    def test_an_export_that_is_not_python_exits_1_and_the_last_line_says_so(self):
        with mock.patch.object(RoundTrip, "check", return_value=RoundTrip.Check("x = (", ["-a", "+b"], "Black cannot read the export: bad")):
            code, out = self.main()
        self.assertEqual(code, 1)
        self.assertIn("its export is not Python: Black cannot read the export: bad", self.last(out))

    def test_a_flow_file_that_cannot_be_written_exits_1_and_says_write(self):
        with mock.patch.object(parse_Python.FlowFile, "write_file", side_effect=PermissionError("denied")):
            code, out = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(self.last(out).startswith("FAILED (write): PermissionError: denied"), self.last(out))

    def test_an_old_flow_file_and_a_closed_console_is_overwritten_exit_0_nothing_waits(self):
        with open(self.path + ".vfc", "w") as handle:
            handle.write("old")
        code, out = self.main()
        self.assertEqual(code, 0)
        self.assertNotIn("no answer", out)
        with open(self.path + ".vfc") as handle:
            self.assertNotEqual(handle.read(), "old")

    def test_black_missing_and_a_closed_console_exit_1_with_the_pip_line_then_the_reason_last(self):
        with mock.patch.object(parse_Python.ProjectEnv, "route", return_value=None), mock.patch.object(parse_Python.Needs.Declaration, "missing", return_value=[BLACK_NEED]), mock.patch.object(Install.subprocess, "run") as run, mock.patch.object(InstallPanel.Screen, "install", return_value=None):
            code, out = self.main()  #   no window can open here: the console question stays, and counts as NO
        self.assertEqual(code, 1)
        run.assert_not_called()
        self.assertIn("pip install black", out)
        self.assertTrue(self.last(out).startswith("FAILED (needs):"), self.last(out))
        self.assertFalse(os.path.exists(self.path + ".vfc"))

    def test_nothing_waits_for_input_when_the_console_has_none(self):
        with mock.patch("builtins.input", side_effect=AssertionError("waited for input")) as reader:
            reader.side_effect = EOFError()
            for argv in (["p", self.path], ["p", self.path, "--combine"], ["p", self.path, "--open"]):
                with mock.patch.object(parse_Python.OpenFile, "open_by_association"):
                    os.path.exists(self.path + ".vfc") and os.remove(self.path + ".vfc")
                    code, _ = printed(parse_Python.main, argv)
                self.assertEqual(code, 0, argv)

    def test_the_last_line_of_a_failure_is_one_line(self):
        self.write("def f(:\n  pass\n")
        _, out = self.main()
        self.assertNotIn("\n", self.last(out))

    def test_describe_says_where_in_the_file_when_the_exception_knows(self):
        self.assertEqual(parse_Python.describe(SyntaxError("bad", ("f.py", 7, 1, "x"))), "SyntaxError: bad (f.py, line 7)")
        self.assertEqual(parse_Python.describe(ValueError("x")).split(" (inside")[0], "ValueError: x")
        err = ValueError("x")
        err.lineno = 9
        self.assertIn("(line 9 of the file)", parse_Python.describe(err))


    def test_a_clean_parse_ends_with_the_parsed_line_after_the_progress_lines(self):
        self.write("".join("v%d = %d\n" % (n, n) for n in range(40)))
        code, out = self.main()
        lines = out.rstrip("\n").split("\n")
        self.assertEqual(code, 0)
        self.assertTrue(lines[-1].startswith("PARSED: 40 rows written to "), lines[-1])
        self.assertIn("the round trip is PERFECT", lines[-1])
        progress = [line for line in lines if line.startswith("PROGRESS ")]
        self.assertEqual(progress[0], "PROGRESS 0%")
        self.assertEqual(progress[-1], "PROGRESS 100%")
        numbers = [int(line.split()[1].rstrip("%")) for line in progress]
        self.assertEqual(numbers, sorted(set(numbers)))
        self.assertLess(lines.index(progress[-1]), lines.index(lines[-1]))

    def test_the_parsed_line_is_last_also_after_open(self):
        with mock.patch.object(OpenFile, "open_by_association", return_value=True):
            code, out = self.main("--open")
        self.assertEqual(code, 0)
        self.assertTrue(out.rstrip("\n").split("\n")[-1].startswith("PARSED:"))

    def test_a_failure_still_ends_with_the_failed_line_and_no_parsed_line(self):
        self.write("function f(x) {\n  return x;\n}\nvar a = 1;\n")
        code, out = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(self.last(out).startswith("FAILED ("))
        self.assertNotIn("PARSED:", out)

    def test_every_line_is_sent_at_once(self):
        flushes = []

        class Spy(io.StringIO):
            def flush(self):
                flushes.append(1)
                super().flush()

        spy = Spy()
        with redirect_stdout(spy):
            parse_Python.say("PROGRESS 5%")
        self.assertEqual(len(flushes), 1)


    @staticmethod
    def read(path):
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def broken(self):
        self.write("import os\n\n\ndef f(x):\n    y = foo(a,\n            b c)\n    return y\n")

    def test_a_broken_file_exits_0_writes_the_flow_file_and_the_last_line_says_recovered(self):
        self.broken()
        code, out = self.main()
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.path + ".vfc"))
        last = self.last(out)
        self.assertTrue(last.startswith("RECOVERED: "), last)
        self.assertIn("2 lines could not be parsed", last)
        self.assertNotIn("PERFECT", out)
        self.assertNotIn("PARSED:", out)

    def test_the_progress_lines_still_come_first_and_reach_one_hundred(self):
        self.broken()
        code, out = self.main()
        self.assertIn("PROGRESS 0%", out)
        self.assertIn("PROGRESS 100%", out)

    def test_the_recovered_rows_are_in_the_flow_file_with_their_comments(self):
        self.broken()
        self.main()
        flow = FlowFile.read_rows(self.path + ".vfc")
        self.assertEqual([r.comment for r in flow if r.comment], ["recovered line:     y = foo(a,", "recovered line:             b c)"])
        self.assertIn("return y", [r.text for r in flow])

    def test_the_round_trip_is_not_run_and_the_run_says_so(self):
        self.broken()
        with mock.patch.object(RoundTrip, "check", side_effect=AssertionError("must not run")):
            code, out = self.main()
        self.assertEqual(code, 0)
        self.assertIn("check      not run", out)

    def test_the_detector_line_is_printed_for_every_file_and_a_clean_file_is_not_recovered(self):
        code, out = self.main()
        self.assertIn("detect     100% Python", out)
        self.assertNotIn("recover", out)
        self.assertTrue(self.last(out).startswith("PARSED:"))

    def test_a_file_that_is_not_python_exits_1_and_the_last_line_says_detect(self):
        self.write("function f(x) {\n  return x;\n}\nvar a = 1;\n")
        code, out = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(self.last(out).startswith("FAILED (detect): this does not look like Python"), self.last(out))
        self.assertFalse(os.path.exists(self.path + ".vfc"))

    def test_the_source_is_never_changed_by_a_recovery(self):
        self.broken()
        before = self.read(self.path)
        self.main()
        self.assertEqual(self.read(self.path), before)

    def test_a_recovered_file_is_opened_when_asked(self):
        self.broken()
        with mock.patch.object(OpenFile, "open_by_association", return_value=True) as opened:
            code, out = self.main("--open")
        self.assertEqual(code, 0)
        opened.assert_called_once_with(self.path + ".vfc")
        self.assertTrue(self.last(out).startswith("RECOVERED:"))

    def test_a_walk_failure_on_clean_python_is_still_a_failure_not_a_recovery(self):
        with mock.patch.object(parse_Python, "rows_of", side_effect=ValueError("no row")):
            code, out = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(self.last(out).startswith("FAILED (parse):"))
        self.assertNotIn("recover", out)

    def test_combine_works_on_a_recovered_file(self):
        self.write("a = 1\nb = 2\nc = = 3\n")
        code, out = self.main("--combine")
        self.assertEqual(code, 0)
        self.assertTrue(self.last(out).startswith("RECOVERED:"))


class SameProgramTests(unittest.TestCase):
    BASE = "import os\nclass A:\n    X = 1\n    def f(self):\n        return 1\n    def g(self):\n        return 2\n"

    def test_moved_things_are_the_same_program(self):
        moved = "class A:\n    def g(self):\n        return 2\n    def f(self):\n        return 1\n    X = 1\nimport os\n"
        self.assertEqual(SameProgram.compare(self.BASE, moved), [])

    def test_spacing_and_comments_do_not_count(self):
        other = self.BASE.replace("return 1", "# a note\n\n        return 1")
        self.assertEqual(SameProgram.compare(self.BASE, other), [])

    def test_a_changed_body_is_named(self):
        self.assertEqual(SameProgram.compare(self.BASE, self.BASE.replace("return 2", "return 3")), ["different: A.g"])

    def test_a_missing_method_is_named(self):
        other = self.BASE.replace("    def g(self):\n        return 2\n", "")
        self.assertEqual(SameProgram.compare(self.BASE, other), ["missing in the second: A.g"])

    def test_a_missing_import_is_named(self):
        found = SameProgram.compare(self.BASE, self.BASE.replace("import os\n", ""))
        self.assertEqual(len(found), 1)
        self.assertIn("import", found[0].lower())

    def test_the_order_inside_a_method_counts(self):
        one = "def f():\n    a = 1\n    b = 2\n"
        two = "def f():\n    b = 2\n    a = 1\n"
        self.assertEqual(SameProgram.compare(one, two), ["different: f"])


class PanelDeclaration:
    """Needs for the window: required() lists them all, missing() those not 'installed' yet."""

    def __init__(self, needs, missing):
        self.needs = list(needs)
        self.left = list(missing)

    def required(self):
        return list(self.needs)

    def missing(self):
        return list(self.left)


class FakePip:
    """Stands in for the pip process: says one line, and 'installs' (empties the missing list) unless told to fail."""

    code = 0
    declaration = None
    started = []

    def __init__(self, command, on_line):
        self.command = command
        self.on_line = on_line
        self.stopped = False
        FakePip.started.append(command)

    def run(self):
        self.on_line("pip says hello")
        if FakePip.code == 0:
            FakePip.declaration.left = []
        return FakePip.code

    def stop(self):
        self.stopped = True


class ConsoleCanAnswerTests(unittest.TestCase):
    def test_a_terminal_can_answer(self):
        with mock.patch.object(Console.sys, "stdin", mock.Mock(isatty=lambda: True)):
            self.assertTrue(Console.can_answer())

    def test_a_pipe_a_closed_input_and_no_input_object_cannot(self):
        with mock.patch.object(Console.sys, "stdin", mock.Mock(isatty=lambda: False)):
            self.assertFalse(Console.can_answer())
        with mock.patch.object(Console.sys, "stdin", None):
            self.assertFalse(Console.can_answer())
        closed = mock.Mock()
        closed.isatty.side_effect = ValueError("closed")
        with mock.patch.object(Console.sys, "stdin", closed):
            self.assertFalse(Console.can_answer())


class ScreenRouteTests(unittest.TestCase):
    """Install.ensure with a screen: nothing missing opens nothing; a window decides; no window keeps the console question."""

    def test_nothing_missing_opens_no_window(self):
        screen = mock.Mock()
        result, _ = printed(Install.ensure, FakeDeclaration([]), ScriptedAsker([]), screen)
        self.assertTrue(result)
        screen.install.assert_not_called()

    def test_the_window_answer_is_used_and_no_console_question_is_asked(self):
        asker = ScriptedAsker([])
        for outcome in (True, False):
            screen = mock.Mock()
            screen.install.return_value = outcome
            result, _ = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), asker, screen)
            self.assertEqual(result, outcome)
        self.assertEqual(asker.asked, [])

    def test_no_window_possible_keeps_the_console_question(self):
        screen = mock.Mock()
        screen.install.return_value = None
        asker = ScriptedAsker([False])
        result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), asker, screen)
        self.assertFalse(result)
        self.assertEqual(len(asker.asked), 1)

    def test_screen_without_tkinter_answers_none(self):
        with mock.patch.dict(sys.modules, {"tkinter": None}):
            self.assertIsNone(InstallPanel.Screen.install(FakeDeclaration([BLACK_NEED])))

    def test_summary_names_what_is_not_installed_and_what_is_needed(self):
        declaration = PanelDeclaration([BLACK_NEED, Needs.Need("Other", "other", ("other",), "")], [BLACK_NEED])
        self.assertEqual(Install.summary(declaration), "Not installed: Black. Needs: Black, Other.")

    def test_closed_window_is_a_not_installed_last_line_and_exit_1(self):
        screen = mock.Mock()
        screen.install.return_value = False
        path = os.path.join(tempfile.mkdtemp(), "a.py")
        with open(path, "w") as handle:
            handle.write("a = 1\n")
        out = io.StringIO()
        with mock.patch.object(parse_Python.ProjectEnv, "route", return_value=None), mock.patch.object(parse_Python.Needs.Declaration, "missing", return_value=[BLACK_NEED]), redirect_stdout(out):
            code = parse_Python.command_line(path, False, screen=screen)
        self.assertEqual(code, 1)
        last = out.getvalue().strip().splitlines()[-1]
        self.assertTrue(last.startswith("FAILED (needs): Not installed: Black. Needs: Black"), last)
        shutil.rmtree(os.path.dirname(path))


class PipTests(unittest.TestCase):
    def test_a_real_process_lines_and_exit_code(self):
        lines = []
        code = InstallPanel.Pip([sys.executable, "-c", "print('one'); print('two')"], lines.append).run()
        self.assertEqual((code, lines), (0, ["one", "two"]))

    def test_a_failing_process_gives_its_code(self):
        self.assertEqual(InstallPanel.Pip([sys.executable, "-c", "import sys; sys.exit(3)"], lambda line: None).run(), 3)


def a_window():
    """A Tk module that can open a window here, or None (no tkinter, or no display)."""
    try:
        import tkinter
        tkinter.Tk().destroy()
    except Exception:
        return None
    return tkinter


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.tk = a_window()
        if self.tk is None:
            self.skipTest("no tkinter or no display here")
        FakePip.started = []
        FakePip.code = 0

    def open(self, missing=True):
        found = Needs.Need("Found", "found", ("os",), "")
        needs = [BLACK_NEED, found]
        declaration = PanelDeclaration(needs, [BLACK_NEED] if missing else [])
        FakePip.declaration = declaration
        panel = InstallPanel.Panel(declaration, command_for=Needs.install_command)
        panel.build(self.tk)
        return panel, declaration

    def test_missing_is_marked_and_ticked_found_is_shown_as_found(self):
        panel, _ = self.open()
        (black, black_tick, black_missing), (found, found_tick, found_missing) = panel.rows
        self.assertTrue(black_missing and black_tick.get())
        self.assertFalse(found_missing or found_tick.get())
        self.assertIn("MISSING", panel.row_text(black, True))
        self.assertIn("found", panel.row_text(found, False))
        panel.window.destroy()

    def test_the_window_names_the_python_that_runs_the_parser(self):
        panel, _ = self.open()
        texts = [w.cget("text") for w in panel.window.winfo_children() if w.winfo_class() == "Label"]
        self.assertTrue(any(sys.executable in text for text in texts))
        panel.window.destroy()

    def test_install_runs_one_pip_for_the_ticked_missing_one_and_the_window_ends_ok(self):
        panel, _ = self.open()
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertTrue(panel.result)
        self.assertEqual(FakePip.started, [[sys.executable, "-m", "pip", "install", "black"]])

    def test_unticked_package_is_not_installed_and_the_window_stays(self):
        panel, _ = self.open()
        panel.rows[0][1].set(False)
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertEqual(FakePip.started, [])
        self.assertFalse(panel.result)
        self.assertIn("Still missing: Black", panel.log.get("1.0", "end"))
        panel.window.destroy()

    def test_a_failure_stays_in_the_window_and_nothing_is_retried(self):
        panel, _ = self.open()
        FakePip.code = 2
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
            panel.install_pressed()  #   a second press while it is over is its own press: it is the person's
        self.assertFalse(panel.result)
        self.assertIn("pip could not install black (exit code 2)", panel.log.get("1.0", "end"))
        self.assertEqual(len(FakePip.started), 2)  #   one per press, never on its own
        panel.window.destroy()

    def test_pip_lines_are_shown_in_the_window(self):
        panel, _ = self.open()
        FakePip.code = 2
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertIn("pip says hello", panel.log.get("1.0", "end"))
        panel.window.destroy()

    def test_closing_the_window_before_install_runs_no_pip(self):
        panel, _ = self.open()
        with mock.patch.object(InstallPanel, "Pip", FakePip):
            panel.close()
        self.assertEqual(FakePip.started, [])
        self.assertFalse(panel.result)

    def test_closing_during_the_install_stops_that_pip_and_ends(self):
        panel, declaration = self.open()

        class ClosingPip(FakePip):
            def run(self):
                panel.close()  #   the red X pressed while pip runs
                return None if self.stopped else 0

        with mock.patch.object(InstallPanel, "Pip", ClosingPip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertFalse(panel.result)
        self.assertEqual(len(FakePip.started), 1)

    def test_a_real_pip_stop_ends_the_process(self):
        pip = InstallPanel.Pip([sys.executable, "-c", "import time\nfor i in range(100):\n    print(i, flush=True)\n    time.sleep(0.2)"], lambda line: pip.stop())
        self.assertIsNone(pip.run())
        self.assertIsNotNone(pip.child.poll())


STAMP_HEX = "a" * 64


def stamped(source, hex_text=STAMP_HEX):
    """A code file as VFlow exports it: its stamp in a comment of the header."""
    return "# VFlow export\n# ;@exportfingerprint sha256 %s\n%s" % (hex_text, source)


class StampTests(unittest.TestCase):
    def test_the_stamp_is_found_and_its_line_is_taken_out(self):
        found, text = Stamp.Stamp.split(stamped("a = 1\n"))
        self.assertEqual(found, STAMP_HEX)
        self.assertNotIn("exportfingerprint", text)
        self.assertEqual(text, "# VFlow export\na = 1\n")

    def test_no_stamp_is_none_and_the_text_is_the_same(self):
        self.assertEqual(Stamp.Stamp.split("a = 1\n"), (None, "a = 1\n"))

    def test_a_mark_without_a_whole_fingerprint_is_not_a_stamp_and_stays(self):
        text = "# ;@exportfingerprint sha256 1234\na = 1\n"
        self.assertEqual(Stamp.Stamp.split(text), (None, text))

    def test_a_capital_hex_is_read_as_lower_case(self):
        self.assertEqual(Stamp.Stamp.split("# ;@exportfingerprint sha256 %s\n" % ("AB" * 32))[0], "ab" * 32)

    def test_the_fingerprint_ignores_the_line_ending_and_sees_every_other_change(self):
        self.assertEqual(Stamp.Stamp.fingerprint("a\r\nb\n"), Stamp.Stamp.fingerprint("a\nb\n"))
        self.assertNotEqual(Stamp.Stamp.fingerprint("a\nb\n"), Stamp.Stamp.fingerprint("a\nc\n"))
        self.assertEqual(len(Stamp.Stamp.fingerprint("x")), 64)

    def test_the_backup_is_named_before_the_extension(self):
        self.assertEqual(Stamp.Replace.backup_path("/x/test.py.vfc"), "/x/test.py.bak.vfc")


class ReplaceRuleTests(unittest.TestCase):
    """What happens to a flow file already on disk, from a code file with and without a stamp."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.py")
        self.source = "def f(a):\n    return a\n"
        self.flow = self.path + ".vfc"
        self.backup = os.path.join(self.folder, "case.py.bak.vfc")

    def write_source(self, text):
        with open(self.path, "w") as handle:
            handle.write(text)

    def write_flow(self, text):
        with open(self.flow, "w", newline="") as handle:
            handle.write(text)

    def parse(self):
        asker = ScriptedAsker([])
        code, out = printed(parse_Python.command_line, self.path, False, None, asker)
        self.assertEqual(asker.asked, [])
        return code, out

    def read(self, path):
        with open(path) as handle:
            return handle.read()

    def test_decide_new_fresh_same_edited_and_unreadable(self):
        self.assertEqual(Stamp.Replace.decide(None, self.flow), Stamp.NEW)
        self.write_flow("old\n")
        self.assertEqual(Stamp.Replace.decide(None, self.flow), Stamp.FRESH)
        self.assertEqual(Stamp.Replace.decide(Stamp.Stamp.fingerprint("old\n"), self.flow), Stamp.SAME)
        self.assertEqual(Stamp.Replace.decide(STAMP_HEX, self.flow), Stamp.EDITED)
        with open(self.flow, "wb") as handle:
            handle.write(b"\xff\xfe\x00bad")
        self.assertEqual(Stamp.Replace.decide(STAMP_HEX, self.flow), Stamp.EDITED)

    def test_a_raw_file_with_no_stamp_overwrites_and_keeps_no_backup(self):
        self.write_source(self.source)
        self.write_flow("old\n")
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.backup))
        self.assertNotIn("backup", out)

    def test_a_stamp_that_matches_the_flow_on_disk_overwrites_quietly_with_no_backup(self):
        self.write_flow("what VFlow exported\n")
        self.write_source(stamped(self.source, Stamp.Stamp.fingerprint("what VFlow exported\n")))
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.backup))
        self.assertIn("replaced", out)
        self.assertNotEqual(self.read(self.flow), "what VFlow exported\n")

    def test_a_stamp_that_does_not_match_keeps_the_edited_flow_as_the_backup_then_overwrites(self):
        self.write_flow("edited in VFlow, never exported\n")
        self.write_source(stamped(self.source))
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertEqual(self.read(self.backup), "edited in VFlow, never exported\n")
        self.assertIn("kept as case.py.bak.vfc", out)
        self.assertNotEqual(self.read(self.flow), "edited in VFlow, never exported\n")

    def test_the_one_backup_is_replaced_by_the_next_one_never_numbered(self):
        self.write_source(stamped(self.source))
        self.write_flow("first edit\n")
        self.parse()
        self.write_flow("second edit\n")
        self.parse()
        self.assertEqual(self.read(self.backup), "second edit\n")
        self.assertEqual(sorted(name for name in os.listdir(self.folder) if "bak" in name), ["case.py.bak.vfc"])

    def test_a_stamp_with_no_flow_file_on_disk_just_writes_it(self):
        self.write_source(stamped(self.source))
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.backup))
        self.assertNotIn("replaced", out)

    def test_the_stamp_line_is_not_parsed_into_the_flow_and_the_source_is_untouched(self):
        self.write_source(stamped(self.source))
        before = self.read(self.path)
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertIn("PERFECT", out)
        self.assertNotIn("exportfingerprint", self.read(self.flow))
        self.assertEqual(self.read(self.path), before)

    def test_a_parse_that_fails_keeps_no_backup_and_leaves_the_old_flow_file(self):
        self.write_flow("edited\n")
        self.write_source(stamped("function f(x) {\n  return x;\n}\nvar a = 1;\n"))
        code, out = self.parse()
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.backup))
        self.assertEqual(self.read(self.flow), "edited\n")


class ProgressTests(unittest.TestCase):
    """0.7.0: the PROGRESS lines and the PARSED line a host (VFlow) reads from the output."""

    def lines_of(self, total, reached):
        said = []
        progress = Progress.Progress(total, said.append)
        progress.start()
        for line in reached:
            progress.reach(line)
        progress.finish()
        return said

    def test_it_starts_at_zero_and_ends_at_one_hundred(self):
        said = self.lines_of(100, [])
        self.assertEqual(said, ["PROGRESS 0%", "PROGRESS 100%"])

    def test_it_prints_steps_of_five_percent_once_and_never_goes_back(self):
        said = self.lines_of(100, [3, 7, 7, 12, 50, 40, 51, 99])
        self.assertEqual(said, ["PROGRESS %d%%" % n for n in (0, 5, 10, 50, 95, 100)])

    def test_a_long_file_prints_at_most_twenty_one_lines(self):
        said = self.lines_of(100000, range(1, 100001))
        self.assertEqual(len(said), 21)

    def test_a_line_past_the_end_is_the_end(self):
        said = self.lines_of(10, [50])
        self.assertEqual(said[-1], "PROGRESS 100%")

    def test_an_empty_text_does_not_divide_by_zero(self):
        self.assertEqual(self.lines_of(0, [1])[-1], "PROGRESS 100%")

    def test_the_walker_tells_the_progress_the_line_of_each_statement(self):
        said = []
        progress = Progress.Progress(5, said.append)
        parse_Python.rows_of("a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n", progress)
        self.assertEqual(said, ["PROGRESS 0%", "PROGRESS 20%", "PROGRESS 40%", "PROGRESS 60%", "PROGRESS 80%", "PROGRESS 100%"][1:])

    def test_the_walk_without_a_progress_is_silent(self):
        self.assertTrue(parse_Python.rows_of("a = 1\n"))


class DetectTests(unittest.TestCase):
    """0.8.0: the quick look at how much of a text is Python."""

    def percent(self, text):
        return Detect.Detector.verdict(text).percent

    def test_python_that_parses_is_one_hundred_percent_and_says_it_parses(self):
        verdict = Detect.Detector.verdict("import os\nx = os.sep\n")
        self.assertEqual((verdict.percent, verdict.parses), (100, True))

    def test_a_text_with_an_undefined_name_still_parses(self):
        self.assertEqual(self.percent("x = nothing_here + 1\n"), 100)

    def test_broken_python_is_mostly_python(self):
        self.assertGreaterEqual(self.percent("def f(x:\n    return 1\nprint(f(2))\n"), 80)

    def test_a_fragment_with_a_loose_else_is_python(self):
        self.assertGreaterEqual(self.percent("else:\n    x = 1\n    return x\n"), Detect.MIN_PYTHON)

    def test_javascript_is_not_python(self):
        self.assertLess(self.percent("function f(x) {\n  return x;\n}\nvar a = 1;\n"), 20)

    def test_c_is_not_python(self):
        self.assertLess(self.percent("#include <stdio.h>\nint main() {\n  return 0;\n}\n"), 20)

    def test_plain_words_are_not_python(self):
        self.assertLess(self.percent("this is a note to myself\nabout the meeting tomorrow\n"), Detect.MIN_PYTHON)

    def test_an_empty_text_and_a_text_of_comments_parse_so_they_are_one_hundred(self):
        self.assertEqual(self.percent("\n\n"), 100)  #   it parses: there is nothing wrong with it
        self.assertEqual(self.percent("# a\n# b"), 100)

    def test_it_runs_nothing(self):
        with mock.patch("builtins.exec", side_effect=AssertionError), mock.patch("builtins.eval", side_effect=AssertionError):
            self.percent("import this_does_not_exist\n")


class RecoverTests(unittest.TestCase):
    """0.8.0: the pieces of a text that Black will not take."""

    def recover(self, text):
        return Recover.recover(text, RoundTrip.black_text, parse_Python.rows_of)

    def marks(self, result):
        return [row for row in result.rows if (row.comment or "").startswith(Recover.MARK)]

    def test_pieces_are_the_statements_and_a_statement_over_lines_is_one(self):
        pieces = Recover.Pieces.of("a = 1\nb = foo(1,\n        2)\n# c\nif x:\n    y = 1\n".split("\n"))
        self.assertEqual(pieces, [(1, 1), (2, 3), (5, 5), (6, 6)])

    def test_pieces_after_a_bracket_that_never_closes_are_single_lines(self):
        pieces = Recover.Pieces.of("a = 1\nb = (1,\nc = 2\n".split("\n"))
        self.assertEqual(pieces[0], (1, 1))
        self.assertEqual(pieces[1:3], [(2, 2), (3, 3)])

    def test_a_good_statement_around_a_broken_one_stays_a_row(self):
        result = self.recover("a = 1\nb = = 2\nc = 3\n")
        self.assertEqual([r.text for r in result.rows], ["a = 1", "", "c = 3"])
        self.assertEqual(result.rows[1].kind, "generic")
        self.assertEqual(result.recovered, 1)
        self.assertEqual(result.why, "")

    def test_the_comment_holds_the_line_as_written_with_its_indentation(self):
        result = self.recover("def f():\n    if x ==:\n        pass\n    return 1\n")
        row = self.marks(result)[0]
        self.assertEqual(row.comment, "recovered line:     if x ==:")

    def test_a_broken_header_keeps_its_body_in_the_diagram(self):
        result = self.recover("def f(x):\n    if x ==:\n        return 1\n    return 2\n")
        self.assertEqual([r.kind for r in result.rows], ["input", "branch", "path", "set", "bend", "set", "end"])
        self.assertEqual(result.rows[1].text, "")
        self.assertEqual(result.rows[3].text, "return 1")

    def test_a_statement_over_lines_becomes_one_blank_row_for_each_line(self):
        result = self.recover("x = foo(a,\n        b c)\ny = 1\n")
        marks = self.marks(result)
        self.assertEqual([r.comment for r in marks], ["recovered line: x = foo(a,", "recovered line:         b c)"])
        self.assertTrue(all(r.kind == "generic" and r.text == "" for r in marks))
        self.assertEqual(result.recovered, 2)

    def test_a_bracket_that_never_closes_at_the_end_is_recovered(self):
        result = self.recover("a = 1\nprint(f(\n")
        self.assertEqual([r.text for r in result.rows], ["a = 1", ""])
        self.assertEqual(self.marks(result)[0].comment, "recovered line: print(f(")

    def test_a_loose_else_is_recovered_and_its_body_is_kept(self):
        result = self.recover("a = 1\nelse:\n    b = 2\n")
        self.assertEqual([r.kind for r in result.rows], ["set", "branch", "path", "set", "bend"])
        self.assertEqual(result.rows[3].text, "b = 2")

    def test_a_header_with_no_body_is_recovered(self):
        result = self.recover("def f():\nx = 1\n")
        self.assertEqual(self.marks(result)[0].comment, "recovered line: def f():")
        self.assertIn("x = 1", [r.text for r in result.rows])

    def test_a_header_at_the_end_with_no_body_is_recovered(self):
        result = self.recover("x = 1\ndef f():\n")
        self.assertEqual(self.marks(result)[0].comment, "recovered line: def f():")

    def test_a_line_that_is_indented_for_no_reason_is_recovered(self):
        result = self.recover("a = 1\n    b = 2\nc = 3\n")
        self.assertEqual(self.marks(result)[0].comment, "recovered line:     b = 2")
        self.assertEqual([r.text for r in result.rows if r.text], ["a = 1", "c = 3"])

    def test_nothing_is_lost_every_broken_line_is_in_a_comment(self):
        source = "x = (1,\ny = = 2\nz = 3 3\ndef f(:\n    pass\n"
        result = self.recover(source)
        kept = [r.comment[len(Recover.MARK):] for r in self.marks(result)]
        for line in ("y = = 2", "z = 3 3", "def f(:"):
            self.assertIn(line, kept)

    def test_when_the_cut_text_cannot_be_taken_the_whole_text_is_recovered_and_it_says_why(self):
        with mock.patch.object(Recover.Cutter, "run", return_value=False):
            result = self.recover("a = 1\n\nb = = 2\n")
        self.assertEqual([r.comment for r in result.rows], ["recovered line: a = 1", "recovered line: b = = 2"])
        self.assertTrue(result.why)
        self.assertEqual(result.recovered, 2)

    def test_when_black_refuses_the_cut_text_the_whole_text_is_recovered(self):
        def refuse(text):
            raise ValueError("no")

        result = Recover.recover("a = 1\nb = = 2\n", refuse, parse_Python.rows_of)
        self.assertIn("could not be read: no", result.why)
        self.assertEqual(len(result.rows), 2)

    def test_the_placeholder_never_reaches_a_row(self):
        result = self.recover("a = 1\nb = = 2\nif x ==:\n    pass\n")
        self.assertFalse(any("__recovered_" in (r.text or "") for r in result.rows))


# ---- 0.10.0: the stem harness retrofit (language.json, extension window, combine breakers, the environment in the app tree) ----


class LanguageFileTests(unittest.TestCase):
    def test_language_json_names_this_parser(self):
        found = Language.read()
        self.assertEqual(found["name"], "Parser_Python")
        self.assertEqual(found["key"], "python.key")
        self.assertIn(".py", found["extensions"])
        self.assertEqual(found["entry"], "app/parse_Python.py")
        self.assertTrue(os.path.isfile(os.path.join(ROOT, *found["entry"].split("/"))))

    def test_language_json_lives_in_its_language_folder_of_the_app_tree_not_the_root(self):
        folder = os.path.join(ROOT, "app_tree", "language", Language.FOLDER)
        self.assertEqual(Language.FOLDER, "PYTHON")
        self.assertEqual(os.path.normpath(Language.PATH), os.path.normpath(os.path.join(folder, "language.json")))
        self.assertTrue(os.path.isfile(Language.PATH))
        self.assertFalse(os.path.exists(os.path.join(ROOT, "language.json")))
        self.assertEqual(os.listdir(os.path.join(ROOT, "app_tree", "language", Language.FOLDER)).count("language.json"), 1)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "app_tree", "user", "README.md")))

    def test_a_missing_language_file_stops_loudly_with_its_path(self):
        with self.assertRaises(FileNotFoundError) as caught:
            Language.read(os.path.join(tempfile.gettempdir(), "no_such_folder", "language.json"))
        self.assertIn("language.json is missing", str(caught.exception))

    def test_the_footer_key_is_the_one_in_language_json_and_the_window_is_written(self):
        text = FlowFile.file_text([], "_x.py", window=(30, 40, 500, 400))
        self.assertIn("; 30 40 500 400 1 110   378   72    python.key  0", text)

    def test_an_extension_that_is_not_listed_gives_a_sentence_and_a_listed_one_none(self):
        self.assertEqual(Language.mismatch("a.py"), "")
        self.assertEqual(Language.mismatch("A.PY"), "")
        self.assertIn("incompatible extension .txt", Language.mismatch("a.txt"))


class ExtensionWindowTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.txt")
        with open(self.path, "w") as handle:
            handle.write("a = 1\n")

    def run_with(self, answer):
        asked = []

        def chooser(path):
            asked.append(path)
            return answer

        with mock.patch.object(parse_Python.Needs.Declaration, "missing", return_value=[]):
            code, out = printed(parse_Python.command_line, self.path, False, Combine.DEFAULT, None, None, chooser)
        return code, out, asked

    def test_cancel_parses_nothing_and_the_last_line_says_so(self):
        code, out, asked = self.run_with(ExtensionPanel.CANCEL)
        self.assertEqual(code, 1)
        self.assertEqual(len(asked), 1)
        self.assertEqual(out.strip().split("\n")[-1], parse_Python.CANCELLED_LINE)
        self.assertFalse(os.path.exists(self.path + ".vfc"))

    def test_continue_parses_with_a_warning(self):
        code, out, _ = self.run_with(ExtensionPanel.CONTINUE)
        self.assertEqual(code, 0)
        self.assertIn("warning    incompatible extension .txt", out)
        self.assertTrue(os.path.exists(self.path + ".vfc"))

    def test_no_screen_means_the_warning_and_the_parse(self):
        code, out, _ = self.run_with(None)
        self.assertEqual(code, 0)
        self.assertIn("parsed anyway", out)

    def test_a_listed_extension_never_asks(self):
        listed = os.path.join(self.folder, "ok.py")
        with open(listed, "w") as handle:
            handle.write("a = 1\n")
        asked = []
        with mock.patch.object(parse_Python.Needs.Declaration, "missing", return_value=[]):
            code, _ = printed(parse_Python.command_line, listed, False, Combine.DEFAULT, None, None, asked.append)
        self.assertEqual(code, 0)
        self.assertEqual(asked, [])

    def test_the_message_names_the_file_the_parser_and_the_accepted_extensions(self):
        text = ExtensionPanel.message("/x/a.rs", "Parser_Python", [".py", ".pyw"])
        self.assertIn("a.rs", text)
        self.assertIn("Parser_Python", text)
        self.assertIn(".py .pyw", text)


class CombineBreakerTests(unittest.TestCase):
    def test_a_breaker_kind_is_left_out_and_wins_over_the_named_kinds(self):
        self.assertEqual(Combine.effective(Combine.Rule(("all",), ("event",))), ("set", "process", "output"))
        self.assertEqual(Combine.effective(Combine.Rule(("set", "process"), ("set",))), ("process",))
        self.assertIsNone(Combine.effective(Combine.Rule(("set",), ("set",))))

    def test_unknown_kind_names_are_refused_by_the_command_line(self):
        with mock.patch("builtins.input", return_value=""):
            code, out = printed(parse_Python.main, ["p", "x.py", "--no-combine", "banana"])
        self.assertEqual(code, 2)
        self.assertIn("banana", out)


REQUIREMENT_LINES = ["black==26.10.1"]


class EnvDeclaration:
    """Stands in for the declaration: what is missing, and the needs that ask for a Python."""

    def __init__(self, missing, python="3.10"):
        self.left = list(missing)
        self.python = python

    def missing(self):
        return list(self.left)

    def required(self):
        return [Needs.Need("Black", "black==26.10.1", ("black",), "", self.python)]


class FakeEnvScreen:
    def __init__(self, outcome):
        self.outcome = outcome

    def ask_and_build(self, base, steps):
        return self.outcome


class FakeInstaller:
    """Stands in for subprocess.run: nothing is downloaded and nothing is installed. venv: makes the folder with a stub Python. pip: reads the requirements file, checks every line is a pinned name==version, writes a stub file into the folder. Any other command is the program started again inside the environment."""

    PIN = re.compile(r"^[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*$")

    def __init__(self):
        self.calls = []
        self.checked = []

    def __call__(self, command, *args, **kwargs):
        self.calls.append(list(command))
        if command[-2:-1] == ["venv"]:
            stub = ProjectEnv.python_path(command[-1])
            os.makedirs(os.path.dirname(stub), exist_ok=True)
            with open(stub, "w", encoding="utf-8") as handle:
                handle.write("stub python\n")
        elif command[1:4] == ["-m", "pip", "install"]:
            with open(command[-1], "r", encoding="utf-8") as handle:
                self.checked = [line.strip() for line in handle if line.strip() and not line.startswith("#")]
            for line in self.checked:
                if not self.PIN.match(line):
                    return mock.Mock(returncode=1)
            with open(os.path.join(ProjectEnv.ENV_DIR, "INSTALLED_STUB.txt"), "w", encoding="utf-8") as handle:
                handle.write("\n".join(self.checked) + "\n")
        return mock.Mock(returncode=0)


class FakeDialog:
    """Stands in for the Tk window: shown once; the user presses Yes or No. On Yes the real steps run one after the other."""

    def __init__(self, presses_yes):
        self.presses_yes = presses_yes
        self.shown = 0

    def ask_and_build(self, base, steps):
        self.shown += 1
        if not self.presses_yes:
            return "declined"
        return "built" if ProjectEnv.build(steps) else "failed"


class EnvLayoutTests(unittest.TestCase):
    def test_the_environment_and_its_requirements_live_in_the_app_tree_not_the_root(self):
        expected = os.path.join(Needs.ROOT, "app_tree", "env")
        self.assertEqual(os.path.normpath(ProjectEnv.ENV_DIR), os.path.normpath(expected))
        self.assertEqual(os.path.normpath(ProjectEnv.REQUIREMENTS), os.path.normpath(os.path.join(Needs.ROOT, "app_tree", "requirements.txt")))
        self.assertTrue(os.path.isfile(ProjectEnv.REQUIREMENTS))
        self.assertFalse(os.path.normpath(ProjectEnv.REQUIREMENTS).startswith(os.path.normpath(expected) + os.sep))
        self.assertFalse(os.path.exists(os.path.join(Needs.ROOT, "env")))
        self.assertFalse(os.path.exists(os.path.join(Needs.ROOT, "requirements.txt")))

    def test_every_pip_package_the_project_names_is_listed_in_the_requirements(self):
        packages = [need.package for need in Needs.Declaration().required() if need.package]
        with open(ProjectEnv.REQUIREMENTS, "r", encoding="utf-8") as handle:
            lines = [line.strip() for line in handle if line.strip() and not line.startswith("#")]
        for package in packages:
            self.assertIn(package, lines)

    def test_the_oldest_python_asked_is_read_from_the_needs(self):
        self.assertEqual(ProjectEnv.wanted(EnvDeclaration([], "3.10")), (3, 10))
        self.assertEqual(ProjectEnv.wanted(EnvDeclaration([], "")), (0, 0))

    def test_a_run_already_inside_the_environment_is_never_handed_on_again(self):
        with mock.patch("ProjectEnv.inside", return_value=True), mock.patch("ProjectEnv.subprocess.run") as run:
            self.assertIsNone(ProjectEnv.route(["a.py"], EnvDeclaration(["x"]), ScriptedAsker([])))
        run.assert_not_called()

    def test_nothing_missing_and_no_environment_still_asks_to_build_one(self):
        asker = ScriptedAsker([False])
        with mock.patch("ProjectEnv.interpreter", return_value=None), mock.patch("ProjectEnv.inside", return_value=False):
            self.assertIsNone(ProjectEnv.route(["a.py"], EnvDeclaration([]), asker, FakeEnvScreen(None)))
        self.assertEqual(len(asker.asked), 1)

    def test_an_existing_environment_gets_the_run_and_its_exit_code_comes_back(self):
        with mock.patch("ProjectEnv.interpreter", return_value="/e/python"), mock.patch("ProjectEnv.inside", return_value=False):
            with mock.patch("ProjectEnv.subprocess.run", return_value=mock.Mock(returncode=7)) as run:
                result = ProjectEnv.route(["a.py"], EnvDeclaration([]), ScriptedAsker([]))
        self.assertEqual(result, 7)
        self.assertEqual(run.call_count, 1)


class EnvInstallInTheAppTreeTests(unittest.TestCase):
    """The whole first-run install, fast: a stand-in window, a stand-in installer, a temporary project. Nothing is downloaded or installed."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.env = os.path.join(self.root, "app_tree", "env")
        os.makedirs(self.env)
        self.requirements_path = os.path.join(self.root, "app_tree", "requirements.txt")
        with open(self.requirements_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(REQUIREMENT_LINES) + "\n")
        self.patches = [
            mock.patch("ProjectEnv.ENV_DIR", self.env),
            mock.patch("ProjectEnv.REQUIREMENTS", self.requirements_path),
            mock.patch("ProjectEnv.inside", return_value=False),
        ]
        for patch in self.patches:
            patch.start()
        self.addCleanup(lambda: [patch.stop() for patch in self.patches])
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_yes_in_the_window_installs_into_the_app_tree_env_and_runs_inside_it(self):
        installer = FakeInstaller()
        dialog = FakeDialog(True)
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.py"], EnvDeclaration(["x"]), ScriptedAsker([]), dialog)
        self.assertEqual(result, 0)
        self.assertEqual(dialog.shown, 1)
        self.assertEqual(installer.checked, REQUIREMENT_LINES)
        self.assertTrue(os.path.isfile(os.path.join(self.env, "INSTALLED_STUB.txt")))
        self.assertEqual(os.listdir(self.root), ["app_tree"])  #   nothing at the root of the project
        started = installer.calls[-1]
        self.assertEqual(started[0], ProjectEnv.python_path(self.env))
        self.assertEqual(started[1:], [ProjectEnv.SCRIPT, "a.py"])

    def test_no_in_the_window_leaves_the_app_tree_env_as_it_was(self):
        installer = FakeInstaller()
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.py"], EnvDeclaration(["x"]), ScriptedAsker([]), FakeDialog(False))
        self.assertIsNone(result)
        self.assertEqual(installer.calls, [])
        self.assertEqual(os.listdir(self.env), [])

    def test_a_badly_written_requirement_fails_the_install_loudly(self):
        with open(self.requirements_path, "w", encoding="utf-8") as handle:
            handle.write("black\n")
        installer = FakeInstaller()
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, out = printed(ProjectEnv.route, ["a.py"], EnvDeclaration(["x"]), ScriptedAsker([]), FakeDialog(True))
        self.assertEqual(result, 1)
        self.assertIn("FAILED (environment)", out)
        self.assertFalse(os.path.exists(os.path.join(self.env, "INSTALLED_STUB.txt")))

    def test_a_missing_requirements_file_stops_loudly_before_anything_is_built(self):
        os.remove(self.requirements_path)
        installer = FakeInstaller()
        dialog = FakeDialog(True)
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, out = printed(ProjectEnv.route, ["a.py"], EnvDeclaration(["x"]), ScriptedAsker([]), dialog)
        self.assertEqual(result, 1)
        self.assertIn("FAILED (environment): the requirements file is missing", out)
        self.assertEqual(installer.calls, [])
        self.assertEqual(dialog.shown, 0)

    def test_an_old_environment_at_the_root_is_not_used(self):
        old = os.path.join(self.root, "env")
        stub = ProjectEnv.python_path(old)
        os.makedirs(os.path.dirname(stub))
        with open(stub, "w", encoding="utf-8") as handle:
            handle.write("stub python\n")
        installer = FakeInstaller()
        dialog = FakeDialog(True)
        with mock.patch("ProjectEnv.subprocess.run", installer):
            printed(ProjectEnv.route, ["a.py"], EnvDeclaration(["x"]), ScriptedAsker([]), dialog)
        self.assertEqual(dialog.shown, 1)
        self.assertTrue(os.path.isfile(os.path.join(self.env, "INSTALLED_STUB.txt")))

    def test_nothing_missing_and_no_environment_builds_one_and_runs_inside_it(self):
        installer = FakeInstaller()
        dialog = FakeDialog(True)
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.py"], EnvDeclaration([]), ScriptedAsker([]), dialog)
        self.assertEqual(result, 0)
        self.assertEqual(dialog.shown, 1)
        self.assertTrue(os.path.isfile(os.path.join(self.env, "INSTALLED_STUB.txt")))

    def test_an_empty_requirements_file_builds_an_environment_with_nothing_in_it(self):
        with open(self.requirements_path, "w", encoding="utf-8") as handle:
            handle.write("# nothing is needed\n")
        installer = FakeInstaller()
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.py"], EnvDeclaration([]), ScriptedAsker([]), FakeDialog(True))
        self.assertEqual(result, 0)
        self.assertEqual(installer.checked, [])
        self.assertTrue(os.path.isfile(ProjectEnv.python_path(self.env)))

    def test_no_window_means_the_console_is_asked_and_the_install_goes_the_same_way(self):
        installer = FakeInstaller()
        asker = ScriptedAsker([True])
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.py"], EnvDeclaration(["x"]), asker, FakeEnvScreen(None))
        self.assertEqual(result, 0)
        self.assertEqual(len(asker.asked), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.env, "INSTALLED_STUB.txt")))


class OldPythonTests(unittest.TestCase):
    def test_a_python_older_than_asked_gives_a_sentence_naming_both(self):
        need = Needs.Need("Black", "black==26.10.1", ("black",), "", "3.10")
        text = Needs.too_old(need, (3, 9))
        self.assertIn("needs Python 3.10 or newer", text)
        self.assertIn("this is Python 3.9", text)
        self.assertIsNone(Needs.too_old(need, (3, 10)))


class FakeText:
    def __init__(self, text):
        self.text = text

    def get(self, start, end):
        return self.text


class FakeClipboardWindow:
    def __init__(self):
        self.clipboard = None

    def clipboard_clear(self):
        self.clipboard = ""

    def clipboard_append(self, text):
        self.clipboard += text


class EnvPanelCopyTests(unittest.TestCase):
    def test_copy_puts_the_whole_text_of_the_box_on_the_clipboard(self):
        panel = EnvPanel.Panel(["py"], [])
        panel.window = FakeClipboardWindow()
        panel.log = FakeText("> step one\nERROR: it failed\n")
        panel.copy()
        self.assertEqual(panel.window.clipboard, "> step one\nERROR: it failed\n")

    def test_the_window_has_a_copy_button_next_to_build(self):
        import inspect

        source = inspect.getsource(EnvPanel.Panel.build)
        self.assertIn('text="Copy"', source)
        self.assertIn("command=self.copy", source)


PATCHES = []


def new_screen():
    """The stand-in window of every test that runs main: it answers NO, so no window opens and nothing is built (the first run asks to build app_tree/env even when nothing is missing)."""
    return FakeEnvScreen("declined")


def setUpModule():
    PATCHES.append(mock.patch.object(EnvPanel, "Screen", new_screen))
    PATCHES[0].start()


def tearDownModule():
    PATCHES.pop().stop()


if __name__ == "__main__":
    unittest.main()
