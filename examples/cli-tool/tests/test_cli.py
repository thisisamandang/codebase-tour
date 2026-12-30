import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from csvq import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PEOPLE = os.path.join(ROOT, "data", "people.csv")


def csvq(*args):
    """Run `python3 -m csvq ...` in a subprocess, exactly as a user would."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [sys.executable, "-m", "csvq", *args],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=30,
    )


class EndToEndTest(unittest.TestCase):
    def test_query_prints_a_table(self):
        proc = csvq("select name, age where age > 40 order by age desc limit 3", PEOPLE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.splitlines(),
            [
                "name            | age",
                "----------------+----",
                "Max Placeholder |  58",
                "Eli Demo        |  52",
                "Kit Sample      |  47",
                "(3 rows)",
            ],
        )

    def test_json_format(self):
        proc = csvq("--format", "json", "select name, salary where name contains 'max'", PEOPLE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [{"name": "Max Placeholder", "salary": None}])

    def test_csv_format(self):
        proc = csvq("query", "-f", "csv", "select name, rating where age < 27", PEOPLE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "name,rating\nGus Example,3.7\nNia Testperson,\n")

    def test_schema(self):
        proc = csvq("schema", PEOPLE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertTrue(lines[0].startswith("column"))
        self.assertIn("age", lines[3])
        self.assertIn("int", lines[3])
        self.assertIn("float", lines[7])

    def test_syntax_error_shows_position_and_exits_2(self):
        proc = csvq("select name where age >", PEOPLE)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("syntax error at position 24", proc.stderr)
        self.assertIn("  select name where age >\n" + " " * 25 + "^", proc.stderr)

    def test_unknown_column_exits_2(self):
        proc = csvq("select nme", PEOPLE)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("did you mean 'name'", proc.stderr)

    def test_missing_file_exits_1(self):
        proc = csvq("select *", os.path.join(ROOT, "data", "nope.csv"))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("file not found", proc.stderr)

    def test_type_error_mid_stream_writes_nothing_to_stdout_in_every_format(self):
        for fmt in ("table", "csv", "json"):
            with self.subTest(format=fmt):
                proc = csvq("-f", fmt, "select name where city > 5", PEOPLE)
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertIn("cannot compare", proc.stderr)


class InProcessTest(unittest.TestCase):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_query_is_the_default_command(self):
        self.assertEqual(
            cli._with_default_command(["select *", "x.csv"]), ["query", "select *", "x.csv"]
        )
        self.assertEqual(cli._with_default_command(["schema", "x.csv"]), ["schema", "x.csv"])

    def test_options_before_the_query_still_default_to_query(self):
        code, out, _ = self.run_main("--format", "csv", "select name limit 1", PEOPLE)
        self.assertEqual((code, out), (0, "name\nAna Sample\n"))

    def test_unreadable_file_messages_are_specific(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.run_main("select *", tmp)  # a directory
            self.assertEqual(code, 1)
            self.assertIn("is a directory", err)
            path = os.path.join(tmp, "locked.csv")
            with open(path, "w") as handle:
                handle.write("a\n1\n")
            os.chmod(path, 0)
            try:
                if os.access(path, os.R_OK):
                    self.skipTest("running as a user that ignores file permissions")
                code, _, err = self.run_main("select *", path)
            finally:
                os.chmod(path, 0o600)
        self.assertEqual(code, 1)
        self.assertIn("permission denied", err)

    def test_malformed_csv_encoding_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.csv")
            with open(path, "wb") as handle:
                handle.write(b"a,b\n\xff\xfe,1\n")
            code, _, err = self.run_main("select *", path)
        self.assertEqual(code, 1)
        self.assertIn("not valid CSV", err)


if __name__ == "__main__":
    unittest.main()
