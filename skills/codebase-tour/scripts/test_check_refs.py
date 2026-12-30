"""Tests for check_refs.py.

Run from the repo root:
    python3 -m unittest skills/codebase-tour/scripts/test_check_refs.py

Every test builds its own throwaway repo in a temporary directory and runs the
script as a subprocess, exactly the way an agent would run it.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_refs.py")

APP_PY = "".join("line %d of app\n" % n for n in range(1, 11))  # 10 lines

ADD_PY = "def add(a, b):\n    return a + b\n"

FAIL_LINE = re.compile(r"^FAIL \S.*: .+ \| Fix: .+$")


class ToolTestCase(unittest.TestCase):
    """Gives each test a temp repo plus helpers to write files and run the tool."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.repo = os.path.join(self.base, "repo")
        os.mkdir(self.repo)

    def write(self, rel, content, root=None):
        path = os.path.join(root or self.repo, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def write_json(self, rel, data, root=None):
        return self.write(rel, json.dumps(data), root=root)

    def run_tool(self, *args, cwd=None):
        proc = subprocess.run(
            [sys.executable, SCRIPT] + list(args),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            cwd=cwd,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def run_repo(self, mode, path, *extra):
        return self.run_tool(mode, path, "--repo", self.repo, *extra)

    def fail_lines(self, out):
        return [line for line in out.splitlines() if line.startswith("FAIL ")]

    def assert_ok(self, result):
        code, out, err = result
        self.assertEqual(code, 0, "stdout:\n%s\nstderr:\n%s" % (out, err))
        self.assertEqual(self.fail_lines(out), [])
        self.assertTrue(out.splitlines()[-1].startswith("OK:"), out)

    def assert_fails(self, result, *needles):
        code, out, err = result
        self.assertEqual(code, 1, "stdout:\n%s\nstderr:\n%s" % (out, err))
        fails = self.fail_lines(out)
        self.assertTrue(fails, out)
        self.assertTrue(out.splitlines()[-1].startswith("FAILED:"), out)
        for needle in needles:
            self.assertIn(needle, out)
        return out


# --------------------------------------------------------------------------
# Codemap helpers
# --------------------------------------------------------------------------

def ref(file, start, end):
    return {"file": file, "start": start, "end": end}


def make_codemap(module_refs=None):
    """A valid codemap (the nine answers). module_refs overrides the refs of module 'api' only.

    It holds 11 refs: 4 in modules, 2 in trace steps, 1 in trace.example, 1 in data_model,
    1 in how_to_run, 1 in surprises and 1 start_here file.
    """
    if module_refs is None:
        module_refs = [ref("src/app.py", 1, 5)]
    return {
        "summary": "A tiny app.",
        "audience": "Developers who run it locally.",
        "stack": ["Python"],
        "how_to_run": {"command": "python app.py", "refs": [ref("src/app.py", 1, 1)]},
        "focus": None,
        "modules": [
            {"id": "api", "name": "API", "role": "serves requests",
             "refs": module_refs},
            {"id": "db", "name": "Database", "role": "stores data",
             "refs": [ref("src/app.py", 6, 8)]},
            {"id": "cache", "name": "Cache", "role": "remembers answers",
             "refs": [ref("src/app.py", 2, 3)]},
            {"id": "jobs", "name": "Jobs", "role": "runs background work",
             "refs": [ref("src/app.py", 4, 5)]},
        ],
        "trace": {
            "title": "Handling a request",
            "why": "It is the main thing the app does.",
            "example": {"input": "GET /thing/1", "refs": [ref("src/app.py", 2, 3)], "values": ["id 1"]},
            "steps": [
                {"module": "api", "what": "receive", "refs": [ref("src/app.py", 1, 2)]},
                {"module": "db", "what": "store", "refs": [ref("src/app.py", 9, 10)]},
            ],
        },
        "data_model": [
            {"entity": "Thing", "relates_to": [], "refs": [ref("src/app.py", 3, 4)]},
            {"entity": "Other", "relates_to": ["Thing"], "refs": []},
        ],
        "surprises": [
            {"what": "Layout is conventional.", "refs": [ref("src/app.py", 7, 7)]},
        ],
        "start_here": [{"file": "src/app.py", "why": "entry point"}],
        "skipped": [],
        "notes": [],
    }


CODEMAP_MODULE_IDS = ["api", "db", "cache", "jobs"]  # the module ids in make_codemap()


class CodemapTestCase(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)

    def check_codemap(self, data):
        path = self.write_json("codemap.json", data, root=self.base)
        return self.run_repo("codemap", path)

    def check_module_ref(self, file, start, end):
        return self.check_codemap(make_codemap([ref(file, start, end)]))


# --------------------------------------------------------------------------
# Usage and output format
# --------------------------------------------------------------------------

class UsageTests(ToolTestCase):
    def test_no_arguments_is_a_usage_error(self):
        code, _, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertTrue(err.strip())

    def test_unknown_mode_is_a_usage_error(self):
        path = self.write("x.json", "{}")
        code, _, _ = self.run_repo("bogus", path)
        self.assertEqual(code, 2)

    def test_missing_path_argument_is_a_usage_error(self):
        code, _, _ = self.run_tool("codemap", "--repo", self.repo)
        self.assertEqual(code, 2)

    def test_input_path_that_does_not_exist_is_a_usage_error(self):
        code, _, _ = self.run_repo("plan", os.path.join(self.base, "nope.md"))
        self.assertEqual(code, 2)

    def test_repo_that_is_not_a_directory_is_a_usage_error(self):
        path = self.write("codemap.json", "{}", root=self.base)
        code, _, _ = self.run_tool("codemap", path, "--repo", os.path.join(self.base, "missing"))
        self.assertEqual(code, 2)
        code, _, _ = self.run_tool("codemap", path, "--repo", path)
        self.assertEqual(code, 2)

    def test_composition_path_must_be_a_directory(self):
        path = self.write("page.html", "<p></p>")
        code, _, _ = self.run_repo("composition", path)
        self.assertEqual(code, 2)

    def test_codemap_path_must_be_a_file(self):
        code, _, _ = self.run_repo("codemap", self.repo)
        self.assertEqual(code, 2)

    def test_repo_defaults_to_current_directory(self):
        self.write("src/app.py", APP_PY)
        path = self.write_json("codemap.json", make_codemap(), root=self.base)
        code, out, err = self.run_tool("codemap", path, cwd=self.repo)
        self.assertEqual(code, 0, out + err)
        # Same file, but run from a directory that does not contain src/app.py.
        code, out, _ = self.run_tool("codemap", path, cwd=self.base)
        self.assertEqual(code, 1, out)


class OutputFormatTests(CodemapTestCase):
    def test_success_prints_only_a_summary_line(self):
        code, out, _ = self.check_codemap(make_codemap())
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["OK: 11 refs checked in codemap.json"])

    def test_failure_lines_have_where_what_and_fix(self):
        result = self.check_module_ref("src/missing.py", 1, 2)
        out = self.assert_fails(result)
        for line in self.fail_lines(out):
            self.assertRegex(line, FAIL_LINE)
        self.assertEqual(out.splitlines()[-1], "FAILED: 1 problem (11 refs checked) in codemap.json")

    def test_every_failure_gets_its_own_line_then_one_summary(self):
        data = make_codemap()
        data["modules"][0]["refs"] = [ref("src/missing.py", 1, 2), ref("src/app.py", 1, 99)]
        out = self.assert_fails(self.check_codemap(data))
        lines = out.splitlines()
        self.assertEqual(len(self.fail_lines(out)), 2)
        self.assertEqual(len([l for l in lines if not l.startswith("FAIL ")]), 1)
        self.assertEqual(lines[-1], "FAILED: 2 problems (12 refs checked) in codemap.json")


# --------------------------------------------------------------------------
# The shared ref validator, exercised through codemap mode
# --------------------------------------------------------------------------

class RefValidationTests(CodemapTestCase):
    def test_valid_ref_covering_whole_file_passes(self):
        self.assert_ok(self.check_module_ref("src/app.py", 1, 10))

    def test_single_line_ref_passes(self):
        self.assert_ok(self.check_module_ref("src/app.py", 4, 4))

    def test_missing_file_fails(self):
        out = self.assert_fails(
            self.check_module_ref("src/nope.py", 1, 2),
            "modules[0].refs[0]", "src/nope.py", "does not exist")
        self.assertIn("Fix:", out)

    def test_directory_is_not_a_regular_file(self):
        os.makedirs(os.path.join(self.repo, "src", "pkg"))
        self.assert_fails(self.check_module_ref("src/pkg", 1, 1), "src/pkg", "not a regular file")

    def test_end_past_line_count_fails_and_fix_names_the_line_count(self):
        out = self.assert_fails(
            self.check_module_ref("src/app.py", 5, 11), "src/app.py", "11")
        self.assertIn("it has 10 lines", out)
        self.assertIn("re-read src/app.py", out)

    def test_start_below_one_fails(self):
        self.assert_fails(self.check_module_ref("src/app.py", 0, 3), "1 <= start <= end <= 10")

    def test_negative_start_fails(self):
        self.assert_fails(self.check_module_ref("src/app.py", -2, 3), "1 <= start <= end <= 10")

    def test_start_greater_than_end_fails(self):
        self.assert_fails(self.check_module_ref("src/app.py", 6, 5), "1 <= start <= end <= 10", "start=6, end=5")

    def test_start_past_line_count_fails(self):
        self.assert_fails(self.check_module_ref("src/app.py", 11, 11), "10 lines")

    def test_non_integer_lines_fail(self):
        for bad in ("3", 3.0, None, True, [3]):
            with self.subTest(start=bad):
                self.assert_fails(self.check_module_ref("src/app.py", bad, 5), "integer")
            with self.subTest(end=bad):
                self.assert_fails(self.check_module_ref("src/app.py", 1, bad), "integer")

    def test_ref_object_missing_a_key_fails(self):
        data = make_codemap([{"file": "src/app.py", "start": 1}])
        self.assert_fails(self.check_codemap(data), "modules[0].refs[0]", "end")

    def test_ref_that_is_not_an_object_fails(self):
        data = make_codemap(["src/app.py:1-2"])
        self.assert_fails(self.check_codemap(data), "modules[0].refs[0]")

    def test_absolute_path_fails(self):
        target = os.path.join(self.repo, "src", "app.py")
        self.assert_fails(self.check_module_ref(target, 1, 2), "absolute")

    def test_dotdot_escape_fails_even_when_target_exists(self):
        self.write("secret-notes.txt", "outside\nthe\nrepo\n", root=self.base)
        self.assert_fails(
            self.check_module_ref("../secret-notes.txt", 1, 2), "outside the repo")

    def test_dotdot_that_stays_inside_the_repo_is_fine(self):
        self.assert_ok(self.check_module_ref("src/../src/app.py", 1, 2))

    def test_symlink_escape_fails(self):
        outside = self.write("outside.txt", "a\nb\nc\n", root=self.base)
        link = os.path.join(self.repo, "src", "link.txt")
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlinks are not available here")
        self.assert_fails(self.check_module_ref("src/link.txt", 1, 2), "outside the repo")

    def test_symlink_inside_the_repo_is_fine(self):
        link = os.path.join(self.repo, "src", "alias.py")
        try:
            os.symlink(os.path.join(self.repo, "src", "app.py"), link)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlinks are not available here")
        self.assert_ok(self.check_module_ref("src/alias.py", 1, 2))

    def test_line_count_follows_splitlines_and_ignores_a_missing_final_newline(self):
        self.write("src/short.txt", "a\nb\nc")  # 3 lines, no trailing newline
        self.assert_ok(self.check_module_ref("src/short.txt", 1, 3))
        self.assert_fails(self.check_module_ref("src/short.txt", 1, 4), "3 lines")

    def test_empty_file_has_no_valid_line_range(self):
        self.write("src/empty.txt", "")
        self.assert_fails(self.check_module_ref("src/empty.txt", 1, 1), "0 lines")

    def test_non_utf8_file_is_still_counted(self):
        path = os.path.join(self.repo, "src", "latin.txt")
        with open(path, "wb") as handle:
            handle.write(b"caf\xe9\nsecond\n")
        self.assert_ok(self.check_module_ref("src/latin.txt", 1, 2))


class ExcludedPathTests(CodemapTestCase):
    def excluded(self, rel, content="one\ntwo\nthree\n"):
        self.write(rel, content)
        return self.check_module_ref(rel, 1, 1)

    def test_env_files_are_excluded(self):
        for rel in (".env", ".env.local", "config/.env.production", ".envrc"):
            with self.subTest(rel=rel):
                self.assert_fails(self.excluded(rel), "excluded", rel)

    def test_secrets_and_credentials_directories_are_excluded(self):
        for rel in ("secrets/x", "app/secrets/db.txt", "credentials/aws.txt"):
            with self.subTest(rel=rel):
                self.assert_fails(self.excluded(rel), "excluded")

    def test_vcs_and_build_output_directories_are_excluded(self):
        for part in (".git", "node_modules", "dist", "build", "out", "target",
                     ".next", "__pycache__", "coverage", ".venv", "venv"):
            rel = "pkg/%s/file.txt" % part
            with self.subTest(part=part):
                self.assert_fails(self.excluded(rel), "excluded")

    def test_key_and_certificate_extensions_are_excluded(self):
        for ext in (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"):
            rel = "certs/server" + ext
            with self.subTest(ext=ext):
                self.assert_fails(self.excluded(rel), "excluded")

    def test_ssh_private_key_names_are_excluded(self):
        for name in ("id_rsa", "id_rsa.pub", "id_dsa", "id_ecdsa", "id_ed25519"):
            with self.subTest(name=name):
                self.assert_fails(self.excluded("ssh/" + name), "excluded")

    def test_lock_files_are_excluded(self):
        for name in ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock",
                     "pnpm-lock.yaml", "go.sum", "bun.lockb", "poetry.lock",
                     "Cargo.lock", "uv.lock", "Gemfile.lock", "composer.lock"):
            with self.subTest(name=name):
                self.assert_fails(self.excluded(name), "excluded")

    def test_service_account_json_by_name_is_excluded(self):
        for name in ("service-account.json", "my_service_account_prod.json",
                     "Service-Account-Key.JSON"):
            with self.subTest(name=name):
                self.assert_fails(self.excluded("config/" + name, "{}\n"), "excluded")

    def test_service_account_json_by_content_is_excluded(self):
        body = json.dumps({"type": "service_account", "project_id": "p"}, indent=1)
        self.assert_fails(self.excluded("config/creds.json", body), "excluded")

    def test_ordinary_json_is_not_excluded(self):
        body = json.dumps({"type": "module", "name": "x"}, indent=1)
        self.assert_ok(self.check_module_ref(self.write_and_name("config/settings.json", body), 1, 1))

    def test_json_that_is_not_an_object_is_not_excluded(self):
        self.assert_ok(self.check_module_ref(self.write_and_name("data/list.json", "[1,\n2]\n"), 1, 1))

    def test_malformed_json_is_not_excluded(self):
        self.assert_ok(self.check_module_ref(self.write_and_name("data/broken.json", "{oops\n"), 1, 1))

    def test_similar_looking_names_are_not_excluded(self):
        for rel in ("src/environment.py", "src/builder.py", "src/lockfile.py",
                    "src/blocks.py", "docs/secrets-policy.md", "src/outline.py"):
            with self.subTest(rel=rel):
                self.assert_ok(self.check_module_ref(self.write_and_name(rel, "x\ny\n"), 1, 1))

    def test_excluded_file_is_reported_even_if_it_does_not_exist(self):
        self.assert_fails(self.check_module_ref(".env", 1, 1), "excluded")

    def test_excluded_file_contents_never_appear_in_output(self):
        self.write(".env", "API_KEY=hunter2-super-secret\n")
        out = self.assert_fails(self.check_module_ref(".env", 1, 1))
        self.assertNotIn("hunter2", out)

    def write_and_name(self, rel, content):
        self.write(rel, content)
        return rel


# --------------------------------------------------------------------------
# Codemap mode
# --------------------------------------------------------------------------

class CodemapModeTests(CodemapTestCase):
    def test_valid_codemap_passes(self):
        result = self.check_codemap(make_codemap())
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 11 refs checked in codemap.json")

    def test_empty_data_model_refs_are_allowed(self):
        data = make_codemap()
        data["data_model"] = [{"entity": "X", "relates_to": [], "refs": []}]
        self.assert_ok(self.check_codemap(data))

    def test_optional_keys_may_be_absent(self):
        data = make_codemap()
        for key in ("stack", "focus", "notes"):
            del data[key]
        self.assert_ok(self.check_codemap(data))

    def test_invalid_json_is_a_failure_not_a_usage_error(self):
        path = self.write("codemap.json", "{not json", root=self.base)
        self.assert_fails(self.run_repo("codemap", path), "codemap.json", "JSON")

    def test_top_level_must_be_an_object(self):
        path = self.write("codemap.json", "[1, 2]", root=self.base)
        self.assert_fails(self.run_repo("codemap", path), "object")

    def test_each_required_key_is_checked(self):
        for key in ("summary", "audience", "how_to_run", "modules", "trace", "data_model",
                    "surprises", "start_here", "skipped"):
            data = make_codemap()
            del data[key]
            with self.subTest(key=key):
                self.assert_fails(self.check_codemap(data), "'%s'" % key)

    def test_module_with_no_refs_fails(self):
        data = make_codemap()
        data["modules"][1]["refs"] = []
        self.assert_fails(self.check_codemap(data), "modules[1]", "at least one ref")

    def test_module_without_a_refs_key_fails(self):
        data = make_codemap()
        del data["modules"][1]["refs"]
        self.assert_fails(self.check_codemap(data), "modules[1]", "refs")

    def test_trace_step_with_no_refs_fails(self):
        data = make_codemap()
        data["trace"]["steps"][1]["refs"] = []
        self.assert_fails(self.check_codemap(data), "trace.steps[1]", "at least one ref")

    def test_trace_step_naming_an_unknown_module_fails(self):
        data = make_codemap()
        data["trace"]["steps"][0]["module"] = "ghost"
        out = self.assert_fails(self.check_codemap(data), "trace.steps[0]", "ghost")
        self.assertIn("api", out)  # the fix lists the module ids that do exist
        self.assertIn("db", out)

    def test_trace_step_without_a_module_fails(self):
        data = make_codemap()
        del data["trace"]["steps"][0]["module"]
        self.assert_fails(self.check_codemap(data), "trace.steps[0]", "module")

    def test_where_uses_json_paths_for_each_section(self):
        data = make_codemap()
        data["modules"][1]["refs"] = [ref("src/app.py", 1, 2), ref("src/app.py", 1, 99)]
        data["trace"]["steps"][1]["refs"] = [ref("src/app.py", 0, 2)]
        data["data_model"][0]["refs"] = [ref("src/gone.py", 1, 1)]
        data["start_here"] = [{"file": "src/app.py", "why": "ok"},
                              {"file": "src/gone.py", "why": "missing"}]
        out = self.assert_fails(self.check_codemap(data))
        wheres = [line.split(":")[0] for line in self.fail_lines(out)]
        self.assertEqual(wheres, [
            "FAIL modules[1].refs[1]",
            "FAIL trace.steps[1].refs[0]",
            "FAIL data_model[0].refs[0]",
            "FAIL start_here[1]",
        ])

    def test_start_here_file_must_exist(self):
        data = make_codemap()
        data["start_here"] = [{"file": "src/nope.py", "why": "x"}]
        self.assert_fails(self.check_codemap(data), "start_here[0]", "does not exist")

    def test_start_here_file_must_not_be_excluded(self):
        self.write(".env", "A=1\n")
        data = make_codemap()
        data["start_here"] = [{"file": ".env", "why": "x"}]
        self.assert_fails(self.check_codemap(data), "start_here[0]", "excluded")

    def test_start_here_needs_no_line_range(self):
        data = make_codemap()
        data["start_here"] = [{"file": "src/app.py", "why": "x"}]
        self.assert_ok(self.check_codemap(data))

    def test_start_here_entry_without_a_file_fails(self):
        data = make_codemap()
        data["start_here"] = [{"why": "x"}]
        self.assert_fails(self.check_codemap(data), "start_here[0]", "file")

    def test_start_here_why_over_12_words_fails(self):
        data = make_codemap()
        long_why = "read this first because it wires every request through the router and the store"
        data["start_here"] = [{"file": "src/app.py", "why": "entry point"},
                              {"file": "src/app.py", "why": long_why}]
        out = self.assert_fails(self.check_codemap(data), "start_here[1]", "14 words")
        fails = self.fail_lines(out)
        self.assertEqual(len(fails), 1)
        fix = fails[0].split(" | Fix: ", 1)[1]
        self.assertIn("12 words", fix)

    def test_start_here_why_of_12_words_passes(self):
        data = make_codemap()
        data["start_here"] = [{"file": "src/app.py",
                               "why": "one two three four five six seven eight nine ten eleven twelve"}]
        self.assert_ok(self.check_codemap(data))

    def test_modules_must_be_a_list(self):
        data = make_codemap()
        data["modules"] = {"id": "api"}
        self.assert_fails(self.check_codemap(data), "modules", "list")

    def test_excluded_ref_inside_codemap_fails(self):
        self.write("yarn.lock", "a\nb\n")
        self.assert_fails(self.check_module_ref("yarn.lock", 1, 2), "excluded")


# --------------------------------------------------------------------------
# Codemap mode: the focus object (a focused explainer)
# --------------------------------------------------------------------------

A_JS = "".join("// line %d of a\n" % n for n in range(1, 11))  # 10 lines: the focus target
B_JS = "".join("// line %d of b\n" % n for n in range(1, 7))  # 6 lines: code the target calls
A_TEST_JS = "".join("// test line %d\n" % n for n in range(1, 6))  # 5 lines
FOCUS_KEY_NAMES = ("asked", "target", "callers", "calls", "tests", "keep", "breaks")
FOCUS_WHAT_LISTS = ("callers", "calls", "tests", "breaks")  # entries with a 'what'; keep has a 'rule'
FOCUS_NOTE = "focused checks not run"


def make_focus(target_file="src/a.js"):
    """A valid focus object whose target is src/a.js."""
    return {
        "asked": "explain src/a.js",
        "target": {"name": "the a module", "refs": [ref(target_file, 1, 10)]},
        "callers": [{"what": "the app calls it", "refs": [ref("src/app.py", 1, 2)]}],
        "calls": [{"what": "it calls b", "refs": [ref("src/b.js", 1, 3)]}],
        "tests": [{"what": "a returns its input", "refs": [ref("tests/a.test.js", 1, 5)]}],
        "keep": [{"rule": "a never returns null", "refs": [ref("src/a.js", 4, 6)]}],
        "breaks": [{"what": "the app trusts the value", "refs": [ref("src/app.py", 6, 8)]}],
    }


def make_focused_codemap():
    """make_codemap() with a focus object; the trace runs app -> a.js -> app; start_here opens on a.js."""
    data = make_codemap()
    data["focus"] = make_focus()
    data["trace"]["steps"] = [
        {"module": "api", "what": "receive", "refs": [ref("src/app.py", 1, 2)]},
        {"module": "api", "what": "work it out", "refs": [ref("src/a.js", 2, 4)]},
        {"module": "db", "what": "store", "refs": [ref("src/app.py", 9, 10)]},
    ]
    data["start_here"] = [{"file": "src/a.js", "why": "the focused code"},
                          {"file": "src/app.py", "why": "who calls it"}]
    return data


def step(module, *refs):
    return {"module": module, "what": "a stop", "refs": list(refs)}


class FocusCodemapTests(CodemapTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/a.js", A_JS)
        self.write("src/b.js", B_JS)
        self.write("tests/a.test.js", A_TEST_JS)

    def fails_once(self, data, *needles):
        out = self.assert_fails(self.check_codemap(data), *needles)
        return self.fail_lines(out)

    def test_valid_focus_object_passes(self):
        result = self.check_codemap(make_focused_codemap())
        self.assert_ok(result)
        self.assertNotIn(FOCUS_NOTE, result[1])

    def test_focus_null_passes_without_note(self):
        for value in (None, "", "   "):
            data = make_codemap()
            data["focus"] = value
            with self.subTest(value=value):
                result = self.check_codemap(data)
                self.assert_ok(result)
                self.assertNotIn(FOCUS_NOTE, result[1])

    def test_focus_text_passes_with_note(self):
        data = make_codemap()
        data["focus"] = "the checkout flow"
        result = self.check_codemap(data)
        self.assert_ok(result)
        self.assertIn(FOCUS_NOTE, result[1].splitlines()[-1])

    def test_focus_missing_key_fails(self):
        for key in FOCUS_KEY_NAMES:
            data = make_focused_codemap()
            del data["focus"][key]
            with self.subTest(key=key):
                fails = self.fails_once(data, "focus.%s" % key)
                self.assertTrue(any("focus.%s" % key in line for line in fails), fails)

    def test_focus_asked_empty_fails(self):
        data = make_focused_codemap()
        data["focus"]["asked"] = "   "
        self.assert_fails(self.check_codemap(data), "focus.asked", "non-empty")

    def test_focus_target_name_empty_fails(self):
        data = make_focused_codemap()
        data["focus"]["target"]["name"] = ""
        self.assert_fails(self.check_codemap(data), "focus.target", "name")

    def test_focus_target_without_refs_fails(self):
        data = make_focused_codemap()
        data["focus"]["target"]["refs"] = []
        self.assert_fails(self.check_codemap(data), "focus.target", "at least one ref")

    def test_focus_callers_empty_fails(self):
        data = make_focused_codemap()
        data["focus"]["callers"] = []
        self.assert_fails(self.check_codemap(data), "focus.callers", "empty")

    def test_focus_calls_and_tests_empty_pass(self):
        data = make_focused_codemap()
        data["focus"]["calls"] = []
        data["focus"]["tests"] = []
        data["focus"]["breaks"] = []
        self.assert_ok(self.check_codemap(data))

    def test_focus_keep_zero_fails(self):
        data = make_focused_codemap()
        data["focus"]["keep"] = []
        self.assert_fails(self.check_codemap(data), "focus.keep", "0 entries", "1 to 2")

    def test_focus_keep_three_fails(self):
        data = make_focused_codemap()
        data["focus"]["keep"] = data["focus"]["keep"] * 3
        self.assert_fails(self.check_codemap(data), "focus.keep", "3 entries", "1 to 2")

    def test_focus_keep_two_and_breaks_two_pass(self):
        data = make_focused_codemap()
        data["focus"]["keep"] = data["focus"]["keep"] * 2
        data["focus"]["breaks"] = data["focus"]["breaks"] * 2
        self.assert_ok(self.check_codemap(data))

    def test_focus_breaks_three_fails(self):
        data = make_focused_codemap()
        data["focus"]["breaks"] = data["focus"]["breaks"] * 3
        self.assert_fails(self.check_codemap(data), "focus.breaks", "3 entries", "0 to 2")

    def test_focus_list_key_not_a_list_fails(self):
        for key in ("callers", "calls", "tests", "keep", "breaks"):
            data = make_focused_codemap()
            data["focus"][key] = {"what": "x"}
            with self.subTest(key=key):
                self.assert_fails(self.check_codemap(data), "focus.%s" % key, "list")

    def test_focus_entry_without_what_fails(self):
        for key in FOCUS_WHAT_LISTS:
            data = make_focused_codemap()
            del data["focus"][key][0]["what"]
            with self.subTest(key=key):
                self.assert_fails(self.check_codemap(data), "focus.%s[0]" % key, "'what'")

    def test_focus_entry_not_an_object_fails(self):
        for key in FOCUS_WHAT_LISTS + ("keep",):
            data = make_focused_codemap()
            data["focus"][key][0] = "just text"
            with self.subTest(key=key):
                self.assert_fails(self.check_codemap(data), "focus.%s[0]" % key, "object")

    def test_focus_keep_entry_without_rule_fails(self):
        data = make_focused_codemap()
        data["focus"]["keep"][0] = {"what": "a rule in the wrong key", "refs": [ref("src/a.js", 4, 6)]}
        self.assert_fails(self.check_codemap(data), "focus.keep[0]", "'rule'")

    def test_focus_entry_without_refs_fails(self):
        for key in FOCUS_WHAT_LISTS + ("keep",):
            data = make_focused_codemap()
            data["focus"][key][0]["refs"] = []
            with self.subTest(key=key):
                self.assert_fails(self.check_codemap(data), "focus.%s[0]" % key, "at least one ref")

    def test_focus_ref_into_env_fails_with_excluded_fix(self):
        self.write(".env", "API_KEY=hunter2-super-secret\n")
        for where in ("focus.target.refs[0]", "focus.keep[0].refs[0]"):
            data = make_focused_codemap()
            if where.startswith("focus.target"):
                data["focus"]["target"]["refs"] = [ref(".env", 1, 1)]
            else:
                data["focus"]["keep"][0]["refs"] = [ref(".env", 1, 1)]
            with self.subTest(where=where):
                out = self.assert_fails(self.check_codemap(data), where, "excluded",
                                        "remove this ref and point at an ordinary source file")
                self.assertNotIn("hunter2", out)
                self.assertNotIn("add a ref into .env", out)  # never steered towards the excluded file
                self.assertNotIn("start_here[0]", out)

    def test_focus_middle_step_outside_target_fails(self):
        data = make_focused_codemap()
        data["trace"]["steps"][1]["refs"] = [ref("src/app.py", 5, 6)]
        fails = self.fails_once(data, "trace.steps[1]", "src/a.js")
        self.assertEqual(len(fails), 1, fails)
        self.assertTrue(fails[0].startswith("FAIL trace.steps[1]:"), fails)

    def test_focus_every_middle_step_is_checked(self):
        data = make_focused_codemap()
        data["trace"]["steps"] = [step("api", ref("src/app.py", 1, 2)), step("api", ref("src/a.js", 2, 4)),
                                  step("api", ref("src/b.js", 1, 2)), step("db", ref("src/app.py", 9, 10))]
        fails = self.fails_once(data, "trace.steps[2]")
        self.assertEqual(len(fails), 1, fails)

    def test_focus_first_and_last_steps_may_sit_outside_target(self):
        data = make_focused_codemap()
        data["trace"]["steps"] = [step("api", ref("src/b.js", 1, 2)), step("api", ref("src/a.js", 2, 4)),
                                  step("api", ref("src/a.js", 5, 6)), step("db", ref("src/app.py", 9, 10))]
        self.assert_ok(self.check_codemap(data))

    def test_focus_middle_step_may_also_cite_a_neighbour(self):
        data = make_focused_codemap()
        data["trace"]["steps"][1]["refs"] = [ref("src/b.js", 1, 2), ref("src/a.js", 2, 4)]
        self.assert_ok(self.check_codemap(data))

    def test_focus_two_step_trace_needs_one_step_in_target(self):
        cases = (
            ([step("api", ref("src/app.py", 1, 2)), step("db", ref("src/app.py", 9, 10))], False),
            ([step("api", ref("src/app.py", 1, 2)), step("db", ref("src/a.js", 9, 10))], True),
            ([step("api", ref("src/a.js", 1, 2)), step("db", ref("src/app.py", 9, 10))], True),
            ([step("api", ref("src/app.py", 1, 2))], False),
            ([step("api", ref("src/a.js", 1, 2))], True),
        )
        for steps, passes in cases:
            data = make_focused_codemap()
            data["trace"]["steps"] = steps
            with self.subTest(steps=steps):
                if passes:
                    self.assert_ok(self.check_codemap(data))
                else:
                    fails = self.fails_once(data, "trace.steps", "src/a.js")
                    self.assertEqual(len(fails), 1, fails)

    def test_focus_target_paths_normalised(self):
        data = make_focused_codemap()
        data["focus"]["target"]["refs"] = [ref("./src/a.js", 1, 10)]
        self.assert_ok(self.check_codemap(data))
        data = make_focused_codemap()
        data["trace"]["steps"][1]["refs"] = [ref("./src/a.js", 2, 4)]
        data["start_here"][0]["file"] = "src//a.js"
        self.assert_ok(self.check_codemap(data))

    def test_focus_start_here_first_must_be_target_file(self):
        data = make_focused_codemap()
        data["start_here"].reverse()
        fails = self.fails_once(data, "start_here[0]", "src/a.js")
        self.assertEqual(len(fails), 1, fails)
        self.assertTrue(fails[0].startswith("FAIL start_here[0]:"), fails)

    def test_focus_object_not_a_dict_or_string_or_null_fails(self):
        for value in (["src/a.js"], 3, True):
            data = make_codemap()
            data["focus"] = value
            with self.subTest(value=value):
                self.assert_fails(self.check_codemap(data), "FAIL focus:", "object")

    def test_focus_refs_are_counted_once(self):
        result = self.check_codemap(make_focused_codemap())
        self.assert_ok(result)
        # 11 base refs, one more trace step, one more start_here file and 6 focus refs
        self.assertEqual(result[1].strip(), "OK: 19 refs checked in codemap.json")


# --------------------------------------------------------------------------
# Plan mode
# --------------------------------------------------------------------------

def words_for(seconds):
    """A narration of the word count whose estimate (words / 2.9 + 0.8) is closest to `seconds`."""
    return " ".join(["alpha"] * max(1, int(round((seconds - 0.8) * 2.9))))


def narration_for(duration):
    """Narration text that fits a declared duration string such as '6.5 s'; 15 words if unparseable."""
    match = re.match(r"^\s*(\d+(?:\.\d+)?)", duration or "")
    seconds = float(match.group(1)) if match and float(match.group(1)) > 0 else 6.0
    return words_for(seconds)


MOTION = "camera holds on the map"


def scene(sid, refs=None, marker="-", key="refs", duration="6 s", narration=None, motion=MOTION):
    if narration is None:
        narration = narration_for(duration)
    lines = ["### %s" % sid]
    if duration is not None:
        lines.append("%s duration: %s" % (marker, duration))
    lines += ["%s narration: %s" % (marker, narration),
              "%s on screen: Something is shown." % marker]
    if motion is not None:
        lines.append("%s motion: %s" % (marker, motion))
    if refs is not None:
        lines.append("%s %s: %s" % (marker, key, refs))
    return "\n".join(lines) + "\n"


DEFAULT_LAYOUT = "Layout: flow - requests pass along a chain"


def visual_map_for(module_ids, layout=DEFAULT_LAYOUT):
    """A '## Visual map' body: the layout line, then one part line per module id with its own colour."""
    lines = [layout] + ["- %s: colour #%02x6feb, icon box" % (mid, 16 * n) for n, mid in enumerate(module_ids)]
    return "\n".join(lines)


def add_narration_section(text, visual_map=DEFAULT_LAYOUT):
    """Insert a '## Narration' section (one 'id: line' per scene) before '## Storyboard'.

    Also inserts a '## Visual map' section holding `visual_map` before it (None: no section),
    unless the text already has one.
    """
    head, marker, board = text.partition("## Storyboard\n")
    if not marker:
        return text
    lines, current = [], None
    for line in board.splitlines():
        if line.startswith("## "):
            break
        heading = re.match(r"^### (\S+)", line)
        if heading:
            current = heading.group(1)
            lines.append([current, ""])
            continue
        said = re.match(r"^\s*[-*]\s+narration\s*:\s*(.*?)\s*$", line, re.IGNORECASE)
        if said and current is not None:
            lines[-1][1] = said.group(1)
    block = "\n\n".join(("%s: %s" % (sid, said)).rstrip() for sid, said in lines)
    if not re.search(r"^target duration\s*:", head, re.I | re.M):
        head = plan_header(sum_durations(marker + board)) + head
    if visual_map is not None and not re.search(r"^## Visual map\s*$", head, re.I | re.M):
        head += "## Visual map\n\n" + visual_map + "\n\n"
    return head + "## Narration\n\n" + block + "\n\n" + marker + board


APPROVED = "approved by user on 2026-12-28"


def sum_durations(text):
    """Sum of the '- duration: N' bullets after '## Storyboard'."""
    board = text.partition("## Storyboard")[2]
    return sum(float(m) for m in re.findall(r"^\s*[-*]\s+duration\s*:\s*(\d+(?:\.\d+)?)", board, re.M | re.I))


def plain_total(total):
    text = ("%.2f" % total).rstrip("0").rstrip(".")
    return text


NO_MUSIC = "none (--no-music)"


WHOLE_REPO = "whole repo"


def plan_header(total, target=None, approval=APPROVED, music=NO_MUSIC, kind=WHOLE_REPO):
    """'Target duration', 'Approval', 'Music' and 'Kind' header lines; the target defaults to the scene total.

    music=None leaves the 'Music:' line out; kind=None leaves the 'Kind:' line out.
    """
    target = target if target is not None else (plain_total(total) if total > 0 else 90)
    music_line = "Music: %s\n" % music if music is not None else ""
    kind_line = "Kind: %s\n" % kind if kind is not None else ""
    return "Target duration: %s s\nApproval: %s\n%s%s\n" % (target, approval, music_line, kind_line)


def plan_text(*scenes, before=None, after="", visual_map=DEFAULT_LAYOUT, music=NO_MUSIC, kind=WHOLE_REPO):
    body = "## Storyboard\n\n" + "\n".join(scenes) + after
    if before is None:
        before = "# Tour plan\n\n" + plan_header(sum_durations(body), music=music, kind=kind) + "Intro text.\n\n"
    return add_narration_section(before + body, visual_map=visual_map)


class PlanModeTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.write("src/other.py", ADD_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def test_valid_plan_passes(self):
        text = plan_text(scene("s1-hook", "src/app.py:1-5"),
                         scene("s2-what", "src/app.py:6-8, src/other.py:1-2"))
        result = self.check_plan(text)
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 3 refs checked in tour-plan.md (2 scenes, 12 s estimated, codemap not found, grounding not checked, part coverage not checked)")

    def test_single_line_form_path_colon_n(self):
        self.assert_ok(self.check_plan(plan_text(scene("s1", "src/app.py:7"))))

    def test_single_line_form_out_of_range_fails(self):
        self.assert_fails(self.check_plan(plan_text(scene("s1", "src/app.py:11"))), "scene s1", "10 lines")

    def test_star_bullets_and_case_insensitive_key(self):
        text = plan_text(scene("s1", "src/app.py:1-2", marker="*", key="Refs"))
        self.assert_ok(self.check_plan(text))
        text = plan_text(scene("s1", "src/app.py:1-2", key="REFS"))
        self.assert_ok(self.check_plan(text))

    def test_where_is_scene_and_id(self):
        text = plan_text(scene("s1-hook", "src/app.py:1-2"), scene("s2-what", "src/app.py:1-99"))
        out = self.assert_fails(self.check_plan(text))
        self.assertEqual([l.split(":")[0] for l in self.fail_lines(out)], ["FAIL scene s2-what"])

    def test_scene_without_a_refs_line_fails(self):
        text = plan_text(scene("s1", "src/app.py:1-2"), scene("s2-what"))
        out = self.assert_fails(self.check_plan(text), "scene s2-what", "refs")
        self.assertNotIn("scene s1:", out)

    def test_scene_with_an_empty_refs_line_fails(self):
        self.assert_fails(self.check_plan(plan_text(scene("s1", ""))), "scene s1", "no refs")

    def test_malformed_ref_token_fails_with_the_expected_form(self):
        for token in ("src/app.py", "src/app.py:a-b", "src/app.py:1-", "src/app.py:-3", ":1-2", "src/app.py:1-2-3"):
            with self.subTest(token=token):
                out = self.assert_fails(self.check_plan(plan_text(scene("s1", token))), "scene s1", "malformed")
                self.assertIn("path:start-end", out)

    def test_one_bad_token_does_not_hide_the_good_ones(self):
        text = plan_text(scene("s1", "src/app.py:1-2, src/nope.py:1-2, src/app.py:2-99"))
        out = self.assert_fails(self.check_plan(text))
        self.assertEqual(len(self.fail_lines(out)), 2)
        self.assertEqual(out.splitlines()[-1], "FAILED: 2 problems (3 refs checked) in tour-plan.md (1 scene, 6 s estimated, codemap not found, grounding not checked, part coverage not checked)")

    def test_excluded_and_escaping_refs_fail(self):
        self.write(".env", "A=1\n")
        self.assert_fails(self.check_plan(plan_text(scene("s1", ".env:1"))), "excluded")
        self.write("outside.py", "a\nb\n", root=self.base)  # exists, but is outside the repo
        self.assert_fails(self.check_plan(plan_text(scene("s1", "../outside.py:1"))),
                          "scene s1", "outside the repo")

    def test_missing_storyboard_section_fails(self):
        self.assert_fails(self.check_plan("# Tour plan\n\n### s1\n- refs: src/app.py:1\n"), "Storyboard")

    def test_storyboard_without_scenes_fails(self):
        self.assert_fails(self.check_plan("## Storyboard\n\nNothing yet.\n"), "no scenes")

    def test_empty_plan_file_fails(self):
        self.assert_fails(self.check_plan(""), "Storyboard")

    def test_scene_block_ends_at_the_next_heading(self):
        # The refs line belongs to s2, so s1 has none and must fail.
        text = plan_text(scene("s1", None, duration="5 s"), scene("s2", "src/app.py:1", duration="5 s"))
        out = self.assert_fails(self.check_plan(text), "scene s1")
        self.assertNotIn("scene s2", out)

    def test_refs_after_the_storyboard_section_do_not_count(self):
        text = plan_text(scene("s1"), after="\n## Placeholders used\n\n- refs: src/app.py:1\n")
        self.assert_fails(self.check_plan(text), "scene s1")

    def test_level_three_headings_outside_the_storyboard_are_not_scenes(self):
        before = ("# Plan\n\nTarget duration: 6 s\nApproval: %s\nMusic: none (--no-music)\nKind: whole repo\n\n### Not a scene\n- refs: src/nope.py:1\n\n"
                  % APPROVED)
        after = "\n## Notes\n\n### Also not a scene\n- refs: src/nope.py:1\n"
        text = plan_text(scene("s1", "src/app.py:1-2"), before=before, after=after)
        self.assert_ok(self.check_plan(text))

    def test_deeper_headings_inside_a_scene_do_not_end_it(self):
        text = add_narration_section("## Storyboard\n\n### s1\n- duration: 5 s\n- narration: %s\n- motion: camera holds on the map\n#### Notes\n- refs: src/app.py:1\n" % words_for(5))
        self.assert_ok(self.check_plan(text))

    def test_other_keys_that_mention_refs_are_not_refs(self):
        text = add_narration_section("## Storyboard\n\n### s1\n- duration: 5 s\n- narration: %s\n- motion: camera holds on the map\n- on screen: see the refs: src/app.py:1\n" % words_for(5))
        self.assert_fails(self.check_plan(text), "scene s1")


# --------------------------------------------------------------------------
# Composition mode
# --------------------------------------------------------------------------

class CompositionModeTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.write("src/add.py", ADD_PY)
        self.comp = os.path.join(self.base, "composition")
        os.mkdir(self.comp)

    def html(self, rel, body):
        return self.write(rel, "<!doctype html>\n<html><body>\n%s\n</body></html>\n" % body, root=self.comp)

    def check_comp(self):
        return self.run_repo("composition", self.comp)

    def test_exact_match_passes(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b</pre>')
        result = self.check_comp()
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 1 marked element checked in composition (plan not found, snippets not cross-checked)")

    def test_zero_marked_elements_is_not_a_failure(self):
        self.html("index.html", "<p>No code here.</p>")
        result = self.check_comp()
        self.assert_ok(result)
        self.assertIn("0 marked elements", result[1])

    def test_empty_directory_is_ok(self):
        result = self.check_comp()
        self.assert_ok(result)
        self.assertIn("0 marked elements", result[1])

    def test_one_character_difference_fails(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a - b</pre>')
        out = self.assert_fails(self.check_comp())
        self.assertIn("line 2", out)
        self.assertIn("return a - b", out)  # what the element shows
        self.assertIn("return a + b", out)  # what the file has
        self.assertIn("Fix: copy lines 1-2 of src/add.py verbatim into the element", out)

    def test_difference_inside_a_line_is_not_normalised_away(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">def add(a,  b):\n    return a + b</pre>')
        self.assert_fails(self.check_comp(), "line 1")

    def test_difference_only_in_indentation_passes(self):
        body = ('<pre data-tour-ref="src/add.py:1-2">\n'
                "      def add(a, b):\n"
                "  return a + b\n"
                "    </pre>")
        self.html("index.html", body)
        self.assert_ok(self.check_comp())

    def test_trailing_whitespace_is_ignored(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">def add(a, b):   \n    return a + b\t</pre>')
        self.assert_ok(self.check_comp())

    def test_leading_and_trailing_blank_lines_are_ignored(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">\n\n def add(a, b):\n return a + b\n\n</pre>')
        self.assert_ok(self.check_comp())

    def test_first_differing_line_counts_from_the_ref_start(self):
        self.html("index.html", '<pre data-tour-ref="src/app.py:3-6">'
                  "line 3 of app\nline 4 of app\nline 5 of APP\nline 6 of app</pre>")
        out = self.assert_fails(self.check_comp())
        self.assertIn("line 3 of 3-6", out)
        self.assertIn("line 5 of APP", out)
        self.assertIn("line 5 of app", out)

    def test_element_with_fewer_lines_than_the_range_fails(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">def add(a, b):</pre>')
        self.assert_fails(self.check_comp(), "line 2")

    def test_element_with_extra_lines_fails(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b\nprint(1)</pre>')
        self.assert_fails(self.check_comp(), "line 3")

    def test_long_lines_are_truncated_in_the_message(self):
        long_line = "x" * 300
        self.write("src/long.txt", long_line + "\n")
        self.html("index.html", '<pre data-tour-ref="src/long.txt:1">%s</pre>' % ("y" * 300))
        out = self.assert_fails(self.check_comp())
        self.assertNotIn("x" * 120, out)
        self.assertNotIn("y" * 120, out)

    def test_nested_markup_and_entities_match(self):
        self.write("src/tpl.html", "<div class=\"a\">\n  if (a < b && c > d) {\n  }\n")
        body = ('<pre data-tour-ref="src/tpl.html:1-3"><code>'
                '<span class="t">&lt;div class="a"&gt;</span>\n'
                '  <b>if</b> (a &lt; b &amp;&amp; c &gt; d) {\n'
                '  }</code></pre>')
        self.html("index.html", body)
        self.assert_ok(self.check_comp())

    def test_nested_element_with_the_same_tag_name(self):
        self.write("src/nest.txt", "outer start\ninner\nouter end\n")
        body = ('<div data-tour-ref="src/nest.txt:1-3">outer start\n'
                "<div>inner</div>\nouter end</div>\n"
                "<div>trailing text outside the element</div>")
        self.html("index.html", body)
        self.assert_ok(self.check_comp())

    def test_text_after_the_element_is_not_included(self):
        body = ('<div data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b</div>'
                "<p>extra</p>")
        self.html("index.html", body)
        self.assert_ok(self.check_comp())

    def test_br_counts_as_a_newline(self):
        body = '<div data-tour-ref="src/add.py:1-2">def add(a, b):<br>    return a + b</div>'
        self.html("index.html", body)
        self.assert_ok(self.check_comp())
        body = '<div data-tour-ref="src/add.py:1-2">def add(a, b):<br/>    return a + b</div>'
        self.html("self-closed.html", body)
        self.assert_ok(self.check_comp())

    def test_void_elements_add_no_text_and_do_not_confuse_nesting(self):
        body = ('<div data-tour-ref="src/add.py:1-2"><img src="x.png">def add(a, b):\n'
                '<input type="text">    return a + b<hr></div><p>after</p>')
        self.html("index.html", body)
        self.assert_ok(self.check_comp())

    def test_html_comments_are_not_text(self):
        body = '<div data-tour-ref="src/add.py:1-2">def add(a, b):<!-- note -->\n    return a + b</div>'
        self.html("index.html", body)
        self.assert_ok(self.check_comp())

    def test_path_colon_n_form(self):
        self.html("index.html", '<code data-tour-ref="src/app.py:4">line 4 of app</code>')
        self.assert_ok(self.check_comp())

    def test_bad_range_fails_with_the_shared_validator(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-9">x</pre>')
        self.assert_fails(self.check_comp(), "2 lines")

    def test_missing_excluded_and_malformed_refs_fail(self):
        self.write(".env", "A=1\n")
        cases = {
            "src/nope.py:1-2": "does not exist",
            ".env:1": "excluded",
            "src/add.py": "malformed",
            "src/add.py:x-y": "malformed",
        }
        for ref_text, needle in cases.items():
            with self.subTest(ref=ref_text):
                self.html("index.html", '<pre data-tour-ref="%s">x</pre>' % ref_text)
                self.assert_fails(self.check_comp(), needle)

    def test_where_is_html_path_and_start_tag_line(self):
        body = ("<p>intro</p>\n\n"
                '<pre data-tour-ref="src/add.py:1-2">wrong\ntext</pre>')
        self.html("scenes/one.html", body)
        out = self.assert_fails(self.check_comp())
        # The doctype/html/body lines put the element on line 5 of the file.
        self.assertEqual([l.split(":")[0] + ":" + l.split(":")[1] for l in self.fail_lines(out)],
                         ["FAIL scenes/one.html:5"])

    def test_every_marked_element_in_every_file_is_checked(self):
        self.html("a.html", '<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b</pre>'
                            '<pre data-tour-ref="src/app.py:1">line 1 of app</pre>')
        self.html("sub/b.html", '<pre data-tour-ref="src/app.py:2">wrong</pre>')
        self.html("sub/deeper/c.html", '<pre data-tour-ref="src/app.py:3">line 3 of app</pre>')
        out = self.assert_fails(self.check_comp())
        self.assertEqual(len(self.fail_lines(out)), 1)
        self.assertIn("sub/b.html", out)
        self.assertEqual(out.splitlines()[-1], "FAILED: 1 problem (4 marked elements checked) in composition (plan not found, snippets not cross-checked)")

    def test_node_modules_and_dot_directories_are_skipped(self):
        bad = '<pre data-tour-ref="src/add.py:1-2">wrong</pre>'
        self.html("node_modules/pkg/index.html", bad)
        self.html(".cache/page.html", bad)
        self.html("a/.hidden/page.html", bad)
        self.html("index.html", "<p>fine</p>")
        result = self.check_comp()
        self.assert_ok(result)
        self.assertIn("0 marked elements", result[1])

    def test_only_html_files_are_scanned(self):
        self.write("notes.txt", '<pre data-tour-ref="src/add.py:1-2">wrong</pre>', root=self.comp)
        self.write("page.htm", '<pre data-tour-ref="src/add.py:1-2">wrong</pre>', root=self.comp)
        self.assert_ok(self.check_comp())

    def test_unclosed_marked_element_is_still_checked(self):
        self.html("index.html", '<p data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b')
        self.assert_ok(self.check_comp())

    def test_repo_defaults_to_current_directory_in_composition_mode(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b</pre>')
        code, out, err = self.run_tool("composition", self.comp, cwd=self.repo)
        self.assertEqual(code, 0, out + err)


# --------------------------------------------------------------------------
# Fix round 1
# --------------------------------------------------------------------------

BOM = b"\xef\xbb\xbf"


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


class ValidatorRound1Tests(CodemapTestCase):
    def test_service_account_json_with_a_bom_is_excluded(self):
        body = json.dumps({"type": "service_account", "project_id": "p"}, indent=1)
        write_bytes(os.path.join(self.repo, "config", "gcp.json"), BOM + body.encode("utf-8"))
        self.assert_fails(self.check_module_ref("config/gcp.json", 1, 1), "excluded")

    def test_deeply_nested_json_file_does_not_crash_the_sniff(self):
        self.write("data/deep.json", "[" * 100000 + "]" * 100000 + "\n")
        self.assert_ok(self.check_module_ref("data/deep.json", 1, 1))

    def test_unreadable_file_is_a_failure_with_a_fix(self):
        path = self.write("src/locked.py", "a\nb\n")
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o644)
        try:
            open(path).close()
            self.skipTest("file is still readable (running as root?)")
        except OSError:
            pass
        out = self.assert_fails(self.check_module_ref("src/locked.py", 1, 1), "cannot read")
        for line in self.fail_lines(out):
            self.assertRegex(line, FAIL_LINE)

    def test_trailing_slash_or_backslash_on_a_file_ref_fails(self):
        for bad in ("src/app.py/", "src/app.py\\"):
            with self.subTest(ref=bad):
                self.assert_fails(self.check_module_ref(bad, 1, 2), "trailing")

    def test_build_like_names_are_excluded_only_as_directories(self):
        for rel in ("scripts/build", "scripts/out", "bin/venv", "bin/coverage", "bin/target", "bin/dist"):
            with self.subTest(allowed=rel):
                self.write(rel, "x\ny\n")
                self.assert_ok(self.check_module_ref(rel, 1, 1))
        for rel in ("build/x.js", "src/coverage/x.py", "a/out/b.txt", "secrets/k.txt"):
            with self.subTest(excluded=rel):
                self.write(rel, "x\ny\n")
                self.assert_fails(self.check_module_ref(rel, 1, 1), "excluded")

    def test_credentials_json_and_client_secret_json_are_excluded(self):
        for rel in ("credentials.json", "config/Credentials.JSON",
                    "client_secret.json",
                    "client_secret_123-abc.apps.googleusercontent.com.json",
                    "auth/Client_Secret_prod.json"):
            with self.subTest(rel=rel):
                self.write(rel, "{}\n")
                self.assert_fails(self.check_module_ref(rel, 1, 1), "excluded")

    def test_credentials_lookalikes_are_not_excluded(self):
        for rel in ("src/credentials_helper.py", "src/client_secrets.py", "docs/secrets-policy.md"):
            with self.subTest(rel=rel):
                self.write(rel, "x\ny\n")
                self.assert_ok(self.check_module_ref(rel, 1, 1))

    def test_repo_root_slash_works(self):
        inner = (self.repo + "/src/app.py").lstrip("/")
        text = json.dumps(make_codemap()).replace('"src/app.py"', json.dumps(inner))
        path = self.write("codemap.json", text, root=self.base)
        self.assert_ok(self.run_tool("codemap", path, "--repo", "/"))

    def test_source_file_with_a_bom_counts_lines_normally(self):
        write_bytes(os.path.join(self.repo, "src", "bom.py"), BOM + b"one\ntwo\n")
        self.assert_ok(self.check_module_ref("src/bom.py", 1, 2))
        self.assert_fails(self.check_module_ref("src/bom.py", 1, 3), "2 lines")


class CodemapRound1Tests(CodemapTestCase):
    def test_empty_modules_fails(self):
        data = make_codemap()
        data["modules"] = []
        data["trace"]["steps"] = []
        out = self.assert_fails(self.check_codemap(data), "modules", "empty")
        self.assertIn("trace.steps", out)

    def test_trace_without_steps_fails(self):
        data = make_codemap()
        del data["trace"]["steps"]
        self.assert_fails(self.check_codemap(data), "trace", "steps")

    def test_trace_with_empty_steps_fails(self):
        data = make_codemap()
        data["trace"]["steps"] = []
        self.assert_fails(self.check_codemap(data), "trace.steps", "empty")

    def test_duplicate_module_ids_fail(self):
        data = make_codemap()
        data["modules"][1]["id"] = "api"
        data["trace"]["steps"][1]["module"] = "api"
        out = self.assert_fails(self.check_codemap(data), "modules[1]", "duplicate", "'api'")
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_summary_counts_problems_not_refs(self):
        out = self.assert_fails(self.check_codemap({}))  # nine required keys are missing
        self.assertEqual(out.splitlines()[-1], "FAILED: 9 problems (0 refs checked) in codemap.json")

    def test_deeply_nested_json_is_a_failure_with_the_usual_output(self):
        path = self.write("codemap.json", "[" * 100000 + "]" * 100000, root=self.base)
        out = self.assert_fails(self.run_repo("codemap", path))
        self.assertRegex(out.splitlines()[0], FAIL_LINE)

    def test_codemap_with_a_bom_parses(self):
        path = os.path.join(self.base, "codemap.json")
        write_bytes(path, BOM + json.dumps(make_codemap()).encode("utf-8"))
        self.assert_ok(self.run_repo("codemap", path))


class PlanRound1Tests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def test_duplicate_scene_ids_fail(self):
        text = plan_text(scene("s1", "src/app.py:1"), scene("s1", "src/app.py:2"))
        out = self.assert_fails(self.check_plan(text), "scene s1", "duplicate")
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_refs_line_inside_a_fenced_block_is_ignored(self):
        text = add_narration_section("## Storyboard\n\n### s1\n- duration: 5 s\n- narration: %s\n- motion: camera holds on the map\n```\n- refs: src/app.py:1\n```\n" % words_for(5))
        self.assert_fails(self.check_plan(text), "scene s1", "no 'refs:' line")

    def test_fence_closes_only_with_the_same_marker(self):
        text = add_narration_section("## Storyboard\n\n### s1\n- duration: 5 s\n- narration: %s\n- motion: camera holds on the map\n~~~\n```\n- refs: src/app.py:1\n```\n~~~\n" % words_for(5))
        self.assert_fails(self.check_plan(text), "scene s1", "no 'refs:' line")

    def test_refs_after_a_closed_fence_still_count(self):
        text = add_narration_section("## Storyboard\n\n### s1\n- duration: 5 s\n- narration: %s\n- motion: camera holds on the map\n```\ncode\n```\n- refs: src/app.py:1\n" % words_for(5))
        self.assert_ok(self.check_plan(text))

    def test_plan_with_a_bom_is_read(self):
        path = os.path.join(self.base, "tour-plan.md")
        write_bytes(path, BOM + plan_text(scene("s1", "src/app.py:1")).encode("utf-8"))
        self.assert_ok(self.run_repo("plan", path))


class CompositionRound1Tests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.write("src/add.py", ADD_PY)
        self.comp = os.path.join(self.base, "composition")
        os.mkdir(self.comp)

    def html(self, rel, body):
        return self.write(rel, "<!doctype html>\n<html><body>\n%s\n</body></html>\n" % body, root=self.comp)

    def check_comp(self):
        return self.run_repo("composition", self.comp)

    ADD = '<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b%s</pre>'

    def test_data_tour_ref_inside_a_script_fails(self):
        self.html("index.html", "<script>\nel.innerHTML = '<pre data-tour-ref=\"src/add.py:1-2\">x</pre>';\n</script>")
        out = self.assert_fails(self.check_comp(), "script", "static HTML")
        self.assertEqual(self.fail_lines(out)[0].split(":")[0], "FAIL index.html")
        self.assertIn("index.html:4", out)  # the attribute is on line 4 of the file

    def test_mention_of_the_attribute_outside_scripts_is_not_a_failure(self):
        self.html("index.html", "<p>Mark code with data-tour-ref and &lt;pre data-tour-ref=x&gt;.</p>" + self.ADD % "")
        self.assert_ok(self.check_comp())

    def test_script_without_the_attribute_is_fine(self):
        self.html("index.html", "<script>var x = '<pre>';</script>" + self.ADD % "")
        self.assert_ok(self.check_comp())

    def test_text_inside_style_or_script_children_is_not_element_text(self):
        self.html("a.html", self.ADD % "<style>.x { color: red }</style><script>var y = 1;</script>")
        self.assert_ok(self.check_comp())

    def test_code_hidden_in_a_style_child_does_not_count(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2"><style>def add(a, b):\n    return a + b</style></pre>')
        self.assert_fails(self.check_comp(), "line 1")

    def test_marked_script_or_style_element_fails(self):
        for tag in ("script", "style"):
            with self.subTest(tag=tag):
                self.html("index.html", '<%s data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b</%s>' % (tag, tag))
                self.assert_fails(self.check_comp(), tag)

    def test_self_closing_syntax_on_a_non_void_tag_opens_it(self):
        body = ('<div data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b<div/></div>\n'
                "EXTRA SHOWN</div>")
        self.html("index.html", body)
        self.assert_fails(self.check_comp(), "EXTRA SHOWN")

    def test_self_closing_void_tags_stay_empty(self):
        self.html("index.html", self.ADD % '<img src="x.png"/><hr/>')
        self.assert_ok(self.check_comp())

    def test_end_br_tag_is_a_newline(self):
        self.html("index.html", '<div data-tour-ref="src/add.py:1-2">def add(a, b):</br>    return a + b</div>')
        self.assert_ok(self.check_comp())

    def test_html_file_with_a_bom_is_read(self):
        write_bytes(os.path.join(self.comp, "index.html"),
                    BOM + ('<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b</pre>').encode("utf-8"))
        self.assert_ok(self.check_comp())

    def test_source_file_with_a_bom_matches_its_element(self):
        write_bytes(os.path.join(self.repo, "src", "bom.py"), BOM + ADD_PY.encode("utf-8"))
        self.html("index.html", '<pre data-tour-ref="src/bom.py:1-2">def add(a, b):\n    return a + b</pre>')
        self.assert_ok(self.check_comp())

    def test_unreadable_ref_file_is_a_failure(self):
        path = self.write("src/locked.py", "a\nb\n")
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o644)
        try:
            open(path).close()
            self.skipTest("file is still readable (running as root?)")
        except OSError:
            pass
        self.html("index.html", '<pre data-tour-ref="src/locked.py:1">a</pre>')
        self.assert_fails(self.check_comp(), "cannot read")

    def test_summary_format_for_composition(self):
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">wrong</pre>')
        out = self.assert_fails(self.check_comp())
        self.assertEqual(out.splitlines()[-1], "FAILED: 1 problem (1 marked element checked) in composition (plan not found, snippets not cross-checked)")


# --------------------------------------------------------------------------
# Fix round 2
# --------------------------------------------------------------------------

class Round2Tests(CodemapTestCase):
    def test_files_named_credentials_or_secrets_are_excluded(self):
        for rel in (".aws/credentials", "config/credentials", "config/secrets", "sub/.git"):
            with self.subTest(rel=rel):
                self.write(rel, "aws_secret_access_key=abc\nx\n")
                self.assert_fails(self.check_module_ref(rel, 1, 1), "excluded")

    def test_build_names_are_still_allowed_as_file_names(self):
        for rel in ("scripts/build", "scripts/dist", "bin/node_modules"):
            with self.subTest(rel=rel):
                self.write(rel, "x\ny\n")
                self.assert_ok(self.check_module_ref(rel, 1, 1))

    def test_summary_grammar_for_one_ref(self):
        data = {"modules": [{"id": "a", "refs": [ref("src/app.py", 1, 2)]}]}
        out = self.assert_fails(self.check_codemap(data))
        self.assertRegex(out.splitlines()[-1], r"^FAILED: \d+ problems \(1 ref checked\) in codemap.json$")


class PlanRound2Tests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def test_plan_ok_with_one_ref_uses_singular(self):
        result = self.check_plan(plan_text(scene("s1", "src/app.py:1")))
        self.assertEqual(result[1].strip(), "OK: 1 ref checked in tour-plan.md (1 scene, 6 s estimated, codemap not found, grounding not checked, part coverage not checked)")

    def test_unclosed_fence_fails_and_names_its_line(self):
        text = plan_text(scene("s1", "src/app.py:1")) + "\nNotes\n```\ncode that never ends\n"
        opened = text.splitlines().index("```") + 1
        out = self.assert_fails(self.check_plan(text), "never closed", "line %d" % opened, "closing")
        self.assertEqual(len(self.fail_lines(out)), 1)
        self.assertRegex(self.fail_lines(out)[0], FAIL_LINE)

    def test_closed_fences_are_fine(self):
        text = plan_text(scene("s1", "src/app.py:1")) + "\n```\ncode\n```\n~~~~\nmore\n~~~~\n"
        self.assert_ok(self.check_plan(text))


class CompositionRound2Tests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/add.py", ADD_PY)
        self.comp = os.path.join(self.base, "composition")
        os.mkdir(self.comp)

    def test_script_mentions_are_found_case_insensitively_and_in_dataset_form(self):
        for text in ("el.setAttribute('DATA-TOUR-REF', 'x');",
                     "pre.dataset.tourRef = 'src/add.py:1-2';",
                     "pre.dataset.tourref = 'x';",
                     "q('[Data-Tour-Ref]');"):
            with self.subTest(text=text):
                self.write("index.html", "<p>hi</p>\n<script>\n%s\n</script>\n" % text, root=self.comp)
                self.assert_fails(self.run_repo("composition", self.comp), "script", "static HTML", "index.html:3")

    def test_script_without_any_such_text_is_fine(self):
        self.write("index.html", "<script>var tour = 1; var ref = 2;</script>", root=self.comp)
        self.assert_ok(self.run_repo("composition", self.comp))


# --------------------------------------------------------------------------
# Follow-on: the nine answers
# --------------------------------------------------------------------------

class NineAnswersTests(CodemapTestCase):
    def test_summary_and_audience_must_be_non_empty_strings(self):
        for key, hint in (("summary", "what this project"), ("audience", "who uses")):
            for bad in ("", "   ", 5, None, ["x"]):
                data = make_codemap()
                data[key] = bad
                with self.subTest(key=key, bad=bad):
                    out = self.assert_fails(self.check_codemap(data), "'%s'" % key, "`%s`" % key)
                    self.assertIn(hint, out)

    def test_missing_audience_fix_names_the_question(self):
        data = make_codemap()
        del data["audience"]
        out = self.assert_fails(self.check_codemap(data), "missing required key 'audience'")
        self.assertIn("add `audience`: who uses this project and when", out)

    def test_how_to_run_must_be_an_object_with_a_command_and_a_ref(self):
        cases = {
            "missing": None,
            "not an object": "npm start",
            "empty command": {"command": "", "refs": [ref("src/app.py", 1, 1)]},
            "command not a string": {"command": 3, "refs": [ref("src/app.py", 1, 1)]},
            "no command": {"refs": [ref("src/app.py", 1, 1)]},
            "no refs": {"command": "npm start", "refs": []},
            "refs absent": {"command": "npm start"},
        }
        for label, value in cases.items():
            data = make_codemap()
            if value is None:
                del data["how_to_run"]
            else:
                data["how_to_run"] = value
            with self.subTest(case=label):
                self.assert_fails(self.check_codemap(data), "how_to_run")

    def test_trace_title_and_why_must_be_non_empty_strings(self):
        for key in ("title", "why"):
            for bad in ("missing", "", 7):
                data = make_codemap()
                if bad == "missing":
                    del data["trace"][key]
                else:
                    data["trace"][key] = bad
                with self.subTest(key=key, bad=bad):
                    out = self.assert_fails(self.check_codemap(data), "trace.%s" % key, "`trace.%s`" % key)

    def test_lists_must_be_present_and_may_be_empty(self):
        for key in ("data_model", "surprises", "skipped"):
            data = make_codemap()
            data[key] = []
            with self.subTest(key=key, case="empty ok"):
                self.assert_ok(self.check_codemap(data))
            data[key] = "none"
            with self.subTest(key=key, case="wrong type"):
                self.assert_fails(self.check_codemap(data), key, "list")

    def test_start_here_must_not_be_empty(self):
        data = make_codemap()
        data["start_here"] = []
        out = self.assert_fails(self.check_codemap(data), "start_here", "empty")
        self.assertIn("`start_here`", out)

    def test_module_count_must_be_four_to_eight(self):
        for count, ok in ((3, False), (4, True), (8, True), (9, False)):
            data = make_codemap()
            base = data["modules"]
            data["modules"] = [dict(base[i % 4], id="m%d" % i) for i in range(count)]
            data["trace"]["steps"] = [dict(step, module="m0") for step in data["trace"]["steps"]]
            with self.subTest(count=count):
                result = self.check_codemap(data)
                if ok:
                    self.assert_ok(result)
                else:
                    out = self.assert_fails(result, "modules", "%d" % count, "4 to 8")
                    self.assertEqual(len(self.fail_lines(out)), 1)

    def test_refs_anywhere_in_the_codemap_are_validated_with_json_paths(self):
        data = make_codemap()
        data["how_to_run"]["refs"] = [ref("src/app.py", 1, 1), ref("src/app.py", 1, 99)]
        data["surprises"] = [
            {"what": "ok", "refs": [ref("src/app.py", 1, 1)]},
            {"what": "bad", "refs": [ref("src/gone.py", 1, 1)]},
        ]
        data["extra"] = {"deep": [{"refs": [ref("src/app.py", 0, 1)]}]}
        out = self.assert_fails(self.check_codemap(data))
        wheres = [line.split(":")[0] for line in self.fail_lines(out)]
        self.assertEqual(sorted(wheres), sorted([
            "FAIL how_to_run.refs[1]", "FAIL surprises[1].refs[0]", "FAIL extra.deep[0].refs[0]"]))

    def test_refs_are_not_double_counted(self):
        data = make_codemap()
        data["surprises"][0]["refs"] = [ref("src/gone.py", 1, 1)]
        data["modules"][0]["refs"] = [ref("src/gone.py", 1, 1)]
        out = self.assert_fails(self.check_codemap(data))
        self.assertEqual(len(self.fail_lines(out)), 2)
        self.assertEqual(out.splitlines()[-1], "FAILED: 2 problems (11 refs checked) in codemap.json")

    def test_every_item_in_any_refs_list_must_be_a_ref_object(self):
        data = make_codemap()
        data["notes"] = [{"refs": [{"x": 1}, "text", 3]}]
        out = self.assert_fails(self.check_codemap(data))
        self.assertEqual([l.split(":")[0] for l in self.fail_lines(out)],
                         ["FAIL notes[0].refs[0]", "FAIL notes[0].refs[1]", "FAIL notes[0].refs[2]"])

    def test_walk_handles_deep_nesting(self):
        data = make_codemap()
        deep = {"refs": [ref("src/gone.py", 1, 1)]}
        for _ in range(300):
            deep = {"child": deep}
        data["extra"] = deep
        self.assert_fails(self.check_codemap(data), "src/gone.py")

    def test_secrets_and_credentials_stems_are_excluded(self):
        for rel in ("secrets.yaml", "config/secrets.json", ".secrets", "Secrets.YML",
                    "credentials.yml", "config/credentials.yaml", "docs/credentials.md",
                    ".credentials", "secrets.d.conf"):
            with self.subTest(rel=rel):
                self.write(rel, "x\ny\n")
                self.assert_fails(self.check_module_ref(rel, 1, 1), "excluded")

    def test_names_that_only_start_with_those_words_are_not_excluded(self):
        for rel in ("src/secretsmanager.py", "docs/secrets-policy.md", "src/credentials_helper.py",
                    "src/my.secrets.py"):
            with self.subTest(rel=rel):
                self.write(rel, "x\ny\n")
                self.assert_ok(self.check_module_ref(rel, 1, 1))


# --------------------------------------------------------------------------
# Follow-on: plan durations
# --------------------------------------------------------------------------

class PlanDurationTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def test_accepted_duration_forms(self):
        for value in ("6.5 s", "6.5s", "6.5", "6", "12 s", "0.5 s", "10 S", "  7  s  "):
            with self.subTest(value=value):
                self.assert_ok(self.check_plan(plan_text(scene("s1", "src/app.py:1", duration=value))))

    def test_missing_duration_fails_with_the_estimate_formula(self):
        out = self.assert_fails(self.check_plan(plan_text(scene("s1", "src/app.py:1", duration=None))),
                                "scene s1", "duration")
        self.assertIn("add `- duration: <seconds> s` estimated as words / 2.9 + 0.8", out)
        self.assertRegex(self.fail_lines(out)[0], FAIL_LINE)

    def test_unparseable_or_non_positive_durations_fail(self):
        for value in ("", "soon", "0", "0 s", "0.0s", "-3 s", "1e3 s", "6.5.1 s", "~6 s",
                      "6-8 s", "6 seconds", "s", ".5 s", "6 ms"):
            with self.subTest(value=value):
                out = self.assert_fails(
                    self.check_plan(plan_text(scene("s1", "src/app.py:1", duration=value))),
                    "scene s1", "duration")
                self.assertEqual(len(self.fail_lines(out)), 1)

    def test_duration_key_is_case_insensitive_and_star_bullets_work(self):
        text = add_narration_section("## Storyboard\n\n### s1\n* Duration: 4 s\n* Narration: %s\n* Motion: camera holds on the map\n* Refs: src/app.py:1\n" % words_for(4))
        self.assert_ok(self.check_plan(text))

    def test_duration_inside_a_fence_does_not_count(self):
        text = add_narration_section("## Storyboard\n\n### s1\n- narration: %s\n- motion: camera holds on the map\n```\n- duration: 4 s\n```\n- refs: src/app.py:1\n" % words_for(4))
        self.assert_fails(self.check_plan(text), "scene s1", "duration")

    def test_scene_missing_both_reports_both(self):
        text = add_narration_section("## Storyboard\n\n### s1\n- narration: hi\n- motion: camera holds on the map\n")
        out = self.assert_fails(self.check_plan(text))
        self.assertEqual(len(self.fail_lines(out)), 2)

    def test_summary_reports_scenes_and_total_seconds(self):
        text = plan_text(scene("s1", "src/app.py:1-2, src/app.py:3", duration="40.25 s"),
                         scene("s2", "src/app.py:4", duration="48.25s"))
        result = self.check_plan(text)
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 3 refs checked in tour-plan.md (2 scenes, 88.5 s estimated, codemap not found, grounding not checked, part coverage not checked)")

    def test_total_has_at_most_one_decimal_and_no_trailing_zero(self):
        text = plan_text(scene("s1", "src/app.py:1", duration="6.5"),
                         scene("s2", "src/app.py:1", duration="2.04"))
        self.assertEqual(self.check_plan(text)[1].strip(),
                         "OK: 2 refs checked in tour-plan.md (2 scenes, 8.5 s estimated, codemap not found, grounding not checked, part coverage not checked)")
        text = plan_text(scene("s1", "src/app.py:1", duration="7.5"),
                         scene("s2", "src/app.py:1", duration="7.5"))
        self.assertIn("(2 scenes, 15 s estimated, codemap not found, grounding not checked, part coverage not checked)", self.check_plan(text)[1])

    def test_summary_uses_singular_scene(self):
        result = self.check_plan(plan_text(scene("s1", "src/app.py:1", duration="3 s")))
        self.assertIn("(1 scene, 3 s estimated, codemap not found, grounding not checked, part coverage not checked)", result[1])

    def test_failed_summary_also_reports_scenes_and_seconds(self):
        text = plan_text(scene("s1", "src/app.py:1", duration="10 s"),
                         scene("s2", "src/app.py:99", duration="5.5 s"),
                         scene("s3", "src/app.py:1", duration="oops"))
        out = self.assert_fails(self.check_plan(text))
        self.assertEqual(out.splitlines()[-1],
                         "FAILED: 2 problems (3 refs checked) in tour-plan.md (3 scenes, 15.5 s estimated, codemap not found, grounding not checked, part coverage not checked)")

    def test_summary_without_a_storyboard_still_has_the_suffix(self):
        out = self.assert_fails(self.check_plan("# nothing\n"))
        self.assertEqual(out.splitlines()[-1],
                         "FAILED: 1 problem (0 refs checked) in tour-plan.md (0 scenes, 0 s estimated, codemap not found, grounding not checked, part coverage not checked)")

    def test_fix_text_is_ascii(self):
        out = self.assert_fails(self.check_plan(plan_text(scene("s1", "src/app.py:1", duration=None))))
        out.encode("ascii")  # raises if any non-ASCII character slipped in

    def test_non_ascii_snippet_never_crashes_on_an_ascii_console(self):
        self.write("src/uni.py", "caf\u00e9 = '\u00f7'\n")
        comp = os.path.join(self.base, "composition")
        os.mkdir(comp)
        self.write("index.html", '<pre data-tour-ref="src/uni.py:1">caf\u00e9 = wrong</pre>', root=comp)
        env = dict(os.environ, PYTHONIOENCODING="ascii", LC_ALL="C", LANG="C")
        env.pop("PYTHONUTF8", None)
        proc = subprocess.run([sys.executable, SCRIPT, "composition", comp, "--repo", self.repo],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)
        self.assertTrue(proc.stdout.splitlines()[-1].startswith(b"FAILED:"))

    def test_codemap_summary_has_no_suffix_and_composition_notes_the_missing_plan(self):
        self.write("src/app.py", APP_PY)
        path = self.write_json("codemap.json", make_codemap(), root=self.base)
        self.assertEqual(self.run_repo("codemap", path)[1].strip(), "OK: 11 refs checked in codemap.json")
        comp = os.path.join(self.base, "composition")
        os.mkdir(comp)
        self.assertEqual(self.run_repo("composition", comp)[1].strip(),
                         "OK: 0 marked elements checked in composition (plan not found, snippets not cross-checked)")


# --------------------------------------------------------------------------
# Follow-on: narration checks
# --------------------------------------------------------------------------

TEMPLATE_FOOTER = "\n## Placeholders used\n\nNone\n\n## Left out\n\n- infra/: not on the trace\n"


def template_header(total, target=None, approval=APPROVED, omit=()):
    lines = ["# Tour plan: Demo", "",
             "Target duration: %s s" % (target if target is not None else (plain_total(total) if total > 0 else 90)),
             "Format: landscape (1920x1080)", "Voice: af_heart", "Music: %s" % NO_MUSIC, "Kind: whole repo", "Focus: whole repo",
             "Approval: %s" % approval, ""]
    lines = [l for l in lines if not any(l.startswith(key + ":") for key in omit)]
    return "\n".join(lines) + "\n"


def template_plan(scenes, narration_lines=None, on_screen=None, visual_map=DEFAULT_LAYOUT, **header_options):
    """A plan in the exact shape of the step-2 template.

    scenes: list of (id, duration, narration, refs). narration_lines overrides the
    Narration section lines (list of 'id: text' strings). on_screen maps scene id to the text of
    its '- on screen:' bullet. visual_map is the '## Visual map' body (None: no section).
    header_options go to template_header.
    """
    on_screen = on_screen or {}
    if narration_lines is None:
        narration_lines = ["%s: %s" % (sid, said) for sid, _, said, _ in scenes]
    total = sum(float(re.match(r"\s*(\d+(?:\.\d+)?)", d).group(1)) for _, d, _, _ in scenes
                if re.match(r"\s*\d", d))
    out = template_header(total, **header_options)
    if visual_map is not None:
        out += "\n## Visual map\n\n" + visual_map + "\n"
    out += "\n## Narration\n\n" + "\n\n".join(narration_lines) + "\n\n## Storyboard\n"
    for sid, duration, said, refs in scenes:
        out += ("\n### %s\n- duration: %s\n- narration: %s\n- on screen: %s\n- motion: %s\n- refs: %s\n"
                % (sid, duration, said, on_screen.get(sid, "Something appears."), MOTION, refs))
    return out + TEMPLATE_FOOTER


WORDS19 = ("You just cloned this repo and wonder where an order actually goes from the "
           "front door to the shelf")
assert len(WORDS19.split()) == 19


class NarrationTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def two_scenes(self):
        return [("s1-hook", "7.5 s", WORDS19, "src/app.py:1-5"),
                ("s2-what", "7 s", WORDS19, "src/app.py:6-8")]

    def test_plan_in_the_exact_template_shape_passes(self):
        result = self.check_plan(template_plan(self.two_scenes()))
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 2 refs checked in tour-plan.md (2 scenes, 14.5 s estimated, codemap not found, grounding not checked, part coverage not checked)")

    def test_duration_within_half_a_second_of_the_estimate_passes(self):
        for duration in ("7 s", "7.5 s", "8 s", "7.25", "7.9s"):
            with self.subTest(duration=duration):
                self.assert_ok(self.check_plan(template_plan([("s1", duration, WORDS19, "src/app.py:1")])))

    def test_duration_further_than_half_a_second_from_the_estimate_fails(self):
        for duration in ("6.9 s", "8.6 s", "12 s", "3"):
            with self.subTest(duration=duration):
                out = self.assert_fails(
                    self.check_plan(template_plan([("s1", duration, WORDS19, "src/app.py:1")])), "scene s1")
                self.assertEqual(len(self.fail_lines(out)), 1)
                self.assertIn("19 words", out)
                self.assertIn("duration: 7.5 s", out)

    def test_exact_duration_message_format(self):
        out = self.assert_fails(self.check_plan(template_plan([("s1", "12 s", WORDS19, "src/app.py:1")])))
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL scene s1: declared duration 12 s differs from the estimate for this narration "
            "(19 words, about 7.5 s) by more than 0.5 s | Fix: set '- duration: 7.5 s' "
            "(words / 2.9 + 0.8, rounded to the nearest 0.5 s), or change the narration to fit the duration"))

    def test_estimate_rounds_to_the_nearest_half_second(self):
        ten = "one two three four five six seven eight nine ten"  # 10/2.9 + 0.8 = 4.25 -> 4
        self.assert_ok(self.check_plan(template_plan([("s1", "4 s", ten, "src/app.py:1")])))
        out = self.assert_fails(self.check_plan(template_plan([("s1", "5 s", ten, "src/app.py:1")])))
        self.assertIn("10 words", out)
        self.assertIn("duration: 4 s", out)
        twelve = ten + " eleven twelve"  # 12/2.9 + 0.8 = 4.94 -> 5
        self.assertIn("duration: 5 s", self.assert_fails(
            self.check_plan(template_plan([("s1", "9 s", twelve, "src/app.py:1")]))))

    def test_words_are_split_on_whitespace_and_quotes_are_stripped(self):
        spaced = "  ".join(WORDS19.split())
        for said in ('"%s"' % WORDS19, "'%s'" % WORDS19, "\u201c%s\u201d" % WORDS19, spaced):
            with self.subTest(said=said[:12]):
                self.assert_ok(self.check_plan(template_plan([("s1", "7.5 s", said, "src/app.py:1")])))

    def test_empty_narration_fails(self):
        text = template_plan([("s1", "7.5 s", "", "src/app.py:1")])
        out = self.assert_fails(self.check_plan(text), "scene s1", "narration is empty")
        self.assertEqual(len(self.fail_lines(out)), 1)  # no duration complaint on top
        self.assertRegex(self.fail_lines(out)[0], FAIL_LINE)

    def test_quotes_only_narration_is_empty(self):
        self.assert_fails(self.check_plan(template_plan([("s1", "7.5 s", '""', "src/app.py:1")])),
                          "narration is empty")

    def test_scene_without_a_narration_line_fails(self):
        text = ("## Narration\n\ns1:\n\n## Storyboard\n\n### s1\n- duration: 6 s\n- refs: src/app.py:1\n")
        self.assert_fails(self.check_plan(text), "scene s1", "no 'narration:' line")

    def test_missing_narration_section_fails(self):
        text = template_plan(self.two_scenes())
        text = text.replace("## Narration", "## Script")
        out = self.assert_fails(self.check_plan(text), "there is no '## Narration' section")
        self.assertIn("add a '## Narration' section before '## Storyboard'", out)
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_narration_count_mismatch_fails(self):
        scenes = self.two_scenes()
        short = ["s1-hook: %s" % WORDS19]
        out = self.assert_fails(self.check_plan(template_plan(scenes, short)),
                                "the Narration section has 1 lines but the Storyboard has 2 scenes")
        self.assertEqual(len(self.fail_lines(out)), 1)
        extra = ["s1-hook: %s" % WORDS19, "s2-what: %s" % WORDS19, "s3-more: %s" % WORDS19]
        self.assert_fails(self.check_plan(template_plan(scenes, extra)),
                          "the Narration section has 3 lines but the Storyboard has 2 scenes")

    def test_first_differing_scene_is_reported_once_with_both_versions(self):
        changed = WORDS19.replace("cloned", "clone")
        lines = ["s1-hook: %s" % WORDS19, "s2-what: %s" % changed]
        out = self.assert_fails(self.check_plan(template_plan(self.two_scenes(), lines)), "scene s2-what")
        self.assertEqual(len(self.fail_lines(out)), 1)
        self.assertIn("differs at word 3", out)
        self.assertIn("You just clone this repo", out)
        self.assertIn("You just cloned this repo", out)
        self.assertIn("Fix: make the two say exactly the same words", out)

    def test_only_the_first_differing_scene_is_reported(self):
        lines = ["s1-hook: other words", "s2-what: also other"]
        out = self.assert_fails(self.check_plan(template_plan(self.two_scenes(), lines)))
        self.assertEqual([l.split(":")[0] for l in self.fail_lines(out)], ["FAIL scene s1-hook"])

    def test_one_character_difference_fails(self):
        lines = ["s1-hook: %s" % WORDS19, "s2-what: %s" % (WORDS19[:-1] + "x")]
        self.assert_fails(self.check_plan(template_plan(self.two_scenes(), lines)), "scene s2-what")

    def test_whitespace_and_quote_differences_between_the_two_are_ignored(self):
        lines = ["s1-hook: %s" % "  ".join(WORDS19.split()), 's2-what: "%s"' % WORDS19]
        self.assert_ok(self.check_plan(template_plan(self.two_scenes(), lines)))

    def test_long_narration_is_truncated_in_the_message(self):
        long = " ".join(["word%d" % n for n in range(60)])
        scenes = [("s1", "21.5 s", long, "src/app.py:1")]
        out = self.assert_fails(self.check_plan(template_plan(scenes, ["s1: " + long.replace("word50", "WORD50")])))
        mismatch = [l for l in self.fail_lines(out) if "differs at word" in l][0]
        self.assertIn("differs at word 51", mismatch)
        self.assertNotIn("word59", mismatch)
        self.assertIn("...", mismatch)

    def test_narration_lines_out_of_scene_order_fail(self):
        lines = ["s2-what: %s" % WORDS19, "s1-hook: %s" % WORDS19]
        out = self.assert_fails(self.check_plan(template_plan(self.two_scenes(), lines)),
                                "Narration line 1 is for 's2-what' but scene 1 is 's1-hook'")
        self.assertIn("put the Narration lines in scene order", out)
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_header_lines_outside_the_narration_section_are_not_narration(self):
        # "Voice: af_heart" and friends look like 'id: text' but sit above the section.
        self.assert_ok(self.check_plan(template_plan(self.two_scenes())))

    def test_summary_counts_are_unchanged_by_the_narration_checks(self):
        out = self.assert_fails(self.check_plan(template_plan([("s1", "12 s", WORDS19, "src/app.py:1")])))
        self.assertEqual(out.splitlines()[-1],
                         "FAILED: 1 problem (1 ref checked) in tour-plan.md (1 scene, 12 s estimated, codemap not found, grounding not checked, part coverage not checked)")


# --------------------------------------------------------------------------
# Follow-on: target, approval, grounding
# --------------------------------------------------------------------------

class HeaderTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def scenes(self, n=2, duration="7.5 s"):
        """Two 7.5 s scenes: they add up to 15 s."""
        return [("s%d-x" % i, duration, WORDS19, "src/app.py:1-5") for i in range(1, n + 1)]

    def test_template_shape_with_target_and_approval_passes(self):
        self.assert_ok(self.check_plan(template_plan(self.scenes())))

    def test_target_duration_is_required(self):
        out = self.assert_fails(self.check_plan(template_plan(self.scenes(), omit=("Target duration",))),
                                "Target duration")
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL Target duration: there is no valid 'Target duration:' header line | Fix: add "
            "'Target duration: <seconds> s' to the header at the top of the plan (about 60 s by default), then re-run"))
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_target_duration_forms(self):
        for value in ("15 s", "15s", "15", "15.0 s", "15 S"):
            with self.subTest(value=value):
                text = template_plan(self.scenes()).replace("Target duration: 15 s", "Target duration: " + value)
                self.assert_ok(self.check_plan(text))

    def test_target_duration_key_is_case_insensitive(self):
        text = template_plan(self.scenes()).replace("Target duration:", "TARGET DURATION:")
        self.assert_ok(self.check_plan(text))

    def test_unparseable_target_fails(self):
        for value in ("", "soon", "0", "-5 s", "90 seconds", "1e2"):
            with self.subTest(value=value):
                text = template_plan(self.scenes()).replace("Target duration: 15 s", "Target duration: " + value)
                self.assert_fails(self.check_plan(text), "'Target duration:'")

    def test_scene_total_within_15_percent_passes(self):
        for target in (14, 15, 17):  # the scenes add up to 15 s
            with self.subTest(target=target):
                self.assert_ok(self.check_plan(template_plan(self.scenes(), target=target)))

    def test_scene_total_too_long_says_how_much_to_cut(self):
        out = self.assert_fails(self.check_plan(template_plan(self.scenes(), target=10)))
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL Target duration: the scenes add up to 15 s, outside the allowed 8.5 to 11.5 s "
            "(15% around the 10 s target) | Fix: cut about 5 s (aim for 10 s) by shortening narration or "
            "merging scenes, then recompute each scene's duration from its word count"))

    def test_scene_total_too_short_says_how_much_to_add(self):
        out = self.assert_fails(self.check_plan(template_plan(self.scenes(), target=30)))
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL Target duration: the scenes add up to 15 s, outside the allowed 25.5 to 34.5 s "
            "(15% around the 30 s target) | Fix: add about 15 s (aim for 30 s) by writing more narration or "
            "adding scenes, then recompute each scene's duration from its word count"))

    def test_limits_are_inclusive(self):
        # 15 s of scenes: a 17.6 s target allows 2.64 s of difference, 17.7 s allows 2.655 s but needs 2.7.
        self.assert_ok(self.check_plan(template_plan(self.scenes(), target=17.6)))
        self.assert_fails(self.check_plan(template_plan(self.scenes(), target=17.7)), "outside the allowed")
        self.assert_ok(self.check_plan(template_plan(self.scenes(), target=13.05)))
        self.assert_fails(self.check_plan(template_plan(self.scenes(), target=13)), "outside the allowed")

    def test_total_check_is_skipped_when_a_scene_duration_is_unusable(self):
        scenes = self.scenes() + [("s3-x", "soon", WORDS19, "src/app.py:1-5")]
        out = self.assert_fails(self.check_plan(template_plan(scenes, target=90)), "scene s3-x")
        self.assertNotIn("add up to", out)
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_total_check_is_skipped_when_the_target_is_missing(self):
        out = self.assert_fails(self.check_plan(template_plan(self.scenes(), omit=("Target duration",))))
        self.assertNotIn("add up to", out)

    def test_approved_and_skipped_forms_pass(self):
        for value in ("approved by user on 2026-12-28", "skipped (--yes)", "Approved by user on 2027-01-05"):
            with self.subTest(value=value):
                self.assert_ok(self.check_plan(template_plan(self.scenes(), approval=value)))

    def test_pending_approval_fails_with_the_expected_message(self):
        out = self.assert_fails(self.check_plan(template_plan(self.scenes(), approval="pending")))
        self.assertEqual(len(self.fail_lines(out)), 1)
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL Approval: approval pending (the 'Approval:' line says 'pending') | Fix: this is expected "
            "until the user approves the script: show the user the narration and scene list, record their "
            "answer as 'Approval: approved by user on YYYY-MM-DD' (or 'Approval: skipped (--yes)' if told not "
            "to stop), then re-run this check"))

    def test_other_approval_values_fail_too(self):
        for value in ("", "yes", "approved", "approved by user on 28-12-2026", "approved by user on 2026-13-40",
                      "skipped"):
            with self.subTest(value=value):
                self.assert_fails(self.check_plan(template_plan(self.scenes(), approval=value)), "approval pending")

    def test_missing_approval_fails(self):
        out = self.assert_fails(self.check_plan(template_plan(self.scenes(), omit=("Approval",))), "Approval")
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL Approval: there is no 'Approval:' header line | Fix: add 'Approval: pending' to the header at "
            "the top of the plan (see the plan template), then get the user's approval and record it"))

    def test_header_lines_below_the_first_section_do_not_count(self):
        text = template_plan(self.scenes(), omit=("Approval", "Target duration"))
        text += "\nApproval: approved by user on 2026-12-28\nTarget duration: 15 s\n"
        out = self.assert_fails(self.check_plan(text))
        self.assertEqual(len(self.fail_lines(out)), 2)


class GroundingTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.write("src/other.py", ADD_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def plan_with_refs(self, refs):
        return template_plan([("s1-x", "7.5 s", WORDS19, refs)], visual_map=visual_map_for(CODEMAP_MODULE_IDS))

    def test_missing_codemap_skips_grounding_and_says_so(self):
        result = self.check_plan(self.plan_with_refs("src/app.py:1-10"))
        self.assert_ok(result)
        self.assertEqual(result[1].strip(),
                         "OK: 1 ref checked in tour-plan.md (1 scene, 7.5 s estimated, "
                         "codemap not found, grounding not checked, part coverage not checked)")

    def test_codemap_beside_the_plan_removes_the_note(self):
        self.write_json("codemap.json", make_codemap(), root=self.base)
        result = self.check_plan(self.plan_with_refs("src/app.py:1-5"))
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 1 ref checked in tour-plan.md (1 scene, 7.5 s estimated)")

    def test_ranges_inside_a_codemap_ref_pass(self):
        self.write_json("codemap.json", make_codemap(), root=self.base)
        for refs in ("src/app.py:1-5", "src/app.py:2-4", "src/app.py:3", "src/app.py:9-10", "./src/app.py:6-8"):
            with self.subTest(refs=refs):
                self.assert_ok(self.check_plan(self.plan_with_refs(refs)))

    def test_range_not_inside_any_single_codemap_ref_fails(self):
        self.write_json("codemap.json", make_codemap(), root=self.base)
        out = self.assert_fails(self.check_plan(self.plan_with_refs("src/app.py:1-10")))
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL scene s1-x: ref 'src/app.py:1-10' is not inside any code map ref for src/app.py | Fix: use a "
            "range inside the code map's refs for src/app.py (1-1, 1-2, 1-5, 2-3, 3-4, 4-5, 6-8, 7-7, 9-10)"))
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_a_range_that_spans_two_codemap_refs_fails(self):
        self.write_json("codemap.json", make_codemap(), root=self.base)
        self.assert_fails(self.check_plan(self.plan_with_refs("src/app.py:5-6")), "not inside any code map ref")

    def test_file_the_codemap_never_cites_fails(self):
        self.write_json("codemap.json", make_codemap(), root=self.base)
        out = self.assert_fails(self.check_plan(self.plan_with_refs("src/other.py:1-2")))
        self.assertEqual(self.fail_lines(out)[0], (
            "FAIL scene s1-x: ref 'src/other.py:1-2' is not inside any code map ref for src/other.py | Fix: use a "
            "range inside the code map's refs for src/other.py (none: cite a file the code map has refs for, "
            "or add refs for this file to codemap.json first)"))

    def test_refs_anywhere_in_the_codemap_count(self):
        data = make_codemap()
        data["how_to_run"]["refs"] = [ref("src/other.py", 1, 2)]
        data["surprises"] = [{"what": "x", "refs": [ref("src/other.py", 2, 2)]}]
        self.write_json("codemap.json", data, root=self.base)
        for refs in ("src/other.py:1-2", "src/other.py:2"):
            with self.subTest(refs=refs):
                self.assert_ok(self.check_plan(self.plan_with_refs(refs)))

    def test_invalid_refs_are_not_reported_twice(self):
        self.write_json("codemap.json", make_codemap(), root=self.base)
        out = self.assert_fails(self.check_plan(self.plan_with_refs("src/app.py:1-99, src/nope.py:1")))
        self.assertEqual(len(self.fail_lines(out)), 2)
        self.assertNotIn("code map ref", out)

    def test_every_ref_of_every_scene_is_grounded(self):
        self.write_json("codemap.json", make_codemap(), root=self.base)
        text = template_plan([("s1", "7.5 s", WORDS19, "src/app.py:1-5, src/app.py:2-9"),
                              ("s2", "7.5 s", WORDS19, "src/app.py:1-10")],
                             visual_map=visual_map_for(CODEMAP_MODULE_IDS))
        out = self.assert_fails(self.check_plan(text))
        self.assertEqual([l.split(":")[0] for l in self.fail_lines(out)], ["FAIL scene s1", "FAIL scene s2"])

    def test_unusable_codemap_is_a_failure(self):
        self.write("codemap.json", "{not json", root=self.base)
        out = self.assert_fails(self.check_plan(self.plan_with_refs("src/app.py:1-5")), "codemap.json")
        self.assertIn("not valid JSON", out)
        self.assertIn("grounding not checked", out.splitlines()[-1])

    def test_codemap_must_sit_in_the_same_directory_as_the_plan(self):
        self.write_json("codemap.json", make_codemap(), root=self.repo)  # in the repo, not beside the plan
        self.assertIn("codemap not found", self.check_plan(self.plan_with_refs("src/app.py:1-10"))[1])


# --------------------------------------------------------------------------
# Follow-on: composition cross-check against the plan
# --------------------------------------------------------------------------

class CompositionPlanTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.write("src/add.py", ADD_PY)
        self.comp = os.path.join(self.base, "composition")
        os.mkdir(self.comp)

    def write_plan(self, on_screen, root=None):
        scenes = [("s%d-x" % (i + 1), "7.5 s", WORDS19, "src/app.py:1-5") for i in range(len(on_screen))]
        text = template_plan(scenes, on_screen={sid: said for (sid, *_), said in zip(scenes, on_screen)})
        return self.write("tour-plan.md", text, root=root or self.base)

    def html(self, rel, body):
        return self.write(rel, "<!doctype html>\n<html><body>\n%s\n</body></html>\n" % body, root=self.comp)

    def check_comp(self):
        return self.run_repo("composition", self.comp)

    ADD = '<pre data-tour-ref="src/add.py:1-2">def add(a, b):\n    return a + b</pre>'
    LINE4 = '<code data-tour-ref="src/app.py:4">line 4 of app</code>'

    def test_matching_plan_and_composition_pass_without_a_note(self):
        self.write_plan(["Code appears; snippet src/add.py:1-2", "A line; snippet src/app.py:4"])
        self.html("index.html", self.ADD + self.LINE4)
        result = self.check_comp()
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 2 marked elements checked in composition")

    def test_no_plan_in_the_parent_skips_the_check_and_says_so(self):
        self.html("index.html", self.ADD)
        result = self.check_comp()
        self.assert_ok(result)
        self.assertEqual(result[1].strip(),
                         "OK: 1 marked element checked in composition (plan not found, snippets not cross-checked)")

    def test_plan_in_the_wrong_place_is_not_used(self):
        self.write_plan(["snippet src/app.py:4"], root=self.repo)  # in the repo, not beside composition/
        self.html("index.html", self.ADD)
        self.assertIn("plan not found", self.check_comp()[1])

    def test_planned_snippet_that_is_not_on_screen_fails(self):
        self.write_plan(["Code appears; snippet src/add.py:1-2", "A line; snippet src/app.py:4"])
        self.html("index.html", self.ADD)
        out = self.assert_fails(self.check_comp())
        self.assertEqual(self.fail_lines(out), [(
            "FAIL scene s2-x: planned snippet src/app.py:4 is not on screen (no element with "
            "data-tour-ref=\"src/app.py:4\") | Fix: copy lines 4-4 of src/app.py into the scene's code element "
            "and mark it data-tour-ref=\"src/app.py:4\"")])
        self.assertEqual(out.splitlines()[-1], "FAILED: 1 problem (1 marked element checked) in composition")

    def test_marked_element_that_is_not_planned_fails(self):
        self.write_plan(["Code appears; snippet src/add.py:1-2"])
        self.html("index.html", self.ADD + self.LINE4)
        out = self.assert_fails(self.check_comp())
        self.assertEqual(self.fail_lines(out), [(
            "FAIL index.html:4: code src/app.py:4 is not in the plan | Fix: show only planned snippets; "
            "change the plan (and get approval) or remove this code")])

    def test_path_colon_n_and_range_forms_are_the_same_ref(self):
        self.write_plan(["snippet src/app.py:4", "snippet src/app.py:5-5"])
        self.html("index.html", '<code data-tour-ref="src/app.py:4-4">line 4 of app</code>'
                                '<code data-tour-ref="src/app.py:5">line 5 of app</code>')
        self.assert_ok(self.check_comp())

    def test_dot_slash_paths_are_the_same_file(self):
        self.write_plan(["snippet ./src/app.py:4"])
        self.html("index.html", self.LINE4)
        self.assert_ok(self.check_comp())

    def test_only_on_screen_bullets_define_snippets(self):
        scenes = [("s1", "7.5 s", WORDS19, "src/app.py:1-5")]
        text = template_plan(scenes, on_screen={"s1": "Nothing special"})
        text = text.replace("- refs:", "- notes: snippet src/add.py:1-2\n- refs:")
        text = text.replace(WORDS19, WORDS19, 1)
        self.write("tour-plan.md", text, root=self.base)
        self.html("index.html", "<p>no code</p>")
        self.assert_ok(self.check_comp())

    def test_prose_after_the_word_snippet_is_not_a_snippet(self):
        self.write_plan(["A snippet of the router appears, then a snippet src/add.py:1-2."])
        self.html("index.html", self.ADD)
        self.assert_ok(self.check_comp())

    def test_several_snippets_in_one_bullet_and_star_bullets(self):
        scenes = [("s1", "7.5 s", WORDS19, "src/app.py:1-5")]
        text = template_plan(scenes, on_screen={"s1": "Two panels: snippet src/add.py:1-2, snippet src/app.py:4"})
        text = text.replace("- on screen:", "* On Screen:")
        self.write("tour-plan.md", text, root=self.base)
        self.html("index.html", self.ADD)
        out = self.assert_fails(self.check_comp(), "planned snippet src/app.py:4 is not on screen")
        self.assertEqual(len(self.fail_lines(out)), 1)

    def test_snippet_shown_in_a_nested_html_file_counts(self):
        self.write_plan(["snippet src/add.py:1-2"])
        self.html("scenes/one.html", self.ADD)
        self.assert_ok(self.check_comp())

    def test_the_same_ref_in_two_scenes_needs_only_one_element(self):
        self.write_plan(["snippet src/add.py:1-2", "snippet src/add.py:1-2"])
        self.html("index.html", self.ADD)
        self.assert_ok(self.check_comp())

    def test_plan_without_snippets_and_no_marked_elements_passes(self):
        self.write_plan(["Plain words appear"])
        self.html("index.html", "<p>no code</p>")
        result = self.check_comp()
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 0 marked elements checked in composition")

    def test_plan_without_a_storyboard_is_a_failure_and_noted(self):
        self.write("tour-plan.md", "# Tour plan\n\nNothing here.\n", root=self.base)
        self.html("index.html", self.ADD)
        out = self.assert_fails(self.check_comp(), "tour-plan.md")
        self.assertRegex(self.fail_lines(out)[0], FAIL_LINE)
        self.assertIn("snippets not cross-checked", out.splitlines()[-1])

    def test_content_mismatch_is_still_reported_for_a_planned_snippet(self):
        self.write_plan(["snippet src/add.py:1-2"])
        self.html("index.html", '<pre data-tour-ref="src/add.py:1-2">wrong</pre>')
        out = self.assert_fails(self.check_comp(), "differs from the file")
        self.assertEqual(len(self.fail_lines(out)), 1)  # no extra plan complaint

    def test_malformed_ref_is_not_also_reported_as_unplanned(self):
        self.write_plan(["Plain words appear"])
        self.html("index.html", '<pre data-tour-ref="src/add.py">x</pre>')
        out = self.assert_fails(self.check_comp(), "malformed")
        self.assertEqual(len(self.fail_lines(out)), 1)


# --------------------------------------------------------------------------
# Follow-on: trace.example
# --------------------------------------------------------------------------

EXAMPLE_FIX = ("add trace.example: one real input from the repo's tests, seed data or README, "
               "with refs to where its values come from")


class TraceExampleTests(CodemapTestCase):
    def test_valid_example_passes(self):
        self.assert_ok(self.check_codemap(make_codemap()))

    def test_values_are_optional(self):
        data = make_codemap()
        del data["trace"]["example"]["values"]
        self.assert_ok(self.check_codemap(data))

    def test_missing_example_fails_with_the_fix(self):
        data = make_codemap()
        del data["trace"]["example"]
        out = self.assert_fails(self.check_codemap(data), "missing required key 'trace.example'")
        self.assertEqual(self.fail_lines(out), [
            "FAIL trace: missing required key 'trace.example' | Fix: " + EXAMPLE_FIX])

    def test_example_that_is_not_an_object_fails(self):
        for bad in ("POST /orders", ["POST /orders"], 5, None):
            data = make_codemap()
            data["trace"]["example"] = bad
            with self.subTest(bad=bad):
                out = self.assert_fails(self.check_codemap(data), "'trace.example' must be an object")
                self.assertIn("Fix: " + EXAMPLE_FIX, out)

    def test_input_must_be_a_non_empty_string(self):
        for bad in ("missing", "", "   ", 3, None, ["x"]):
            data = make_codemap()
            if bad == "missing":
                del data["trace"]["example"]["input"]
            else:
                data["trace"]["example"]["input"] = bad
            with self.subTest(bad=bad):
                out = self.assert_fails(self.check_codemap(data), "trace.example.input")
                self.assertIn("Fix: " + EXAMPLE_FIX, out)
                self.assertEqual(len(self.fail_lines(out)), 1)

    def test_example_needs_at_least_one_ref(self):
        for refs in ([], "missing"):
            data = make_codemap()
            if refs == "missing":
                del data["trace"]["example"]["refs"]
            else:
                data["trace"]["example"]["refs"] = refs
            with self.subTest(refs=refs):
                out = self.assert_fails(self.check_codemap(data), "trace.example", "no refs")
                self.assertIn("Fix: " + EXAMPLE_FIX, out)
                self.assertEqual(len(self.fail_lines(out)), 1)

    def test_example_refs_are_validated_with_json_paths(self):
        data = make_codemap()
        data["trace"]["example"]["refs"] = [ref("src/app.py", 2, 3), ref("src/app.py", 1, 99), ref("src/gone.py", 1, 1)]
        out = self.assert_fails(self.check_codemap(data))
        self.assertEqual([l.split(":")[0] for l in self.fail_lines(out)],
                         ["FAIL trace.example.refs[1]", "FAIL trace.example.refs[2]"])
        # Counted once each, not again by the generic walk.
        self.assertEqual(out.splitlines()[-1], "FAILED: 2 problems (13 refs checked) in codemap.json")

    def test_example_refs_must_be_a_list(self):
        data = make_codemap()
        data["trace"]["example"]["refs"] = "src/app.py:2-3"
        self.assert_fails(self.check_codemap(data), "trace.example", "list")

    def test_values_must_be_a_list_of_strings(self):
        for bad in ("id 1", [1, 2], ["ok", None], {"a": "b"}):
            data = make_codemap()
            data["trace"]["example"]["values"] = bad
            with self.subTest(bad=bad):
                self.assert_fails(self.check_codemap(data), "'trace.example.values' must be a list of strings")

    def test_trace_without_an_object_still_reports_only_the_trace(self):
        data = make_codemap()
        data["trace"] = None
        out = self.assert_fails(self.check_codemap(data), "'trace' must be an object")
        self.assertNotIn("example", out)


# --------------------------------------------------------------------------
# Final-review fixes
# --------------------------------------------------------------------------

BIG_PY = "".join("line %d of big\n" % n for n in range(1, 21))  # 20 lines


class PlanOnScreenTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.write("src/big.py", BIG_PY)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def plan(self, on_screen, refs):
        return template_plan([("s1-x", "7.5 s", WORDS19, refs)], on_screen={"s1-x": on_screen})

    def test_snippet_and_command_on_the_refs_line_pass(self):
        self.assert_ok(self.check_plan(self.plan(
            "code appears; snippet src/app.py:1-5, then command src/app.py:6-7", "src/app.py:1-5, src/app.py:6-7")))

    def test_snippet_missing_from_the_refs_line_fails(self):
        out = self.assert_fails(self.check_plan(self.plan("snippet src/app.py:1-5", "src/app.py:1-3")))
        self.assertEqual(self.fail_lines(out), [(
            "FAIL scene s1-x: on-screen snippet src/app.py:1-5 is not on the refs line | Fix: add src/app.py:1-5 "
            "to the scene's refs line so it is grounded and checked")])

    def test_command_missing_from_the_refs_line_fails(self):
        out = self.assert_fails(self.check_plan(self.plan("command src/app.py:6-7", "src/app.py:1-3")))
        self.assertEqual(self.fail_lines(out), [(
            "FAIL scene s1-x: on-screen command src/app.py:6-7 is not on the refs line | Fix: add src/app.py:6-7 "
            "to the scene's refs line so it is grounded and checked")])

    def test_refs_line_comparison_normalises_single_line_form_and_dot_slash(self):
        self.assert_ok(self.check_plan(self.plan("snippet src/app.py:4, command ./src/app.py:6", "src/app.py:4-4, src/app.py:6")))

    def test_a_larger_refs_range_does_not_stand_in_for_the_snippet(self):
        self.assert_fails(self.check_plan(self.plan("snippet src/app.py:2-3", "src/app.py:1-5")), "not on the refs line")

    def test_prose_after_the_words_is_not_a_ref(self):
        self.assert_ok(self.check_plan(self.plan("a command line prompt and a snippet of the router", "src/app.py:1-5")))

    def test_refs_in_other_bullets_are_not_on_screen_refs(self):
        text = self.plan("Something appears", "src/app.py:1-5").replace(
            "- refs:", "- notes: snippet src/big.py:1-20\n- refs:")
        self.assert_ok(self.check_plan(text))

    def test_snippet_of_more_than_twelve_lines_fails(self):
        out = self.assert_fails(self.check_plan(self.plan("snippet src/big.py:1-13", "src/big.py:1-13")))
        self.assertEqual(self.fail_lines(out), [(
            "FAIL scene s1-x: snippet src/big.py:1-13 is 13 lines; at most 12 | Fix: pick a sub-range of at "
            "most 12 lines inside the map ref")])

    def test_snippet_of_exactly_twelve_lines_passes(self):
        self.assert_ok(self.check_plan(self.plan("snippet src/big.py:5-16", "src/big.py:5-16")))

    def test_command_is_not_limited_to_twelve_lines(self):
        self.assert_ok(self.check_plan(self.plan("command src/big.py:1-20", "src/big.py:1-20")))

    def test_long_snippet_missing_from_refs_reports_both(self):
        out = self.assert_fails(self.check_plan(self.plan("snippet src/big.py:1-13", "src/app.py:1-5")))
        self.assertEqual(len(self.fail_lines(out)), 2)

    def test_star_bullets_and_key_case(self):
        text = self.plan("snippet src/app.py:1-5", "src/app.py:1-3").replace("- on screen:", "* On Screen:")
        self.assert_fails(self.check_plan(text), "not on the refs line")


class CompositionFinalTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/big.py", BIG_PY)
        self.comp = os.path.join(self.base, "composition")
        os.mkdir(self.comp)

    def html(self, body):
        return self.write("index.html", "<!doctype html>\n<html><body>\n%s\n</body></html>\n" % body, root=self.comp)

    def check_comp(self):
        return self.run_repo("composition", self.comp)

    def element(self, start, end):
        text = "\n".join("line %d of big" % n for n in range(start, end + 1))
        return '<pre data-tour-ref="src/big.py:%d-%d">%s</pre>' % (start, end, text)

    def test_element_of_more_than_twelve_lines_fails(self):
        self.html(self.element(1, 13))
        out = self.assert_fails(self.check_comp())
        self.assertEqual(self.fail_lines(out), [(
            "FAIL index.html:3: code src/big.py:1-13 is 13 lines; at most 12 | Fix: show at most 12 lines per "
            "snippet: pick a sub-range of at most 12 lines (and update the plan)")])

    def test_element_of_twelve_lines_passes(self):
        self.html(self.element(2, 13))
        self.assert_ok(self.check_comp())

    def test_marked_command_in_the_plan_is_allowed_and_not_required(self):
        scenes = [("s1", "7.5 s", WORDS19, "src/big.py:1-3")]
        self.write("tour-plan.md", template_plan(scenes, on_screen={"s1": "command src/big.py:1-3"}), root=self.base)
        self.html(self.element(1, 3))
        self.assert_ok(self.check_comp())
        self.html("<p>no command element</p>")
        self.assert_ok(self.check_comp())

    def test_unusual_markup_never_crashes(self):
        for markup in ("<![foo]>", "text <![bar baz]> more"):
            with self.subTest(markup=markup):
                self.html(markup + self.element(1, 2))
                out = self.assert_fails(self.check_comp(), "index.html")
                self.assertRegex(self.fail_lines(out)[0], FAIL_LINE)
                self.assertIn("cannot parse the HTML", out)
                self.assertNotIn("Traceback", out)

    def test_other_files_are_still_checked_when_one_cannot_be_parsed(self):
        self.html("<![foo]>")
        self.write("b.html", "<p>fine</p>" + self.element(1, 2), root=self.comp)
        out = self.assert_fails(self.check_comp())
        self.assertEqual(len(self.fail_lines(out)), 1)
        self.assertIn("(1 marked element checked)", out.splitlines()[-1])


class SurprisesTests(CodemapTestCase):
    def test_each_surprise_must_be_an_object_with_what_and_a_ref(self):
        cases = {
            "string": "layout is conventional",
            "no what": {"refs": [ref("src/app.py", 7, 7)]},
            "empty what": {"what": "  ", "refs": [ref("src/app.py", 7, 7)]},
            "what not a string": {"what": 3, "refs": [ref("src/app.py", 7, 7)]},
            "no refs": {"what": "odd"},
            "empty refs": {"what": "odd", "refs": []},
        }
        for label, entry in cases.items():
            data = make_codemap()
            data["surprises"] = [entry]
            with self.subTest(case=label):
                out = self.assert_fails(self.check_codemap(data), "surprises[0]")
                self.assertRegex(self.fail_lines(out)[0], FAIL_LINE)

    def test_surprise_refs_are_validated_once_with_json_paths(self):
        data = make_codemap()
        data["surprises"] = [{"what": "x", "refs": [ref("src/gone.py", 1, 1)]}]
        out = self.assert_fails(self.check_codemap(data))
        self.assertEqual([l.split(":")[0] for l in self.fail_lines(out)], ["FAIL surprises[0].refs[0]"])
        self.assertEqual(out.splitlines()[-1], "FAILED: 1 problem (11 refs checked) in codemap.json")

    def test_empty_surprises_list_is_still_allowed(self):
        data = make_codemap()
        data["surprises"] = []
        self.assert_ok(self.check_codemap(data))


class MoreExclusionTests(CodemapTestCase):
    def test_more_credential_files_are_excluded(self):
        for rel in (".npmrc", "app/.npmrc", ".pypirc", ".netrc", ".pgpass", "infra/terraform.tfstate",
                    "infra/terraform.tfstate.backup", "x/prod.TFSTATE", "home/.docker/config.json",
                    "home/.kube/config", "ops/kubeconfig", "ops/Kubeconfig"):
            with self.subTest(rel=rel):
                self.write(rel, "x\ny\n")
                self.assert_fails(self.check_module_ref(rel, 1, 1), "excluded")

    def test_lookalikes_are_not_excluded(self):
        for rel in ("src/config.json", "docs/npmrc.md", "src/docker/config.json", "src/kube/config", "src/tfstate.py",
                    "docs/kubeconfig-guide.md"):
            with self.subTest(rel=rel):
                self.write(rel, "x\ny\n")
                self.assert_ok(self.check_module_ref(rel, 1, 1))


# --------------------------------------------------------------------------
# v0.2: visual map, motion and music in the plan
# --------------------------------------------------------------------------

class PlanVisualTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.music = os.path.join(self.base, "music")
        self.write("calm.mp3", "not really audio\n", root=self.music)

    def check_plan(self, text, music_dir=None):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path, "--music-dir", music_dir or self.music)

    def plan(self, visual_map=DEFAULT_LAYOUT, music=NO_MUSIC, motion=MOTION):
        return plan_text(scene("s1", "src/app.py:1-5", motion=motion), visual_map=visual_map, music=music)

    def assert_plan_fails(self, text, *needles, music_dir=None):
        out = self.assert_fails(self.check_plan(text, music_dir), *needles)
        for line in self.fail_lines(out):
            self.assertRegex(line, FAIL_LINE)
        out.encode("ascii")  # raises if any non-ASCII character slipped in
        return self.fail_lines(out)

    def fix_of(self, line):
        return line.split(" | Fix: ", 1)[1]

    def write_codemap(self, module_ids):
        data = make_codemap()
        data["modules"] = data["modules"][:len(module_ids)]
        for module, mid in zip(data["modules"], module_ids):
            module["id"] = mid
        data["trace"]["steps"] = [dict(step, module=module_ids[0]) for step in data["trace"]["steps"]]
        self.write_json("codemap.json", data, root=self.base)

    # motion

    def test_scene_without_motion_fails(self):
        fails = self.assert_plan_fails(self.plan(motion=None), "scene s1", "motion")
        self.assertEqual(len(fails), 1)
        self.assertIn("- motion:", self.fix_of(fails[0]))

    def test_scene_with_empty_motion_fails(self):
        for motion in ("", '""'):
            with self.subTest(motion=motion):
                fails = self.assert_plan_fails(self.plan(motion=motion), "scene s1", "motion")
                self.assertEqual(len(fails), 1)
                self.assertIn("- motion:", self.fix_of(fails[0]))

    def test_motion_key_is_case_insensitive_and_star_bullets_work(self):
        text = plan_text(scene("s1", "src/app.py:1-5", marker="*").replace("* motion:", "* Motion:"))
        self.assert_ok(self.check_plan(text))

    # visual map: section and layout

    def test_missing_visual_map_fails(self):
        fails = self.assert_plan_fails(self.plan(visual_map=None), "Visual map")
        self.assertEqual(len(fails), 1)
        self.assertIn("## Visual map", self.fix_of(fails[0]))
        self.assertIn("Layout: flow - ", self.fix_of(fails[0]))

    def test_layout_must_be_flow_layers_or_hub(self):
        fails = self.assert_plan_fails(self.plan(visual_map="Layout: grid - x"), "Visual map", "grid")
        self.assertEqual(len(fails), 1)
        self.assertIn("flow", self.fix_of(fails[0]))
        for layout in ("flow", "layers", "hub"):
            with self.subTest(layout=layout):
                self.assert_ok(self.check_plan(self.plan(visual_map="Layout: %s - the parts call each other" % layout)))

    def test_layout_reason_needs_a_spaced_hyphen(self):
        for visual_map in ("Layout: flow -x", "Layout: flow -- x", "Layout: flow- x", "Layout: hub:x"):
            with self.subTest(visual_map=visual_map):
                fails = self.assert_plan_fails(self.plan(visual_map=visual_map), "Visual map", "' - '")
                self.assertEqual(len(fails), 1)
                self.assertIn(" - <one sentence on why", self.fix_of(fails[0]))

    def test_visual_map_after_the_storyboard_fails(self):
        text = self.plan(visual_map=None) + "\n## Visual map\n\n" + DEFAULT_LAYOUT + "\n"
        fails = self.assert_plan_fails(text, "Visual map", "after")
        self.assertEqual(len(fails), 1)
        self.assertIn("before '## Storyboard'", self.fix_of(fails[0]))

    def test_layout_needs_a_reason(self):
        for visual_map in ("Layout: flow", "Layout: flow - ", "Layout: hub -"):
            with self.subTest(visual_map=visual_map):
                fails = self.assert_plan_fails(self.plan(visual_map=visual_map), "Visual map", "reason")
                self.assertEqual(len(fails), 1)

    def test_visual_map_without_a_layout_line_fails(self):
        fails = self.assert_plan_fails(self.plan(visual_map="- a: colour #1f6feb, icon box"), "Layout:")
        self.assertEqual(len(fails), 1)

    def test_second_layout_line_fails(self):
        visual_map = DEFAULT_LAYOUT + "\nLayout: hub - the router sits in the middle"
        fails = self.assert_plan_fails(self.plan(visual_map=visual_map), "Visual map", "more than one 'Layout:'")
        self.assertEqual(len(fails), 1)
        self.assertIn("keep exactly one", self.fix_of(fails[0]))

    # visual map: part lines

    def parts(self, *lines):
        return "\n".join((DEFAULT_LAYOUT,) + lines)

    def test_bad_colour_fails(self):
        for line in ("- a: colour #12345, icon box", "- a: colour blue, icon box", "- a: colour #1f6fegg, icon box",
                     "- a: colour, icon box", "- a: icon box"):
            with self.subTest(line=line):
                fails = self.assert_plan_fails(self.plan(visual_map=self.parts(line)), "Visual map", "colour")
                self.assertEqual(len(fails), 1)
                self.assertIn("#rrggbb", self.fix_of(fails[0]))
        for line in ("- a: color #1F6FEB, icon shield", "- a: colour #1f6feb, icon shield"):
            with self.subTest(line=line):
                self.assert_ok(self.check_plan(self.plan(visual_map=self.parts(line))))

    def test_duplicate_colour_any_case_fails(self):
        visual_map = self.parts("- a: colour #1F6FEB, icon box", "- b: colour #1f6feb, icon shield")
        fails = self.assert_plan_fails(self.plan(visual_map=visual_map), "Visual map", "'a'", "'b'", "#1f6feb")
        self.assertEqual(len(fails), 1)
        self.assertIn("own colour", self.fix_of(fails[0]))

    def test_icon_required_and_at_most_two_words(self):
        for line in ("- a: colour #1f6feb", "- a: colour #1f6feb, icon", "- a: colour #1f6feb, icon big red shield"):
            with self.subTest(line=line):
                fails = self.assert_plan_fails(self.plan(visual_map=self.parts(line)), "Visual map", "icon")
                self.assertEqual(len(fails), 1)
                self.assertIn("icon <one or two words>", self.fix_of(fails[0]))
        self.assert_ok(self.check_plan(self.plan(visual_map=self.parts("- a: colour #1f6feb, icon arrow fork"))))

    def test_part_line_without_an_id_fails(self):
        fails = self.assert_plan_fails(self.plan(visual_map=self.parts("- colour #1f6feb icon box")), "Visual map")
        self.assertEqual(len(fails), 1)
        self.assertIn("- <module id>: colour #rrggbb, icon <one or two words>", self.fix_of(fails[0]))

    def test_same_module_listed_twice_fails(self):
        visual_map = self.parts("- a: colour #1f6feb, icon box", "- a: colour #e3b341, icon shield")
        fails = self.assert_plan_fails(self.plan(visual_map=visual_map), "Visual map", "'a'", "twice")
        self.assertEqual(len(fails), 1)

    def test_each_codemap_module_needs_a_visual_line(self):
        self.write_codemap(["a", "b"])
        fails = self.assert_plan_fails(self.plan(visual_map=self.parts("- a: colour #1f6feb, icon box")),
                                       "Visual map", "'b'")
        self.assertEqual(len(fails), 1)
        self.assertIn("- b: colour #rrggbb, icon <one or two words>", self.fix_of(fails[0]))
        visual_map = self.parts("- a: colour #1f6feb, icon box", "- b: colour #e3b341, icon shield",
                                "- z: colour #3fb950, icon gear")
        fails = self.assert_plan_fails(self.plan(visual_map=visual_map), "Visual map", "'z'", "codemap.json")
        self.assertEqual(len(fails), 1)
        result = self.check_plan(self.plan(visual_map=self.parts("- a: colour #1f6feb, icon box",
                                                                  "- b: colour #e3b341, icon shield")))
        self.assert_ok(result)
        self.assertNotIn("not checked", result[1])

    def test_visual_map_without_codemap_checks_format_and_notes_coverage(self):
        result = self.check_plan(self.plan(visual_map=self.parts("- anything: colour #1f6feb, icon box")))
        self.assert_ok(result)
        self.assertTrue(result[1].strip().endswith(
            "(1 scene, 6 s estimated, codemap not found, grounding not checked, part coverage not checked)"), result[1])
        visual_map = self.parts("- a: colour #1f6feb, icon box", "- b: colour #1F6FEB, icon shield")
        self.assert_plan_fails(self.plan(visual_map=visual_map), "share")
        self.assert_plan_fails(self.plan(visual_map=self.parts("- a: colour blue, icon box")), "#rrggbb")

    def test_unreadable_codemap_notes_coverage_too(self):
        self.write("codemap.json", "{not json", root=self.base)
        out = self.assert_fails(self.check_plan(self.plan()), "not valid JSON")
        self.assertIn("part coverage not checked", out.splitlines()[-1])

    # music

    def test_codemap_without_usable_module_ids_notes_coverage(self):
        data = make_codemap()
        data["modules"] = ["api", "db"]
        self.write_json("codemap.json", data, root=self.base)
        result = self.check_plan(self.plan(visual_map=self.parts("- anything: colour #1f6feb, icon box")))
        self.assertIn("part coverage not checked", result[1].splitlines()[-1])
        self.assertNotIn("code map module", result[1])

    def test_missing_music_header_fails(self):
        fails = self.assert_plan_fails(self.plan(music=None), "Music")
        self.assertEqual(len(fails), 1)
        self.assertIn("Music: none (--no-music)", self.fix_of(fails[0]))

    def test_music_none_passes(self):
        self.assert_ok(self.check_plan(self.plan(music="none (--no-music)")))

    def test_music_existing_track_passes(self):
        self.assert_ok(self.check_plan(self.plan(music="calm.mp3")))

    def test_music_unknown_track_fails(self):
        fails = self.assert_plan_fails(self.plan(music="storm.mp3"), "Music", "storm.mp3")
        self.assertEqual(len(fails), 1)
        self.assertIn("calm.mp3", self.fix_of(fails[0]))
        self.assertIn("Music: none (--no-music)", self.fix_of(fails[0]))

    def test_music_path_or_case_mismatch_fails(self):
        self.write("calm.mp3", "x\n", root=self.base)  # ../calm.mp3 exists
        self.write("sub/calm.mp3", "x\n", root=self.music)  # so does sub/calm.mp3
        for name in ("../calm.mp3", "sub/calm.mp3", "music/calm.mp3", "sub\\calm.mp3",
                     os.path.join(self.music, "calm.mp3"), "Calm.mp3", "CALM.MP3", "./calm.mp3"):
            with self.subTest(name=name):
                fails = self.assert_plan_fails(self.plan(music=name), "Music")
                self.assertEqual(len(fails), 1)

    def test_two_music_lines_fail(self):
        text = self.plan(music="calm.mp3").replace("Music: calm.mp3\n", "Music: calm.mp3\nMusic: none (--no-music)\n")
        fails = self.assert_plan_fails(text, "Music", "more than one")
        self.assertEqual(len(fails), 1)

    def test_only_mp3_ogg_and_wav_tracks_pass(self):
        for name in ("calm.ogg", "calm.wav", "loud.WAV"):
            with self.subTest(name=name):
                self.write(name, "x\n", root=self.music)
                self.assert_ok(self.check_plan(self.plan(music=name)))
        for name in ("calm.m4a", "calm.flac", "calm.aac", "calm.opus", "calm.mp3.txt"):
            with self.subTest(name=name):
                self.write(name, "x\n", root=self.music)
                self.assert_plan_fails(self.plan(music=name), "Music")

    @unittest.skipUnless(hasattr(os, "symlink"), "needs symlinks")
    def test_symlinked_track_fails(self):
        outside = self.write("outside.mp3", "x\n", root=self.base)
        try:
            os.symlink(os.path.join(self.music, "calm.mp3"), os.path.join(self.music, "link.mp3"))
            os.symlink(outside, os.path.join(self.music, "away.mp3"))
        except (OSError, NotImplementedError) as exc:
            self.skipTest("cannot create symlinks: %s" % exc)
        for name in ("link.mp3", "away.mp3"):
            with self.subTest(name=name):
                fails = self.assert_plan_fails(self.plan(music=name), "Music")
                self.assertEqual(len(fails), 1)
                self.assertNotIn(name, self.fix_of(fails[0]))  # not offered as a track either
        self.assert_ok(self.check_plan(self.plan(music="calm.mp3")))

    def test_music_must_be_an_audio_file(self):
        self.write("CREDITS.md", "# Credits\n", root=self.music)
        self.assert_plan_fails(self.plan(music="CREDITS.md"), "Music")

    def test_missing_music_folder_allows_only_none(self):
        missing = os.path.join(self.base, "no-music-here")
        self.assert_plan_fails(self.plan(music="calm.mp3"), "Music", music_dir=missing)
        self.assert_ok(self.check_plan(self.plan(), music_dir=missing))

    def test_default_music_folder_is_used_without_the_option(self):
        path = self.write("tour-plan.md", self.plan(music="no-such-track-for-tests.mp3"), root=self.base)
        out = self.assert_fails(self.run_repo("plan", path), "Music")
        self.assertIn(os.path.join("assets", "music"), out)
        path = self.write("tour-plan.md", self.plan(), root=self.base)
        self.assert_ok(self.run_repo("plan", path))

    def test_no_voice_with_music_passes(self):
        text = template_plan([("s1-x", "7.5 s", WORDS19, "src/app.py:1-5")])
        text = text.replace("Voice: af_heart", "Voice: none (--no-voice)")
        text = text.replace("Music: none (--no-music)", "Music: calm.mp3")
        self.assertIn("Voice: none (--no-voice)", text)
        self.assertIn("Music: calm.mp3", text)
        self.assert_ok(self.check_plan(text))


# --------------------------------------------------------------------------
# Focused plans: the Kind line, the keep scene and the ring layout
# --------------------------------------------------------------------------

KEEP_NOTE = "keep scene not checked"
FOCUSED_MAP = visual_map_for(CODEMAP_MODULE_IDS)  # one part line per make_codemap() module


class FocusPlanTests(ToolTestCase):
    """make_focus() keeps its rule in src/a.js:4-6; scenes citing that range are 'before you change it' scenes."""

    def setUp(self):
        super().setUp()
        self.write("src/app.py", APP_PY)
        self.write("src/a.js", A_JS)
        self.write("src/b.js", B_JS)
        self.write("tests/a.test.js", A_TEST_JS)

    def check_plan(self, text):
        path = self.write("tour-plan.md", text, root=self.base)
        return self.run_repo("plan", path)

    def write_codemap(self, focus):
        data = make_focused_codemap()
        data["focus"] = focus
        self.write_json("codemap.json", data, root=self.base)

    def plan(self, *refs, kind="focused", visual_map=FOCUSED_MAP):
        """One scene per refs string; the default is a hook on the app and a keep scene on src/a.js:4-6."""
        refs = refs or ("src/app.py:1-2", "src/a.js:4-6")
        scenes = [scene("s%d" % n, r) for n, r in enumerate(refs, start=1)]
        return plan_text(*scenes, visual_map=visual_map, kind=kind)

    def kind_fails(self, text, *needles):
        out = self.assert_fails(self.check_plan(text), "FAIL Kind:", *needles)
        fails = self.fail_lines(out)
        self.assertEqual(len(fails), 1, fails)
        self.assertRegex(fails[0], FAIL_LINE)
        return fails[0]

    # the Kind line

    def test_kind_missing_fails(self):
        line = self.kind_fails(self.plan(kind=None, visual_map=DEFAULT_LAYOUT), "no 'Kind:' header line")
        self.assertIn("Kind: focused", line)
        self.assertIn("Kind: whole repo", line)

    def test_kind_twice_fails(self):
        text = self.plan(kind="whole repo", visual_map=DEFAULT_LAYOUT).replace(
            "Kind: whole repo\n", "Kind: whole repo\nKind: whole repo\n")
        self.kind_fails(text, "more than one 'Kind:' header line")

    def test_kind_bad_value_fails(self):
        for value in ("partial", "wholerepo", "focused video", "whole-repo"):
            with self.subTest(value=value):
                line = self.kind_fails(self.plan(kind=value, visual_map=DEFAULT_LAYOUT), "'%s'" % value)
                self.assertIn("'focused' or 'whole repo'", line)
        self.kind_fails(self.plan(kind="whole  repo", visual_map=DEFAULT_LAYOUT), "more than one space")
        self.kind_fails(self.plan(kind="", visual_map=DEFAULT_LAYOUT), "empty")

    def test_kind_case_insensitive_passes(self):
        for line in ("Kind: WHOLE REPO", "kind: Whole Repo", "KIND:   whole repo  "):
            with self.subTest(line=line):
                text = self.plan(visual_map=DEFAULT_LAYOUT, kind=None).replace(
                    "Intro text.", line + "\n\nIntro text.")
                self.assert_ok(self.check_plan(text))
        self.write_codemap(make_focus())
        text = self.plan(kind=None).replace("Intro text.", "KIND: Focused\n\nIntro text.")
        self.assert_ok(self.check_plan(text))

    def test_kind_focused_with_null_focus_fails(self):
        self.write_codemap(None)
        line = self.kind_fails(self.plan("src/app.py:1-2", kind="focused"), "'focused'", "null")
        self.assertIn("Kind: whole repo", line.split(" | Fix: ", 1)[1])

    def test_kind_whole_repo_with_focus_object_fails(self):
        self.write_codemap(make_focus())
        line = self.kind_fails(self.plan(kind="whole repo"), "'whole repo'", "focus object")
        self.assertIn("Kind: focused", line.split(" | Fix: ", 1)[1])

    def test_kind_whole_repo_with_text_focus_passes(self):
        self.write_codemap("the a module")
        self.assert_ok(self.check_plan(self.plan("src/app.py:1-2", kind="whole repo")))
        self.kind_fails(self.plan("src/app.py:1-2", kind="focused"), "'focused'", "text")

    def test_kind_whole_repo_with_missing_focus_passes(self):
        data = make_focused_codemap()
        del data["focus"]
        self.write_json("codemap.json", data, root=self.base)
        self.assert_ok(self.check_plan(self.plan("src/app.py:1-2", kind="whole repo")))
        self.kind_fails(self.plan("src/app.py:1-2", kind="focused"), "'focused'", "no 'focus' key")

    def test_kind_without_codemap_checks_form_only(self):
        for kind in ("focused", "whole repo"):
            with self.subTest(kind=kind):
                self.assert_ok(self.check_plan(self.plan("src/app.py:1-2", kind=kind, visual_map=DEFAULT_LAYOUT)))
        self.kind_fails(self.plan(kind="partial", visual_map=DEFAULT_LAYOUT), "'partial'")

    def test_kind_with_unreadable_codemap_checks_form_only(self):
        self.write("codemap.json", "{not json", root=self.base)
        out = self.assert_fails(self.check_plan(self.plan("src/app.py:1-2", visual_map=DEFAULT_LAYOUT)),
                                "codemap.json")
        self.assertNotIn("FAIL Kind:", out)
        self.assertEqual(len(self.fail_lines(out)), 1)  # only the unreadable codemap
        self.assertIn(KEEP_NOTE, out.splitlines()[-1])

    # the keep scene

    def test_focused_plan_with_keep_scene_passes(self):
        self.write_codemap(make_focus())
        result = self.check_plan(self.plan())
        self.assert_ok(result)
        self.assertNotIn(KEEP_NOTE, result[1])

    def test_focused_plan_without_keep_scene_fails(self):
        self.write_codemap(make_focus())
        out = self.assert_fails(self.check_plan(self.plan("src/app.py:1-2", "src/b.js:1-3")),
                                "src/a.js:4-6", "focus.keep")
        fails = self.fail_lines(out)
        self.assertEqual(len(fails), 1, fails)
        self.assertRegex(fails[0], FAIL_LINE)
        self.assertIn("before you change it", fails[0].split(" | Fix: ", 1)[1])

    def test_keep_scene_same_file_non_overlapping_fails(self):
        self.write_codemap(make_focus())
        for refs in ("src/a.js:1-3", "src/a.js:7-10", "src/a.js:2, src/a.js:8-9"):
            with self.subTest(refs=refs):
                out = self.assert_fails(self.check_plan(self.plan("src/app.py:1-2", refs)), "src/a.js:4-6")
                self.assertEqual(len(self.fail_lines(out)), 1, out)

    def test_keep_scene_touching_edge_passes(self):
        self.write_codemap(make_focus())
        for refs in ("src/a.js:1-4", "src/a.js:6-10", "src/a.js:4", "src/a.js:6", "./src/a.js:5"):
            with self.subTest(refs=refs):
                self.assert_ok(self.check_plan(self.plan("src/app.py:1-2", refs)))

    def test_keep_scene_may_match_either_keep_entry(self):
        focus = make_focus()
        focus["keep"].append({"rule": "the app gets a number", "refs": [ref("src/app.py", 6, 8)]})
        self.write_codemap(focus)
        self.assert_ok(self.check_plan(self.plan("src/app.py:1-2", "src/app.py:7")))

    def test_keep_scene_not_checked_when_it_cannot_be(self):
        focus = make_focus()
        focus["keep"] = [{"rule": "no usable refs", "refs": [{"file": "src/a.js"}]}]
        self.write_codemap(focus)
        result = self.check_plan(self.plan("src/app.py:1-2"))
        self.assert_ok(result)
        self.assertIn(KEEP_NOTE, result[1].splitlines()[-1])
        self.write("codemap.json", "[1, 2]", root=self.base)  # valid JSON, but not a code map object
        out = self.assert_fails(self.check_plan(self.plan("src/app.py:1-2", visual_map=DEFAULT_LAYOUT)))
        self.assertEqual([line.split(":")[0] for line in self.fail_lines(out)], ["FAIL scene s1"])  # grounding only
        self.assertIn(KEEP_NOTE, out.splitlines()[-1])

    def test_whole_repo_plan_needs_no_keep_scene(self):
        self.write_codemap(None)
        self.assert_ok(self.check_plan(self.plan("src/app.py:1-2", kind="whole repo")))

    def test_focused_plan_without_codemap_notes_keep_not_checked(self):
        result = self.check_plan(self.plan("src/app.py:1-2", kind="focused", visual_map=DEFAULT_LAYOUT))
        self.assert_ok(result)
        self.assertEqual(result[1].strip(), "OK: 1 ref checked in tour-plan.md (1 scene, 6 s estimated, "
                         "codemap not found, grounding not checked, part coverage not checked, %s)" % KEEP_NOTE)
        result = self.check_plan(self.plan("src/app.py:1-2", kind="whole repo", visual_map=DEFAULT_LAYOUT))
        self.assertNotIn(KEEP_NOTE, result[1])

    # the ring layout

    def test_layout_ring_passes(self):
        for layout in ("ring", "Ring"):
            with self.subTest(layout=layout):
                visual_map = "Layout: %s - callers come in, the focus sits in the middle, called code goes out" % layout
                self.assert_ok(self.check_plan(self.plan("src/app.py:1-2", kind="whole repo", visual_map=visual_map)))
        out = self.assert_fails(self.check_plan(self.plan("src/app.py:1-2", kind="whole repo",
                                                          visual_map="Layout: grid - x")), "grid")
        self.assertIn("ring", out)


if __name__ == "__main__":
    unittest.main()
