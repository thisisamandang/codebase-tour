#!/usr/bin/env python3
"""Check that file and line references in a tour point at real code.

Usage:
    python3 check_refs.py <mode> <path> [--repo <root>]
    python3 check_refs.py plan <tour-plan.md> [--repo <root>] [--music-dir <dir>]

Modes:
    codemap <codemap.json>   the code map answers the nine questions (summary,
                             audience, how_to_run, 4 to 8 modules, trace with a
                             title, why, example (one concrete input with refs)
                             and steps, data_model, surprises, start_here,
                             skipped; each start_here 'why' at most 12
                             words), and every ref anywhere in it
                             (any list named "refs", at any depth) points at an
                             existing file and a valid line range; every surprise
                             is an object with a 'what' and at least one ref;
                             a 'focus' object (a focused video) has asked,
                             target {name, refs}, callers (1 or more), calls,
                             tests, keep (1 to 2) and breaks (0 to 2), each entry
                             with a 'what' ('rule' in keep) and refs; every middle
                             trace step (any one step of a 1- or 2-step trace)
                             cites a target file, and start_here[0] is one; a
                             'focus' text gets the note "focused checks not run"
    plan <tour-plan.md>      every scene in the storyboard has a '- narration:'
                             (not empty), a '- duration:' in seconds (for example
                             6.5 s) within 0.5 s of words / 2.9 + 0.8 rounded to
                             the nearest 0.5, and at least one valid ref; the
                             '## Narration' section repeats every scene's
                             narration word for word, in scene order; the header has
                             a 'Target duration:' that the scene durations add up to
                             within 15% and an 'Approval:' line that records the
                             user's approval (or skipped (--yes)); when a
                             codemap.json sits beside the plan, every scene ref
                             lies inside one of its refs; every 'snippet <ref>' or
                             'command <ref>' in an '- on screen:' bullet is also on
                             the scene's refs line, and a snippet is at most 12 lines; every scene
                             has a non-empty '- motion:'; a '## Visual map' section has one
                             'Layout: flow|layers|hub - <reason>' and part lines
                             '- <module id>: colour #rrggbb, icon <one or two words>' with
                             distinct colours (ignoring case), one per codemap module when
                             codemap.json sits beside the plan; the header has a 'Music:' line
                             naming a file in the music folder by its exact bare name, or
                             'none (--no-music)'; the summary also gives the scene count and
                             the estimated total seconds, and notes what was not checked
    composition <dir>        every HTML element marked data-tour-ref="path:start-end"
                             (or "path:N") shows exactly those lines of the file;
                             when tour-plan.md sits in the parent directory, the
                             marked refs must be exactly the plan's planned
                             snippets (the 'snippet <ref>' tokens in the scenes'
                             '- on screen:' bullets; 'command <ref>' is allowed too);
                             no marked ref may be longer than 12 lines

Refs are paths relative to the repo root (--repo, default: the current
directory). The music folder is --music-dir, default <skill-dir>/assets/music
(found from this script's own location); when it is missing, only
'Music: none (--no-music)' passes. A ref is rejected when it is absolute, leaves the repo, names a
missing or non-regular file, has line numbers outside the file, or points at a
file that must never be read (secrets, keys, lock files, build output, .git).

Output is one line per problem:
    FAIL <where>: <what is wrong> | Fix: <what to do>
followed by one summary line. Exit status: 0 all good, 1 at least one problem,
2 bad usage (unknown mode, missing arguments, a path that does not exist).

Plain Python 3.9+, standard library only.
"""

import argparse
import datetime
import json
import math
import os
import re
import sys
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Set, Tuple

# --------------------------------------------------------------------------
# Excluded paths (never read, never cite)
# --------------------------------------------------------------------------

# Names excluded wherever they appear in a path, including as the file name itself
# (for example .aws/credentials or config/secrets).
EXCLUDED_ANYWHERE = frozenset([".git", "secrets", "credentials"])
# Build and dependency output: excluded as a directory, but a file may carry the name.
EXCLUDED_DIRS = frozenset([
    "node_modules", "dist", "build", "out", "target", ".next",
    "__pycache__", "coverage", ".venv", "venv",
])
EXCLUDED_EXTENSIONS = (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore")
EXCLUDED_NAME_PREFIXES = (".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")
EXCLUDED_CREDENTIAL_NAMES = frozenset([".npmrc", ".pypirc", ".netrc", ".pgpass", "kubeconfig"])
EXCLUDED_STATE_SUFFIXES = (".tfstate", ".tfstate.backup")
EXCLUDED_LOCK_NAMES = frozenset([
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock",
    "pnpm-lock.yaml", "go.sum", "bun.lockb",
])

EXCLUDED_FIX = ("remove this ref and point at an ordinary source file instead; "
                "secrets, keys, lock files and build output are never read or shown")

# Elements whose content is code, not text that the viewer reads.
RAW_TEXT_TAGS = frozenset(["script", "style"])

# Elements that never have content or an end tag.
VOID_TAGS = frozenset([
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
])

MAX_SNIPPET_WIDTH = 80


class Problem:
    """One failure: where it is, what is wrong, and how to fix it."""

    def __init__(self, where: str, what: str, fix: str) -> None:
        self.where = where
        self.what = what
        self.fix = fix

    def render(self) -> str:
        return "FAIL %s: %s | Fix: %s" % (self.where, one_line(self.what), one_line(self.fix))


def one_line(text: str) -> str:
    return " ".join(text.split())


# --------------------------------------------------------------------------
# The shared ref validator
# --------------------------------------------------------------------------

def excluded_by_name(rel_path: str) -> Optional[str]:
    """Return why a repo-relative path is off limits, or None if it is fine."""
    parts = [p.lower() for p in rel_path.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts:
        return None
    for part in parts[:-1]:
        if part in EXCLUDED_DIRS or part in EXCLUDED_ANYWHERE:
            return "it is inside the '%s' directory" % part
    name = parts[-1]
    if name in EXCLUDED_ANYWHERE:
        return "'%s' is a secrets or version-control path" % name
    if name in EXCLUDED_CREDENTIAL_NAMES:
        return "'%s' holds credentials" % name
    if name.endswith(EXCLUDED_STATE_SUFFIXES):
        return "'%s' is infrastructure state, which can hold secrets" % name
    parent = parts[-2] if len(parts) > 1 else ""
    if (parent, name) in ((".docker", "config.json"), (".kube", "config")):
        return "'%s/%s' holds credentials" % (parent, name)
    stem = (name[1:] if name.startswith(".") else name).split(".")[0]
    if stem in ("secrets", "credentials"):
        return "'%s' looks like a secrets or credentials file" % name
    if name.startswith(EXCLUDED_NAME_PREFIXES):
        return "'%s' looks like an environment file or private key" % name
    if name.endswith(EXCLUDED_EXTENSIONS):
        return "'%s' looks like a key or certificate" % name
    if name in EXCLUDED_LOCK_NAMES or name.endswith(".lock"):
        return "'%s' is a lock file" % name
    if name.endswith(".json") and ("service-account" in name or "service_account" in name):
        return "'%s' looks like a service-account key" % name
    if name == "credentials.json" or (name.startswith("client_secret") and name.endswith(".json")):
        return "'%s' looks like a credentials file" % name
    return None


MAX_JSON_DEPTH = 400  # real code maps nest a handful of levels; deeper input is refused unparsed


def parse_json(text: str) -> Any:
    """json.loads that refuses absurd nesting first (it can exhaust the parser's stack)."""
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise ValueError("nested too deeply")
        elif char in "]}":
            depth -= 1
    return json.loads(text)


def is_service_account_json(path: str) -> bool:
    """True if a .json file parses to an object with "type": "service_account"."""
    if not path.lower().endswith(".json"):
        return False
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            data = parse_json(handle.read())
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(data, dict) and data.get("type") == "service_account"


def read_lines(path: str) -> List[str]:
    """Read a source file as lines. A leading byte-order mark is not part of line 1."""
    with open(path, "rb") as handle:
        raw = handle.read()
    return raw.decode("utf-8-sig", errors="replace").splitlines()


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def check_file(repo: str, file: Any) -> Tuple[Optional[Tuple[str, str]], Optional[str]]:
    """Check that `file` is a usable repo file.

    Returns (problem, absolute_path). problem is (what, fix) or None.
    """
    if not isinstance(file, str) or not file.strip():
        return ("the file name is missing or not a string",
                "set 'file' to a path relative to the repo root"), None
    if os.path.isabs(file) or file.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:[\\/]", file):
        return ("'%s' is an absolute path" % file,
                "use the path relative to the repo root instead, for example src/app.py"), None

    if file.endswith(("/", "\\")):
        return ("'%s' has a trailing slash" % file,
                "write the file path without a trailing slash, for example src/app.py"), None

    repo_real = os.path.realpath(repo)
    full = os.path.realpath(os.path.join(repo_real, file))
    prefix = repo_real if repo_real.endswith(os.sep) else repo_real + os.sep
    if full != repo_real and not full.startswith(prefix):
        return ("'%s' is outside the repo" % file,
                "use a path that stays inside the repo root (%s)" % repo_real), None
    rel_real = os.path.relpath(full, repo_real).replace(os.sep, "/")

    reason = excluded_by_name(os.path.normpath(file)) or excluded_by_name(rel_real)
    if reason:
        return ("'%s' is an excluded path (%s)" % (file, reason), EXCLUDED_FIX), None

    if not os.path.exists(full):
        return ("file '%s' does not exist" % file,
                "check the spelling; the path is relative to the repo root (%s). "
                "Find the right file or remove this ref" % repo_real), None
    if not os.path.isfile(full):
        return ("'%s' is not a regular file" % file,
                "point at a source file, not a directory or special file"), None
    if is_service_account_json(full):
        return ("'%s' is an excluded path (it is a service-account key)" % file,
                EXCLUDED_FIX), None
    return None, full


def check_ref(repo: str, file: Any, start: Any, end: Any) -> Tuple[Optional[Tuple[str, str]], List[str]]:
    """Check a full ref.

    Returns (problem, lines). problem is (what, fix) or None; lines are the
    file's lines when the ref is valid and empty otherwise.
    """
    problem, full = check_file(repo, file)
    if problem or full is None:
        return problem, []
    try:
        lines = read_lines(full)
    except OSError as exc:
        return ("cannot read '%s' (%s)" % (file, exc.strerror or exc.__class__.__name__),
                "check the file's permissions, or remove this ref"), []
    if not is_int(start) or not is_int(end):
        return ("start and end must be integers, got start=%r end=%r" % (start, end),
                "set 'start' and 'end' to line numbers, for example 12 and 40"), []
    count = len(lines)
    if not (1 <= start <= end <= count):
        return ("lines %d-%d are not valid in %s (need 1 <= start <= end <= %d; start=%d, end=%d)"
                % (start, end, file, count, start, end),
                "re-read %s and correct the line range; it has %d lines" % (file, count)), []
    return None, lines


# --------------------------------------------------------------------------
# Ref text: "path:start-end" or "path:N"
# --------------------------------------------------------------------------

REF_TOKEN = re.compile(r"^(?P<file>.+):(?P<start>\d+)(?:-(?P<end>\d+))?$")
REF_FORM_HINT = "write each ref as path:start-end (or path:N for one line), for example src/app.py:12-40"


def parse_ref_token(token: str) -> Optional[Tuple[str, int, int]]:
    match = REF_TOKEN.match(token.strip())
    if not match:
        return None
    start = int(match.group("start"))
    end = int(match.group("end")) if match.group("end") is not None else start
    return match.group("file").strip(), start, end


def malformed_ref(where: str, token: str) -> Problem:
    return Problem(where, "malformed ref '%s'" % token, REF_FORM_HINT)


# --------------------------------------------------------------------------
# Mode: codemap
# --------------------------------------------------------------------------

class Report:
    """Collects problems and how many refs were checked."""

    def __init__(self) -> None:
        self.problems = []  # type: List[Problem]
        self.checked = 0
        self.ref_wheres = set()  # type: set  # JSON paths of refs already validated
        self.scenes = 0  # plan mode: scenes found
        self.seconds = 0.0  # plan mode: sum of the valid scene durations
        self.bad_durations = 0  # plan mode: scenes whose duration is missing or invalid
        self.grounding_note = ""  # plan mode: why grounding was not checked, if it was not
        self.coverage_note = ""  # plan mode: set when visual-map part coverage was not checked
        self.plan_note = ""  # composition mode: why snippets were not cross-checked, if they were not
        self.focus_note = ""  # codemap mode: set when 'focus' is text, so the focused checks were not run
        self.keep_note = ""  # plan mode: set when a focused plan's keep scene could not be checked

    def add(self, where: str, what: str, fix: str) -> None:
        self.problems.append(Problem(where, what, fix))


def check_ref_object(report: Report, repo: str, where: str, item: Any) -> None:
    report.checked += 1
    report.ref_wheres.add(where)
    if not isinstance(item, dict):
        report.add(where, "a ref must be an object, got %s" % type(item).__name__,
                   'write it as {"file": "src/app.py", "start": 12, "end": 40}')
        return
    missing = [key for key in ("file", "start", "end") if key not in item]
    if missing:
        report.add(where, "ref is missing %s" % ", ".join("'%s'" % k for k in missing),
                   'give it all of "file", "start" and "end"')
        return
    problem, _ = check_ref(repo, item["file"], item["start"], item["end"])
    if problem:
        report.add(where, problem[0], problem[1])


def check_ref_list(report: Report, repo: str, where: str, owner: Dict[str, Any],
                   what_owner: str, required: bool) -> None:
    refs = owner.get("refs")
    if refs is None:
        refs = []
    if not isinstance(refs, list):
        report.add(where, "'refs' must be a list", "make 'refs' a list of ref objects")
        return
    if required and not refs:
        report.add(where, "%s has no refs; every claim needs a file and line range" % what_owner,
                   "add at least one ref to the code that supports it")
    for i, item in enumerate(refs):
        check_ref_object(report, repo, "%s.refs[%d]" % (where, i), item)


def as_list(report: Report, where: str, value: Any, name: str) -> List[Any]:
    if not isinstance(value, list):
        report.add(where, "'%s' must be a list" % name, "make '%s' a list" % name)
        return []
    return value


def load_text(report: Report, path: str) -> Optional[str]:
    """Read an input file as text (a leading byte-order mark is dropped).

    On a read error, records a problem and returns None.
    """
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            return handle.read()
    except OSError as exc:
        report.add(os.path.basename(path), "cannot read the file (%s)" % (exc.strerror or exc),
                   "check the file's permissions and try again")
        return None


MIN_MODULES = 4
MAX_MODULES = 8
MODULES_FIX = "add the 4 to 8 main parts of the project, each with an id, a role and refs"

# What each answer in the code map is for. Used to word the Fix text.
ANSWER_HINTS = {
    "summary": "`summary`: what this project is and does, in one or two sentences",
    "audience": "`audience`: who uses this project and when",
    "how_to_run": "`how_to_run`: {\"command\": the real start command, \"refs\": [where it is defined]}",
    "trace.title": "`trace.title`: a short name for the traced request",
    "trace.why": "`trace.why`: why this request was chosen as the trace",
    "data_model": "`data_model` as a list of the main entities, each with refs (use [] if there are none)",
    "surprises": "`surprises` as a list of unusual things, each with refs (use [] if none)",
    "skipped": "`skipped` as a list of \"path: reason\" strings (use [] if nothing was left out)",
    "start_here": "`start_here`: two to four files a newcomer should read first, each with a reason",
}


def answer_fix(name: str, present: bool) -> str:
    return ("set " if present else "add ") + ANSWER_HINTS[name]


def check_text(report: Report, name: str, value: Any, owner: str, present: bool) -> None:
    """A required field that must be a non-empty string."""
    if present and isinstance(value, str) and value.strip():
        return
    if present:
        report.add(name, "'%s' must be a non-empty string" % name, answer_fix(name, True))
    else:
        report.add(owner, "missing required key '%s'" % name, answer_fix(name, False))


def check_answers(report: Report, repo: str, label: str, data: Dict[str, Any]) -> None:
    """The nine answers: the keys that must be present and well formed."""
    for key in ("summary", "audience"):
        check_text(report, key, data.get(key), label, key in data)
    if "how_to_run" not in data:
        report.add(label, "missing required key 'how_to_run'", answer_fix("how_to_run", False))
    else:
        run = data["how_to_run"]
        if not isinstance(run, dict):
            report.add("how_to_run", "'how_to_run' must be an object", answer_fix("how_to_run", True))
        else:
            command = run.get("command")
            if not isinstance(command, str) or not command.strip():
                report.add("how_to_run", "'how_to_run.command' must be a non-empty string",
                           answer_fix("how_to_run", True))
            check_ref_list(report, repo, "how_to_run", run, "how_to_run", required=True)
    for key, fix in (("modules", MODULES_FIX),
                     ("trace", "add `trace`: {\"title\", \"why\", \"steps\"} following one real request"),
                     ):
        if key not in data:
            report.add(label, "missing required key '%s'" % key, fix)
    for key in ("data_model", "surprises", "skipped"):
        if key not in data:
            report.add(label, "missing required key '%s'" % key, answer_fix(key, False))
        elif not isinstance(data[key], list):
            report.add(key, "'%s' must be a list" % key, answer_fix(key, True))
    if "start_here" not in data:
        report.add(label, "missing required key 'start_here'", answer_fix("start_here", False))


def check_surprise(report: Report, repo: str, where: str, entry: Any) -> None:
    """A surprise is an object with a non-empty 'what' and at least one ref."""
    if not isinstance(entry, dict):
        report.add(where, "a surprise must be an object", 'write it as {"what": "...", "refs": [...]}')
        return
    what = entry.get("what")
    if not isinstance(what, str) or not what.strip():
        report.add(where, "surprise has no non-empty 'what'",
                   "set 'what' to one sentence saying what is unusual or where the docs and the code disagree")
    check_ref_list(report, repo, where, entry, "surprise", required=True)


def check_all_refs(report: Report, repo: str, data: Any) -> None:
    """Validate every item of any list named 'refs', at any depth (a non-object item is a failure).

    Refs already checked by the structured pass are skipped, so nothing is
    counted twice. Uses an explicit stack so deep nesting cannot overflow.
    """
    stack = [("", data)]  # type: List[Tuple[str, Any]]
    while stack:
        path, value = stack.pop()
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = "%s.%s" % (path, key) if path else str(key)
                if key == "refs" and isinstance(child, list):
                    for i, item in enumerate(child):
                        where = "%s[%d]" % (child_path, i)
                        if where not in report.ref_wheres:
                            check_ref_object(report, repo, where, item)
                stack.append((child_path, child))
        elif isinstance(value, list):
            for i, child in enumerate(value):
                stack.append(("%s[%d]" % (path, i), child))


def run_codemap(path: str, repo: str) -> Report:
    report = Report()
    label = os.path.basename(path)
    text = load_text(report, path)
    if text is None:
        return report
    try:
        data = parse_json(text)
    except (ValueError, RecursionError) as exc:
        reason = "nested too deeply" if isinstance(exc, RecursionError) else str(exc)
        report.add(label, "not valid JSON (%s)" % reason,
                   "fix the JSON syntax at that position and save the file again")
        return report
    if not isinstance(data, dict):
        report.add(label, "the top level must be a JSON object",
                   'start the file with { and include "summary", "modules", "trace" and "start_here"')
        return report
    check_answers(report, repo, label, data)

    module_ids = []  # type: List[str]
    if "modules" in data:
        modules = as_list(report, "modules", data["modules"], "modules")
        if isinstance(data["modules"], list) and not modules:
            report.add("modules", "'modules' is empty", MODULES_FIX)
        elif modules and not MIN_MODULES <= len(modules) <= MAX_MODULES:
            report.add("modules", "'modules' has %d entries; a tour needs %d to %d" % (
                len(modules), MIN_MODULES, MAX_MODULES),
                "group the files into %d to %d parts by responsibility (merge parts that share a job, "
                "split a part that does several)" % (MIN_MODULES, MAX_MODULES))
        first_index = {}  # type: Dict[str, int]
        for i, module in enumerate(modules):
            where = "modules[%d]" % i
            if not isinstance(module, dict):
                report.add(where, "a module must be an object", "write it as an object with id, name, role and refs")
                continue
            if isinstance(module.get("id"), str):
                module_ids.append(module["id"])
                if module["id"] in first_index:
                    report.add(where, "duplicate module id '%s' (also modules[%d])" % (module["id"], first_index[module["id"]]),
                               "give every module its own unique 'id'")
                else:
                    first_index[module["id"]] = i
            else:
                report.add(where, "module has no string 'id'", "give the module a short unique 'id'")
            check_ref_list(report, repo, where, module, "module", required=True)

    if "trace" in data:
        check_trace(report, repo, data["trace"], module_ids)
    check_focus(report, repo, data)

    if "data_model" in data:
        for i, entity in enumerate(data["data_model"] if isinstance(data["data_model"], list) else []):
            where = "data_model[%d]" % i
            if not isinstance(entity, dict):
                report.add(where, "a data_model entry must be an object", "write it as an object with entity, relates_to and refs")
                continue
            check_ref_list(report, repo, where, entity, "entity", required=False)

    if isinstance(data.get("surprises"), list):
        for i, entry in enumerate(data["surprises"]):
            check_surprise(report, repo, "surprises[%d]" % i, entry)

    if "start_here" in data:
        entries = as_list(report, "start_here", data["start_here"], "start_here")
        if isinstance(data["start_here"], list) and not entries:
            report.add("start_here", "'start_here' is empty", "add " + ANSWER_HINTS["start_here"])
        for i, entry in enumerate(entries):
            where = "start_here[%d]" % i
            report.checked += 1
            if not isinstance(entry, dict) or "file" not in entry:
                report.add(where, "entry has no 'file'", 'write it as {"file": "src/server.ts", "why": "..."}')
                continue
            problem, _ = check_file(repo, entry["file"])
            if problem:
                report.add(where, problem[0], problem[1])
            words = len(entry["why"].split()) if isinstance(entry.get("why"), str) else 0
            if words > START_HERE_WHY_WORDS:
                report.add(where, "its 'why' is %d words, over the limit of %d" % (words, START_HERE_WHY_WORDS),
                           "shorten the 'why' to at most %d words: a reason a newcomer can act on "
                           "(the closing scene shows it on screen)" % START_HERE_WHY_WORDS)
    check_all_refs(report, repo, data)
    return report


START_HERE_WHY_WORDS = 12  # the closing scene shows two whys in one short scene

EXAMPLE_FIX = ("add trace.example: one real input from the repo's tests, seed data or README, "
               "with refs to where its values come from")


def check_example(report: Report, repo: str, trace: Dict[str, Any]) -> None:
    """trace.example: one concrete input, with refs to where its values come from."""
    if "example" not in trace:
        report.add("trace", "missing required key 'trace.example'", EXAMPLE_FIX)
        return
    example = trace["example"]
    if not isinstance(example, dict):
        report.add("trace.example", "'trace.example' must be an object", EXAMPLE_FIX)
        return
    text = example.get("input")
    if not isinstance(text, str) or not text.strip():
        report.add("trace.example", "'trace.example.input' must be a non-empty string", EXAMPLE_FIX)
    refs = example.get("refs")
    if refs is None or refs == []:
        report.add("trace.example", "trace.example has no refs; its values need a file and line range", EXAMPLE_FIX)
    else:
        check_ref_list(report, repo, "trace.example", example, "trace.example", required=False)
    values = example.get("values")
    if values is not None and not (isinstance(values, list) and all(isinstance(v, str) for v in values)):
        report.add("trace.example", "'trace.example.values' must be a list of strings",
                   'make it a list of short strings such as "stock 25 -> 23" (or leave it out)')


def check_trace(report: Report, repo: str, trace: Any, module_ids: List[str]) -> None:
    if not isinstance(trace, dict):
        report.add("trace", "'trace' must be an object", 'make it {"title": "...", "steps": [...]}')
        return
    check_text(report, "trace.title", trace.get("title"), "trace", "title" in trace)
    check_text(report, "trace.why", trace.get("why"), "trace", "why" in trace)
    check_example(report, repo, trace)
    if "steps" not in trace:
        report.add("trace", "'trace' has no 'steps'",
                   "add 'steps': the ordered list of stops the trace makes, each with a module, a description and refs")
        return
    steps = as_list(report, "trace.steps", trace["steps"], "trace.steps")
    if isinstance(trace["steps"], list) and not steps:
        report.add("trace.steps", "'trace.steps' is empty",
                   "add the steps of the traced request, each with a module, a description and refs")
    for i, step in enumerate(steps):
        where = "trace.steps[%d]" % i
        if not isinstance(step, dict):
            report.add(where, "a trace step must be an object", "write it as an object with module, what and refs")
            continue
        module = step.get("module")
        if not isinstance(module, str):
            report.add(where, "step has no 'module'",
                       "set 'module' to one of the module ids: %s" % ", ".join(module_ids or ["(none defined)"]))
        elif module not in module_ids:
            report.add(where, "module '%s' does not match any modules[].id" % module,
                       "use one of the existing module ids (%s) or add that module"
                       % ", ".join(module_ids or ["none defined"]))
        check_ref_list(report, repo, where, step, "trace step", required=True)


# --------------------------------------------------------------------------
# Codemap mode: the focus object (a focused explainer)
# --------------------------------------------------------------------------

MIN_KEEP = 1
MAX_KEEP = 2
MAX_BREAKS = 2
FOCUS_KEYS = ("asked", "target", "callers", "calls", "tests", "keep", "breaks")
FOCUS_NOTE = "focused checks not run"

# What each key of the focus object holds. Used to word the Fix text.
FOCUS_HINTS = {
    "asked": "`focus.asked`: the user's own words for what the video should explain",
    "target": "`focus.target`: {\"name\": a plain name for the focused file or feature, \"refs\": [its code]}",
    "callers": "`focus.callers`: the code that calls the target, at least one, each as {\"what\", \"refs\"}",
    "calls": "`focus.calls`: the code the target calls, each as {\"what\", \"refs\"} (use [] if none)",
    "tests": "`focus.tests`: the tests that cover the target, each as {\"what\": what the test proves, "
             "\"refs\"} (use [] if none)",
    "keep": "`focus.keep`: the %d to %d rules the target enforces, each as {\"rule\", \"refs\"}" % (MIN_KEEP, MAX_KEEP),
    "breaks": "`focus.breaks`: the 0 to %d things that depend on those rules, each as {\"what\", \"refs\"} "
              "(use [] if none)" % MAX_BREAKS,
}

# The text field each focus list entry needs, and what to write in it.
FOCUS_ENTRY_TEXT = {
    "callers": ("what", "the caller, in a few plain words"),
    "calls": ("what", "the code the target calls, in a few plain words"),
    "tests": ("what", "what the test proves, in one short sentence"),
    "keep": ("rule", "the rule the code enforces, in one short sentence"),
    "breaks": ("what", "what depends on the rule and breaks if it changes, in one short sentence"),
}

# (key, fewest entries, most entries or None for no limit)
FOCUS_LISTS = (("callers", 1, None), ("calls", 0, None), ("tests", 0, None),
               ("keep", MIN_KEEP, MAX_KEEP), ("breaks", 0, MAX_BREAKS))

FOCUS_FORM = ("make 'focus' an object with %s for a focused video, or null for a whole-repo tour"
              % ", ".join("'%s'" % key for key in FOCUS_KEYS))


def focus_target_files(data: Any) -> Optional[Set[str]]:
    """The normalised 'file' values of focus.target.refs; None when 'focus' is not an object."""
    focus = data.get("focus") if isinstance(data, dict) else None
    if not isinstance(focus, dict):
        return None
    target = focus.get("target")
    refs = target.get("refs") if isinstance(target, dict) else None
    files = set()  # type: Set[str]
    for item in refs if isinstance(refs, list) else []:
        if isinstance(item, dict) and isinstance(item.get("file"), str) and item["file"].strip():
            files.add(normal_path(item["file"]))
    return files


def check_focus(report: Report, repo: str, data: Dict[str, Any]) -> None:
    """A focus object: every key present and well formed, the trace runs through it, start_here opens on it.

    'focus' may also be null (a whole-repo tour) or text (an older code map): text gets a note, no checks.
    """
    focus = data.get("focus")
    if focus is None:
        return
    if isinstance(focus, str):
        if focus.strip():
            report.focus_note = FOCUS_NOTE
        return
    if not isinstance(focus, dict):
        report.add("focus", "'focus' must be an object, a string or null, got %s" % type(focus).__name__, FOCUS_FORM)
        return
    for key in FOCUS_KEYS:
        if key not in focus:
            report.add("focus", "missing required key 'focus.%s'" % key, "add " + FOCUS_HINTS[key])
    if "asked" in focus:
        asked = focus["asked"]
        if not isinstance(asked, str) or not asked.strip():
            report.add("focus.asked", "'focus.asked' must be a non-empty string", "set " + FOCUS_HINTS["asked"])
    if "target" in focus:
        check_focus_target(report, repo, focus["target"])
    for key, fewest, most in FOCUS_LISTS:
        if key in focus:
            check_focus_list(report, repo, key, focus[key], fewest, most)
    # Never steer the trace or start_here towards a file that must not be read; its ref already failed.
    files = set(path for path in focus_target_files(data) or set() if not excluded_by_name(path))
    if files:  # with no usable target refs, the problem above is the one to fix first
        check_focus_trace(report, data.get("trace"), files)
        check_focus_start_here(report, data.get("start_here"), files)


def check_focus_target(report: Report, repo: str, target: Any) -> None:
    if not isinstance(target, dict):
        report.add("focus.target", "'focus.target' must be an object", "set " + FOCUS_HINTS["target"])
        return
    name = target.get("name")
    if not isinstance(name, str) or not name.strip():
        report.add("focus.target", "'focus.target.name' must be a non-empty string",
                   "set 'name' to a plain name for the focused file or feature, for example \"the checkout handler\"")
    check_ref_list(report, repo, "focus.target", target, "focus.target", required=True)


def check_focus_list(report: Report, repo: str, key: str, value: Any, fewest: int, most: Optional[int]) -> None:
    where = "focus.%s" % key
    if not isinstance(value, list):
        report.add(where, "'%s' must be a list" % where, "set " + FOCUS_HINTS[key])
        return
    if most is not None and not fewest <= len(value) <= most:
        report.add(where, "'%s' has %d entries; a focused tour needs %d to %d" % (where, len(value), fewest, most),
                   "set " + FOCUS_HINTS[key])
    elif fewest and not value:
        report.add(where, "'%s' is empty" % where, "add " + FOCUS_HINTS[key])
    field, meaning = FOCUS_ENTRY_TEXT[key]
    for i, entry in enumerate(value):
        entry_where = "%s[%d]" % (where, i)
        if not isinstance(entry, dict):
            report.add(entry_where, "a %s entry must be an object" % where,
                       'write it as {"%s": "...", "refs": [...]}' % field)
            continue
        text = entry.get(field)
        if not isinstance(text, str) or not text.strip():
            report.add(entry_where, "entry has no non-empty '%s'" % field, "set '%s' to %s" % (field, meaning))
        check_ref_list(report, repo, entry_where, entry, "%s entry" % where, required=True)


def cites_target(step: Any, files: Set[str]) -> bool:
    """True when a trace step has at least one ref in a focus target file."""
    refs = step.get("refs") if isinstance(step, dict) else None
    return isinstance(refs, list) and any(
        isinstance(item, dict) and isinstance(item.get("file"), str) and normal_path(item["file"]) in files
        for item in refs)


def check_focus_trace(report: Report, trace: Any, files: Set[str]) -> None:
    """The trace rule: every middle step cites the target; a 1- or 2-step trace cites it at least once."""
    steps = trace.get("steps") if isinstance(trace, dict) else None
    if not isinstance(steps, list) or not steps:
        return  # check_trace has already reported it
    shown = ", ".join(sorted(files))
    if len(steps) <= 2:
        if not any(cites_target(step, files) for step in steps):
            report.add("trace.steps", "no step cites a focus target file (%s)" % shown,
                       "a focused trace runs through the target: add a ref into %s to at least one step" % shown)
        return
    for i in range(1, len(steps) - 1):
        if not cites_target(steps[i], files):
            report.add("trace.steps[%d]" % i, "this middle step cites no focus target file (%s)" % shown,
                       "a focused trace runs through the target: add a ref into %s to this step (it may also "
                       "cite a neighbour), or trace a request that passes through the target" % shown)


def check_focus_start_here(report: Report, start_here: Any, files: Set[str]) -> None:
    """start_here[0].file must be a focus target file."""
    if not isinstance(start_here, list) or not start_here:
        return  # the start_here checks have already reported it
    first = start_here[0]
    if not isinstance(first, dict) or not isinstance(first.get("file"), str) or not first["file"].strip():
        return
    if normal_path(first["file"]) not in files:
        shown = ", ".join(sorted(files))
        report.add("start_here[0]", "'%s' is not a focus target file (%s)" % (first["file"], shown),
                   "put a focus target file first in start_here (%s): a focused video sends the reader "
                   "to the focused code first" % shown)


# --------------------------------------------------------------------------
# Mode: plan
# --------------------------------------------------------------------------

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
REFS_LINE = re.compile(r"^\s*[-*]\s+refs\s*:\s*(.*?)\s*$", re.IGNORECASE)
DURATION_LINE = re.compile(r"^\s*[-*]\s+duration\s*:\s*(.*?)\s*$", re.IGNORECASE)
DURATION_VALUE = re.compile(r"^(\d+(?:\.\d+)?)\s*s?$", re.IGNORECASE)
DURATION_FIX = "add `- duration: <seconds> s` estimated as words / 2.9 + 0.8"


FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


class PlanParts:
    """What split_plan found in a plan file."""

    def __init__(self) -> None:
        self.found_storyboard = False
        self.scenes = []  # type: List[Tuple[str, List[str]]]  # (scene id, body lines)
        self.narration = None  # type: Optional[List[Tuple[str, str]]]  # (scene id, line); None = no section
        self.open_fence = None  # type: Optional[int]  # line a never-closed fence opened on
        self.header = []  # type: List[str]  # lines above the first '##' section
        self.visual_map = None  # type: Optional[List[str]]  # the '## Visual map' lines; None = no section
        self.visual_map_after_storyboard = False  # the Visual map section opened after '## Storyboard'


NARRATION_LINE = re.compile(r"^(\S+):\s*(.*?)\s*$")


def split_plan(text: str) -> PlanParts:
    """Split a plan into its header, Visual map, Storyboard scenes and Narration section.

    Lines inside fenced code blocks are ignored entirely. A fence is closed by
    a line of the same marker character, at least as long as the opening one.
    Narration lines are written '<scene-id>: <line>', one per line.
    """
    parts = PlanParts()
    section = ""
    fence = None  # type: Optional[str]
    fence_line = 0
    current = None  # type: Optional[Tuple[str, List[str]]]
    for number, line in enumerate(text.splitlines(), start=1):
        marker = FENCE.match(line)
        if fence is not None:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence) \
                    and not line.strip().strip(fence[0]):
                fence = None
            continue
        if marker:
            fence = marker.group(1)
            fence_line = number
            continue
        heading = HEADING.match(line)
        if heading:
            level, title = len(heading.group(1)), heading.group(2)
            if level <= 3:
                current = None
            if level <= 2:
                section = title.lower() if level == 2 else ""
                if section == "storyboard":
                    parts.found_storyboard = True
                if section == "narration" and parts.narration is None:
                    parts.narration = []
                if section == "visual map" and parts.visual_map is None:
                    parts.visual_map = []
                    parts.visual_map_after_storyboard = parts.found_storyboard
            elif level == 3 and section == "storyboard" and title:
                current = (title, [])
                parts.scenes.append(current)
            if level <= 3:
                continue
        if section == "":
            parts.header.append(line)
        elif section == "storyboard" and current is not None:
            current[1].append(line)
        elif section == "visual map" and parts.visual_map is not None:
            parts.visual_map.append(line)
        elif section == "narration" and parts.narration is not None and line.strip():
            match = NARRATION_LINE.match(line.strip())
            if match:
                parts.narration.append((match.group(1), match.group(2)))
    parts.open_fence = fence_line if fence is not None else None
    return parts


def run_plan(path: str, repo: str, music_dir: str) -> Report:
    report = Report()
    label = os.path.basename(path)
    text = load_text(report, path)
    if text is None:
        return report
    parts = split_plan(text)
    codemap = load_codemap(report, os.path.dirname(os.path.abspath(path)))
    grounding = grounding_ranges(codemap) if codemap is not None else None
    module_ids = codemap_module_ids(codemap)
    if module_ids is None:
        report.coverage_note = "part coverage not checked"
    if parts.open_fence is not None:
        report.add(label, "the code fence opened on line %d is never closed, so everything after it is ignored"
                   % parts.open_fence, "add a closing fence line (the same ``` or ~~~ marker) after the code")
    if not parts.found_storyboard:
        report.add(label, "there is no '## Storyboard' section",
                   "add a '## Storyboard' heading, then one '### <scene-id>' block per scene")
        return report
    if not parts.scenes:
        report.add(label, "the Storyboard section has no scenes",
                   "add one '### <scene-id>' heading per scene, each followed by a bullet list including 'refs:'")
        return report
    seen = set()  # type: set
    spoken = []  # type: List[Tuple[str, str]]
    for scene_id, body in parts.scenes:
        where = "scene %s" % scene_id
        if scene_id in seen:
            report.add(where, "duplicate scene id '%s'" % scene_id,
                       "give every scene its own unique id; voice files are named after it")
        seen.add(scene_id)
        spoken.append((scene_id, check_scene(report, repo, where, body, grounding)))
    check_narration_section(report, spoken, parts.narration)
    check_header(report, parts.header, music_dir)
    kind = check_kind(report, parts.header, codemap)
    check_visual_map(report, label, parts.visual_map, module_ids, parts.visual_map_after_storyboard)
    if kind == "focused":
        check_keep_scene(report, parts.scenes, codemap)
    return report


TARGET_LINE = re.compile(r"^\s*(?:[-*]\s+)?target duration\s*:\s*(.*?)\s*$", re.IGNORECASE)
APPROVAL_LINE = re.compile(r"^\s*(?:[-*]\s+)?approval\s*:\s*(.*?)\s*$", re.IGNORECASE)
APPROVED_VALUE = re.compile(r"^approved by user on (\d{4})-(\d{2})-(\d{2})$", re.IGNORECASE)
SKIPPED_VALUE = re.compile(r"^skipped \(--yes\)$", re.IGNORECASE)
TARGET_SHARE = 0.15  # the scenes may add up to the target plus or minus this share


def header_value(header: List[str], pattern: "re.Pattern") -> Optional[str]:
    for line in header:
        match = pattern.match(line)
        if match:
            return match.group(1)
    return None


def valid_date(year: str, month: str, day: str) -> bool:
    try:
        datetime.date(int(year), int(month), int(day))
    except ValueError:
        return False
    return True


def check_header(report: Report, header: List[str], music_dir: str) -> None:
    """The plan header needs a Target duration (the scenes must fit it), a Music line and a recorded Approval."""
    raw = header_value(header, TARGET_LINE)
    number = DURATION_VALUE.match(raw) if raw is not None else None
    if number is None or float(number.group(1)) <= 0:
        report.add("Target duration", "there is no valid 'Target duration:' header line"
                   if raw is None else "the 'Target duration:' value '%s' is not a positive number of seconds" % raw,
                   "add 'Target duration: <seconds> s' to the header at the top of the plan "
                   "(about 60 s by default), then re-run")
    else:
        target = float(number.group(1))
        low, high = target * (1 - TARGET_SHARE), target * (1 + TARGET_SHARE)
        total = report.seconds
        # With an unusable scene duration the total is meaningless; that scene is already reported.
        if report.bad_durations == 0 and not low - 1e-9 <= total <= high + 1e-9:
            gap = plain_number(abs(target - total))
            if total > target:
                fix = "cut about %s s (aim for %s s) by shortening narration or merging scenes" % (gap, plain_number(target))
            else:
                fix = "add about %s s (aim for %s s) by writing more narration or adding scenes" % (gap, plain_number(target))
            report.add("Target duration", "the scenes add up to %s s, outside the allowed %s to %s s "
                       "(15%% around the %s s target)" % (plain_number(total), plain_number(low),
                                                          plain_number(high), plain_number(target)),
                       fix + ", then recompute each scene's duration from its word count")
    check_music(report, header, music_dir)
    approval = header_value(header, APPROVAL_LINE)
    if approval is None:
        report.add("Approval", "there is no 'Approval:' header line",
                   "add 'Approval: pending' to the header at the top of the plan (see the plan template), "
                   "then get the user's approval and record it")
        return
    approved = APPROVED_VALUE.match(approval)
    if not (approved and valid_date(*approved.groups())) and not SKIPPED_VALUE.match(approval):
        report.add("Approval", "approval pending (the 'Approval:' line says '%s')" % approval,
                   "this is expected until the user approves the script: show the user the narration and "
                   "scene list, record their answer as 'Approval: approved by user on YYYY-MM-DD' "
                   "(or 'Approval: skipped (--yes)' if told not to stop), then re-run this check")


MUSIC_LINE = re.compile(r"^\s*(?:[-*]\s+)?music\s*:\s*(.*?)\s*$", re.IGNORECASE)
NO_MUSIC_VALUE = re.compile(r"^none \(--no-music\)$", re.IGNORECASE)
MUSIC_EXTENSIONS = (".mp3", ".ogg", ".wav")
MUSIC_FORMS = "'Music: <file name in <skill-dir>/assets/music/>' or 'Music: none (--no-music)'"


def music_tracks(music_dir: str) -> List[str]:
    """The audio files directly inside the music folder, by exact name; [] when the folder is missing.

    Symlinks never count: a track must be a regular file that really sits in the folder.
    """
    try:
        names = os.listdir(music_dir)
    except OSError:
        return []
    return sorted(name for name in names if not name.startswith(".") and name.lower().endswith(MUSIC_EXTENSIONS)
                  and not os.path.islink(os.path.join(music_dir, name))
                  and os.path.isfile(os.path.join(music_dir, name)))


def check_music(report: Report, header: List[str], music_dir: str) -> None:
    """'Music:' names a bundled track by its exact bare file name, or says 'none (--no-music)'."""
    value = header_value(header, MUSIC_LINE)
    if value is None:
        report.add("Music", "there is no 'Music:' header line",
                   "add %s to the header next to 'Voice:', then re-run" % MUSIC_FORMS)
        return
    if sum(1 for line in header if MUSIC_LINE.match(line)) > 1:
        report.add("Music", "there is more than one 'Music:' header line",
                   "keep exactly one: %s" % MUSIC_FORMS)
        return
    if NO_MUSIC_VALUE.match(value):
        return
    tracks = music_tracks(music_dir)
    if value in tracks:
        return
    if not value:
        what = "the 'Music:' line is empty"
    elif "/" in value or "\\" in value or os.path.isabs(value):
        what = "the 'Music:' value '%s' is a path, not a bare file name" % value
    elif value.lower() in (track.lower() for track in tracks):
        what = "the 'Music:' track '%s' differs in case from the bundled file name" % value
    else:
        what = "the 'Music:' track '%s' is not in the music folder %s" % (value, music_dir)
    if tracks:
        fix = ("write 'Music: <file name>' with one of the bundled tracks, exactly as named (%s), "
               "or 'Music: none (--no-music)'" % ", ".join(tracks))
    else:
        fix = "the music folder has no tracks, so write 'Music: none (--no-music)'"
    report.add("Music", what, fix)


KIND_LINE = re.compile(r"^\s*(?:[-*]\s+)?kind\s*:\s*(.*?)\s*$", re.IGNORECASE)
KIND_VALUES = ("focused", "whole repo")
KIND_FORMS = "'Kind: focused' (a video on one file or feature) or 'Kind: whole repo'"
KEEP_NOTE = "keep scene not checked"


def check_kind(report: Report, header: List[str], codemap: Any) -> Optional[str]:
    """One 'Kind:' line, 'focused' or 'whole repo' in any case, matching the codemap beside the plan.

    A focus object means 'focused'; null, text or no 'focus' key means 'whole repo'. With no usable
    codemap only the form is checked. Returns the value in lower case, or None when the form is wrong.
    """
    value = header_value(header, KIND_LINE)
    if value is None:
        report.add("Kind", "there is no 'Kind:' header line",
                   "add %s to the header next to 'Music:', then re-run" % KIND_FORMS)
        return None
    if sum(1 for line in header if KIND_LINE.match(line)) > 1:
        report.add("Kind", "there is more than one 'Kind:' header line", "keep exactly one: %s" % KIND_FORMS)
        return None
    kind = value.lower()
    if kind not in KIND_VALUES:
        if not value:
            what = "the 'Kind:' line is empty"
        elif " ".join(kind.split()) in KIND_VALUES:  # the output collapses runs of spaces, so say it in words
            what = "the 'Kind:' value has more than one space between its words"
        else:
            what = "the 'Kind:' value '%s' is not 'focused' or 'whole repo'" % value
        report.add("Kind", what, "write %s, with one space between the words" % KIND_FORMS)
        return None
    if not isinstance(codemap, dict):
        return kind
    focus = codemap.get("focus")
    if isinstance(focus, dict) and kind != "focused":
        report.add("Kind", "the 'Kind:' line says '%s' but codemap.json has a focus object" % value,
                   "write 'Kind: focused' to match the codemap, or set 'focus' to null in codemap.json "
                   "for a whole-repo tour (re-run the codemap check)")
    elif not isinstance(focus, dict) and kind == "focused":
        if "focus" not in codemap:
            shown = "no 'focus' key"
        else:
            shown = "'focus' %s" % ("null" if focus is None else "text" if isinstance(focus, str)
                                    else "that is not an object")
        report.add("Kind", "the 'Kind:' line says '%s' but codemap.json has %s" % (value, shown),
                   "write 'Kind: whole repo' to match the codemap, or, for a focused video, fill 'focus' in "
                   "codemap.json as an object (re-run the codemap check)")
    return kind


def keep_ranges(codemap: Any) -> Optional[List[Tuple[str, int, int]]]:
    """(normalised file, start, end) of every usable focus.keep ref; None when 'focus' is not an object.

    Files that must never be read are left out: their codemap ref already fails, and no scene may cite them.
    """
    focus = codemap.get("focus") if isinstance(codemap, dict) else None
    if not isinstance(focus, dict):
        return None
    ranges = []  # type: List[Tuple[str, int, int]]
    keep = focus.get("keep")
    for entry in keep if isinstance(keep, list) else []:
        refs = entry.get("refs") if isinstance(entry, dict) else None
        for item in refs if isinstance(refs, list) else []:
            if isinstance(item, dict) and isinstance(item.get("file"), str) and item["file"].strip() \
                    and is_int(item.get("start")) and is_int(item.get("end")) \
                    and not excluded_by_name(normal_path(item["file"])):
                ranges.append((normal_path(item["file"]), item["start"], item["end"]))
    return ranges


def check_keep_scene(report: Report, scenes: List[Tuple[str, List[str]]], codemap: Any) -> None:
    """A focused plan needs a 'before you change it' scene: a scene ref overlapping a focus.keep ref.

    Same file and overlapping lines; touching the keep range at its edge counts. Without a usable
    codemap (or one whose keep refs are unusable) the summary notes that the keep scene was not checked.
    """
    if not isinstance(codemap, dict):
        report.keep_note = KEEP_NOTE
        return
    ranges = keep_ranges(codemap)
    if ranges is None:
        return  # a codemap without a focus object: check_kind has reported the mismatch
    if not ranges:
        report.keep_note = KEEP_NOTE  # the codemap check reports the unusable keep refs
        return
    for _, body in scenes:
        for line in body:
            match = REFS_LINE.match(line)
            for token in match.group(1).split(",") if match else []:
                parsed = parse_ref_token(token)
                if parsed is None:
                    continue
                file, start, end = normal_path(parsed[0]), parsed[1], parsed[2]
                if any(file == k_file and start <= k_end and end >= k_start for k_file, k_start, k_end in ranges):
                    return
    shown = ", ".join("%s:%d-%d" % r for r in ranges)
    report.add("Storyboard", "no scene cites the code of a focus.keep rule (%s)" % shown,
               "add a 'before you change it' scene whose refs line includes a range overlapping %s, "
               "the code that enforces the rule" % shown)


def load_codemap(report: Report, plan_dir: str) -> Any:
    """Read codemap.json beside the plan; it grounds the scene refs and lists the visual map's parts.

    Returns None when there is no usable codemap, and records why in the report.
    """
    path = os.path.join(plan_dir, "codemap.json")
    if not os.path.isfile(path):
        report.grounding_note = "codemap not found, grounding not checked"
        return None
    text = load_text(report, path)
    data = None  # type: Any
    if text is not None:
        try:
            data = parse_json(text)
        except (ValueError, RecursionError) as exc:
            reason = "nested too deeply" if isinstance(exc, RecursionError) else str(exc)
            report.add("codemap.json", "the codemap.json beside the plan is not valid JSON (%s)" % reason,
                       "fix it (run the codemap check on it) so the scene refs can be compared with it")
    if data is None:
        report.grounding_note = "codemap unreadable, grounding not checked"
    return data


def grounding_ranges(data: Any) -> Dict[str, List[Tuple[int, int]]]:
    """{file: [(start, end)]} for every ref anywhere in the code map."""
    ranges = {}  # type: Dict[str, List[Tuple[int, int]]]
    stack = [data]  # type: List[Any]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            refs = value.get("refs")
            if isinstance(refs, list):
                for item in refs:
                    if isinstance(item, dict) and isinstance(item.get("file"), str) \
                            and is_int(item.get("start")) and is_int(item.get("end")):
                        ranges.setdefault(normal_path(item["file"]), []).append((item["start"], item["end"]))
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return ranges


def codemap_module_ids(data: Any) -> Optional[List[str]]:
    """The code map's module ids, in order; None when there is no code map or it lists no usable ids."""
    modules = data.get("modules") if isinstance(data, dict) else None
    if not isinstance(modules, list):
        return None
    ids = []  # type: List[str]
    for module in modules:
        if isinstance(module, dict) and isinstance(module.get("id"), str) and module["id"].strip() \
                and module["id"].strip() not in ids:
            ids.append(module["id"].strip())
    return ids or None


def normal_path(file: str) -> str:
    return os.path.normpath(file.strip()).replace("\\", "/")


def check_grounded(report: Report, where: str, token: str, parsed: Tuple[str, int, int],
                   grounding: Dict[str, List[Tuple[int, int]]]) -> None:
    """A scene ref must lie inside one code map ref of the same file."""
    file, start, end = parsed
    known = grounding.get(normal_path(file), [])
    if any(r_start <= start and end <= r_end for r_start, r_end in known):
        return
    listed = ", ".join("%d-%d" % r for r in sorted(set(known)))
    hint = listed if listed else ("none: cite a file the code map has refs for, "
                                  "or add refs for this file to codemap.json first")
    report.add(where, "ref '%s' is not inside any code map ref for %s" % (token, file),
               "use a range inside the code map's refs for %s (%s)" % (file, hint))


ESTIMATE_TOLERANCE = 0.5
QUOTE_PAIRS = {'"': '"', "'": "'", "\u201c": "\u201d", "\u2018": "\u2019"}
NARRATION_BULLET = re.compile(r"^\s*[-*]\s+narration\s*:\s*(.*?)\s*$", re.IGNORECASE)
NARRATION_FIX = "write the line the voice says (about 19 words) in the '- narration:' bullet"


def strip_quotes(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and QUOTE_PAIRS.get(text[0]) == text[-1]:
        text = text[1:-1].strip()
    return text


def estimate_seconds(words: int) -> float:
    """Estimated spoken length: words / 2.9 + 0.8, rounded to the nearest 0.5 s."""
    return math.floor((words / 2.9 + 0.8) * 2 + 0.5) / 2


def plain_number(value: float) -> str:
    text = "%.1f" % value
    return text[:-2] if text.endswith(".0") else text


def check_duration(report: Report, where: str, body: List[str], words: int) -> None:
    """A scene needs a '- duration:' bullet: positive seconds, within 0.5 s of the narration's estimate."""
    for line in body:
        match = DURATION_LINE.match(line)
        if not match:
            continue
        value = DURATION_VALUE.match(match.group(1))
        if not value or float(value.group(1)) <= 0:
            report.bad_durations += 1
            report.add(where, "the duration '%s' is not a positive number of seconds" % match.group(1),
                       DURATION_FIX)
            return
        declared = float(value.group(1))
        report.seconds += declared
        expected = estimate_seconds(words)
        if words and abs(declared - expected) > ESTIMATE_TOLERANCE + 1e-9:
            report.add(where, "declared duration %s differs from the estimate for this narration "
                       "(%d words, about %s s) by more than 0.5 s" % (match.group(1), words, plain_number(expected)),
                       "set '- duration: %s s' (words / 2.9 + 0.8, rounded to the nearest 0.5 s), "
                       "or change the narration to fit the duration" % plain_number(expected))
        return
    report.bad_durations += 1
    report.add(where, "the scene has no 'duration:' line", DURATION_FIX)


def check_narration_bullet(report: Report, where: str, body: List[str]) -> str:
    """Return the scene's narration (quotes stripped, '' if missing or empty), reporting problems."""
    for line in body:
        match = NARRATION_BULLET.match(line)
        if match:
            said = strip_quotes(match.group(1))
            if not said:
                report.add(where, "the narration is empty", NARRATION_FIX)
            return said
    report.add(where, "the scene has no 'narration:' line", NARRATION_FIX)
    return ""


def check_narration_section(report: Report, spoken: List[Tuple[str, str]],
                            section: Optional[List[Tuple[str, str]]]) -> None:
    """The '## Narration' section must repeat every scene's narration word for word, in order."""
    if section is None:
        report.add("Narration", "there is no '## Narration' section",
                   "add a '## Narration' section before '## Storyboard' with one line per scene, written "
                   "'<scene-id>: <narration>', each matching the scene's '- narration:' bullet word for word")
        return
    if len(section) != len(spoken):
        report.add("Narration", "the Narration section has %d lines but the Storyboard has %s"
                   % (len(section), count_noun(len(spoken), "scene", "scenes")),
                   "give every scene exactly one '<scene-id>: <narration>' line in the Narration section, "
                   "in scene order")
    for index, ((scene_id, said), (line_id, line)) in enumerate(zip(spoken, section), start=1):
        where = "scene %s" % scene_id
        if line_id != scene_id:
            report.add(where, "Narration line %d is for '%s' but scene %d is '%s'" % (index, line_id, index, scene_id),
                       "put the Narration lines in scene order, one per scene")
            return
        shown, wanted = strip_quotes(line).split(), said.split()
        if shown != wanted:
            position = next((i for i in range(max(len(shown), len(wanted)))
                             if i >= len(shown) or i >= len(wanted) or shown[i] != wanted[i]), 0) + 1
            report.add(where, "the Narration line differs at word %d from the scene's narration bullet: "
                       "the Narration section has %s but the storyboard has %s"
                       % (position, clip(" ".join(shown)), clip(" ".join(wanted))),
                       "make the two say exactly the same words; change them together")
            return


MAX_SNIPPET_LINES = 12
SCREEN_REF = re.compile(r"\b(snippet|command)\s+([^\s;,]+)", re.IGNORECASE)


def screen_refs(body: List[str]) -> List[Tuple[str, str, Tuple[str, int, int]]]:
    """(kind, ref as written, parsed ref) for each 'snippet <ref>' / 'command <ref>' in the scene's on-screen bullets."""
    found = []  # type: List[Tuple[str, str, Tuple[str, int, int]]]
    for line in body:
        on_screen = ON_SCREEN_LINE.match(line)
        for match in SCREEN_REF.finditer(on_screen.group(1) if on_screen else ""):
            token = match.group(2).rstrip(".,;:)")
            parsed = parse_ref_token(token)
            if parsed:
                found.append((match.group(1).lower(), token, parsed))
    return found


def check_on_screen(report: Report, where: str, body: List[str]) -> None:
    """Every snippet/command named on screen must be on the refs line; a snippet shows at most 12 lines."""
    listed = set()  # type: set
    for line in body:
        match = REFS_LINE.match(line)
        if match:
            for token in match.group(1).split(","):
                parsed = parse_ref_token(token)
                if parsed:
                    listed.add((normal_path(parsed[0]), parsed[1], parsed[2]))
    for kind, token, (file, start, end) in screen_refs(body):
        if (normal_path(file), start, end) not in listed:
            report.add(where, "on-screen %s %s is not on the refs line" % (kind, token),
                       "add %s to the scene's refs line so it is grounded and checked" % token)
        if kind == "snippet" and end >= start and end - start + 1 > MAX_SNIPPET_LINES:
            report.add(where, "snippet %s is %d lines; at most %d" % (token, end - start + 1, MAX_SNIPPET_LINES),
                       "pick a sub-range of at most %d lines inside the map ref" % MAX_SNIPPET_LINES)


MOTION_LINE = re.compile(r"^\s*[-*]\s+motion\s*:\s*(.*?)\s*$", re.IGNORECASE)
MOTION_FIX = "write '- motion: <what moves and when, in words; never code or a registry item name>'"


def check_motion(report: Report, where: str, body: List[str]) -> None:
    """A scene needs a non-empty '- motion:' bullet."""
    for line in body:
        match = MOTION_LINE.match(line)
        if match:
            if not strip_quotes(match.group(1)):
                report.add(where, "the motion line is empty", MOTION_FIX)
            return
    report.add(where, "the scene has no 'motion:' line", MOTION_FIX + " in the scene")


def check_scene(report: Report, repo: str, where: str, body: List[str],
                grounding: Optional[Dict[str, List[Tuple[int, int]]]]) -> str:
    """Check one storyboard scene; return its narration text."""
    report.scenes += 1
    said = check_narration_bullet(report, where, body)
    check_duration(report, where, body, len(said.split()))
    check_on_screen(report, where, body)
    check_motion(report, where, body)
    check_scene_refs(report, repo, where, body, grounding)
    return said


def check_scene_refs(report: Report, repo: str, where: str, body: List[str],
                     grounding: Optional[Dict[str, List[Tuple[int, int]]]]) -> None:
    tokens = []  # type: List[str]
    seen_refs_line = False
    for line in body:
        match = REFS_LINE.match(line)
        if match:
            seen_refs_line = True
            tokens.extend(t.strip() for t in match.group(1).split(",") if t.strip())
    if not seen_refs_line:
        report.add(where, "the scene has no 'refs:' line",
                   "add a bullet like '- refs: src/app.py:12-40' naming the code this scene relies on")
        return
    if not tokens:
        report.add(where, "the 'refs:' line has no refs",
                   "list at least one ref, for example '- refs: src/app.py:12-40'")
        return
    for token in tokens:
        report.checked += 1
        parsed = parse_ref_token(token)
        if parsed is None:
            report.problems.append(malformed_ref(where, token))
            continue
        problem, _ = check_ref(repo, *parsed)
        if problem:
            report.add(where, "ref '%s': %s" % (token, problem[0]), problem[1])
        elif grounding is not None:
            check_grounded(report, where, token, parsed, grounding)


LAYOUTS = ("flow", "layers", "hub", "ring")
LAYOUT_LINE = re.compile(r"^\s*layout\s*:\s*(.*?)\s*$", re.IGNORECASE)
LAYOUT_VALUE = re.compile(r"^([A-Za-z]+)(.*)$")  # the layout name, then the rest of the line
LAYOUT_REASON = re.compile(r"^\s+-\s+[^\s-]")  # ' - ' then the reason: whitespace on both sides of one hyphen
LAYOUT_FORM = "'Layout: flow - <one sentence on why, from how the parts call each other>'"
PART_BULLET = re.compile(r"^\s*[-*]\s+(.*?)\s*$")
PART_ID = re.compile(r"^([^:]*?)\s*:\s*(.*)$")
PART_COLOUR = re.compile(r"\bcolou?r\b\s*([^,\s]*)", re.IGNORECASE)
PART_ICON = re.compile(r"\bicon\b\s*([^,]*)", re.IGNORECASE)
HEX_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
PART_FORM = "'- <module id>: colour #rrggbb, icon <one or two words>'"


def check_visual_map(report: Report, label: str, lines: Optional[List[str]],
                     module_ids: Optional[List[str]], after_storyboard: bool = False) -> None:
    """The Visual map sits before the Storyboard, has a Layout line and one part line per code map module,
    each with its own colour."""
    if lines is None:
        report.add(label, "there is no '## Visual map' section",
                   "add a '## Visual map' section before '## Storyboard': a line %s (the layout is flow, layers, "
                   "hub or ring), then one line per code map module written %s" % (LAYOUT_FORM, PART_FORM))
        return
    where = "Visual map"
    if after_storyboard:
        report.add(where, "the '## Visual map' section comes after '## Storyboard'",
                   "move the whole '## Visual map' section so it sits before '## Storyboard'")
    layout = None  # type: Optional[str]
    colours = {}  # type: Dict[str, str]  # lowercased colour -> the part that has it
    listed = []  # type: List[str]
    layouts = 0  # Layout lines after the first
    for line in lines:
        match = LAYOUT_LINE.match(line)
        if match:
            if layout is None:
                layout = match.group(1)
            else:
                layouts += 1
            continue
        bullet = PART_BULLET.match(line)
        if bullet:
            part = check_part_line(report, where, bullet.group(1), colours)
            if part is not None:
                if part in listed:
                    report.add(where, "part '%s' is listed twice" % part, "keep one line per code map module")
                else:
                    listed.append(part)
    if layouts:
        report.add(where, "there is more than one 'Layout:' line", "keep exactly one: %s" % LAYOUT_FORM)
    check_layout(report, where, layout)
    if module_ids is None:
        return
    for module_id in module_ids:
        if module_id not in listed:
            report.add(where, "code map module '%s' has no visual map line" % module_id,
                       "add '- %s: colour #rrggbb, icon <one or two words>' to the Visual map" % module_id)
    for part in listed:
        if part not in module_ids:
            report.add(where, "part '%s' is not a module id in codemap.json" % part,
                       "use the module ids from codemap.json (%s), or remove the line" % ", ".join(module_ids))


def check_layout(report: Report, where: str, layout: Optional[str]) -> None:
    if layout is None:
        report.add(where, "there is no 'Layout:' line",
                   "start the Visual map with %s (the layout is flow, layers, hub or ring)" % LAYOUT_FORM)
        return
    match = LAYOUT_VALUE.match(layout)
    if not match or match.group(1).lower() not in LAYOUTS:
        report.add(where, "the layout '%s' is not flow, layers, hub or ring" % layout,
                   "write %s, with flow, layers, hub or ring as the layout" % LAYOUT_FORM)
        return
    name, rest = match.group(1).lower(), match.group(2)
    fix = "write 'Layout: %s - <one sentence on why, from how the parts call each other>'" % name
    if rest.strip() in ("", "-"):
        report.add(where, "the layout '%s' has no reason" % layout, fix)
    elif not LAYOUT_REASON.match(rest):
        report.add(where, "the layout '%s' does not separate its reason with ' - ' (a hyphen with a space "
                   "on each side)" % layout, fix)


def check_part_line(report: Report, where: str, text: str, colours: Dict[str, str]) -> Optional[str]:
    """Check one '- <module id>: colour #rrggbb, icon <shape>' line; return its module id, or None."""
    match = PART_ID.match(text)
    if not match or not match.group(1):
        report.add(where, "the line %s is not a part line" % clip(text), "write each part as %s" % PART_FORM)
        return None
    part, rest = match.group(1), match.group(2)
    colour = PART_COLOUR.search(rest)
    if colour is None or not HEX_COLOUR.match(colour.group(1)):
        report.add(where, "part '%s' has no colour" % part if colour is None or not colour.group(1)
                   else "part '%s' has colour '%s', not #rrggbb" % (part, colour.group(1)),
                   "give it a colour written 'colour #rrggbb', as in %s" % PART_FORM)
    else:
        key = colour.group(1).lower()
        if key in colours:
            report.add(where, "parts '%s' and '%s' share colour %s" % (colours[key], part, key),
                       "give every part its own colour (#rrggbb, compared ignoring case)")
        else:
            colours[key] = part
    icon = PART_ICON.search(rest)
    words = icon.group(1).split() if icon else []
    if not words:
        report.add(where, "part '%s' has no icon" % part,
                   "name the drawn shape in one or two words, as in %s" % PART_FORM)
    elif len(words) > 2:
        report.add(where, "part '%s' has icon '%s' (%d words); at most two" % (part, " ".join(words), len(words)),
                   "name the drawn shape in one or two words, as in %s" % PART_FORM)
    return part


# --------------------------------------------------------------------------
# Mode: composition
# --------------------------------------------------------------------------

class Capture:
    """An open marked element whose text is being collected."""

    def __init__(self, tag: str, ref_text: str, line: int) -> None:
        self.tag = tag
        self.ref_text = ref_text
        self.line = line
        self.depth = 1
        self.parts = []  # type: List[str]


class Found:
    """One thing the parser found: a marked element, or a marking that cannot be checked."""

    def __init__(self, line: int, ref_text: Optional[str], text: str = "",
                 error: Optional[Tuple[str, str]] = None) -> None:
        self.line = line
        self.ref_text = ref_text  # None when this is not a marked element
        self.text = text
        self.error = error  # (what, fix) when the marking itself is wrong


# The attribute as written in markup, or its dataset form (dataset.tourRef).
SCRIPT_MENTION = re.compile(r"data-tour-ref|tourref", re.IGNORECASE)

SCRIPT_FIX = ("put the code in static HTML (for example a <pre> element) and mark that element; "
              "snippets built by a script cannot be checked against the repo")


class MarkedElementParser(HTMLParser):
    """Collects the text of every element carrying a data-tour-ref attribute."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.active = []  # type: List[Capture]
        self.found = []  # type: List[Found]
        self.raw_tag = None  # type: Optional[str]  # set while inside <script> or <style>

    def _open(self, tag: str, attrs: List[Tuple[str, Optional[str]]], void: bool) -> None:
        if tag == "br":
            self._text("\n")
        if not void:
            for cap in self.active:
                if cap.tag == tag:
                    cap.depth += 1
        line = self.getpos()[0]
        for name, value in attrs:
            if name == "data-tour-ref":
                if tag in RAW_TEXT_TAGS:
                    self.found.append(Found(line, value or "", error=(
                        "a <%s> element cannot be marked with data-tour-ref" % tag, SCRIPT_FIX)))
                else:
                    cap = Capture(tag, value or "", line)
                    if void:
                        self._finish(cap)
                    else:
                        self.active.append(cap)
                break
        if tag in RAW_TEXT_TAGS and not void:
            self.raw_tag = tag

    def _finish(self, cap: Capture) -> None:
        self.found.append(Found(cap.line, cap.ref_text, "".join(cap.parts)))

    def _text(self, text: str) -> None:
        for cap in self.active:
            cap.parts.append(text)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        self._open(tag, attrs, tag in VOID_TAGS)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        # Browsers ignore the "/" on a non-void tag and open the element anyway.
        self._open(tag, attrs, tag in VOID_TAGS)

    def handle_endtag(self, tag: str) -> None:
        if tag == "br":
            self._text("\n")  # a stray </br> is treated as <br> by browsers
        if tag in VOID_TAGS:
            return
        if tag == self.raw_tag:
            self.raw_tag = None
        for cap in list(self.active):
            if cap.tag == tag:
                cap.depth -= 1
                if cap.depth == 0:
                    self.active.remove(cap)
                    self._finish(cap)

    def handle_data(self, data: str) -> None:
        if self.raw_tag is None:
            self._text(data)
        elif self.raw_tag == "script":
            hit = SCRIPT_MENTION.search(data)
            if hit:
                line = self.getpos()[0] + data.count("\n", 0, hit.start())
                self.found.append(Found(line, None, error=(
                    "the text of a <script> element mentions data-tour-ref, so a marked snippet "
                    "is probably built by script", SCRIPT_FIX)))

    def parse_html_declaration(self, i: int) -> int:
        # Older Pythons raise on a '<![foo]>' section and newer ones accept it (as a declaration or a
        # comment); refuse it on every version. CDATA sections are left to the parser.
        if self.rawdata.startswith("<![", i) and self.rawdata[i:i + 9].upper() != "<![CDATA[":
            raise ValueError("unsupported marked section")
        return super().parse_html_declaration(i)

    def finish(self) -> List[Found]:
        """Close the parse; elements never closed keep the text seen so far."""
        self.close()
        for cap in self.active:
            self._finish(cap)
        self.active = []
        return sorted(self.found, key=lambda item: item.line)


def find_html_files(root: str) -> List[str]:
    found = []  # type: List[str]
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != "node_modules" and not d.startswith("."))
        for name in sorted(files):
            if name.lower().endswith(".html"):
                found.append(os.path.join(current, name))
    return found


def normalise_lines(text: str) -> Tuple[List[str], int]:
    """Strip every line, drop blank lines at both ends.

    Returns (lines, number_of_leading_blank_lines_dropped).
    """
    lines = [line.strip() for line in text.splitlines()]
    lead = 0
    while lead < len(lines) and not lines[lead]:
        lead += 1
    lines = lines[lead:]
    while lines and not lines[-1]:
        lines.pop()
    return lines, lead


def clip(text: Optional[str]) -> str:
    if text is None:
        return "(no line)"
    if len(text) > MAX_SNIPPET_WIDTH:
        text = text[:MAX_SNIPPET_WIDTH - 3] + "..."
    return '"%s"' % text


def compare_snippet(element_text: str, file_lines: List[str], file: str,
                    start: int, end: int) -> Optional[Tuple[str, str]]:
    """Compare element text with lines start..end of the file.

    Returns None if equal, else (what, fix).
    """
    shown, _ = normalise_lines(element_text)
    wanted, lead = normalise_lines("\n".join(file_lines[start - 1:end]))
    if shown == wanted:
        return None
    for i in range(max(len(shown), len(wanted))):
        got = shown[i] if i < len(shown) else None
        want = wanted[i] if i < len(wanted) else None
        if got != want:
            relative = lead + i + 1
            what = ("element text differs from the file at line %d of %d-%d (file line %d): "
                    "element has %s but the file has %s"
                    % (relative, start, end, start + relative - 1, clip(got), clip(want)))
            return what, "copy lines %d-%d of %s verbatim into the element" % (start, end, file)
    return None


ON_SCREEN_LINE = re.compile(r"^\s*[-*]\s+on screen\s*:\s*(.*?)\s*$", re.IGNORECASE)
RefKey = Tuple[str, int, int]


def load_planned_snippets(report: Report, plan_path: str) -> Optional[List[Tuple[str, str, RefKey, str]]]:
    """Read '(scene id, ref as written, normalised ref, kind)' for every 'snippet <ref>' or
    'command <ref>' in an 'on screen' bullet.

    Returns None when the plan cannot be used, and records why in the report.
    """
    if not os.path.isfile(plan_path):
        report.plan_note = "plan not found, snippets not cross-checked"
        return None
    text = load_text(report, plan_path)
    parts = split_plan(text) if text is not None else None
    if parts is not None and not parts.scenes:
        report.add(os.path.basename(plan_path), "the plan beside the composition has no storyboard scenes, "
                   "so the snippets cannot be cross-checked",
                   "run the plan check on it and fix it, then re-run this check")
    if parts is None or not parts.scenes:
        report.plan_note = "plan unreadable, snippets not cross-checked"
        return None
    planned = []  # type: List[Tuple[str, str, RefKey, str]]
    for scene_id, body in parts.scenes:
        for kind, token, parsed in screen_refs(body):
            planned.append((scene_id, token, (normal_path(parsed[0]), parsed[1], parsed[2]), kind))
    return planned


def run_composition(path: str, repo: str) -> Report:
    report = Report()
    plan_path = os.path.join(os.path.dirname(os.path.abspath(path)), "tour-plan.md")
    planned = load_planned_snippets(report, plan_path)
    planned_keys = {item[2] for item in planned} if planned is not None else set()
    shown = set()  # type: set
    for html_path in find_html_files(path):
        rel_html = os.path.relpath(html_path, path).replace(os.sep, "/")
        try:
            with open(html_path, "r", encoding="utf-8-sig", errors="replace") as handle:
                source = handle.read()
        except OSError as exc:
            report.add(rel_html, "cannot read the file (%s)" % (exc.strerror or exc),
                       "check the file's permissions and try again")
            continue
        parser = MarkedElementParser()
        try:
            parser.feed(source)
            found = parser.finish()
        except Exception:  # the parser raises on some markup (for example '<![foo]>', see parse_html_declaration)
            report.add("%s:%d" % (rel_html, parser.getpos()[0]),
                       "cannot parse the HTML near line %d (unsupported markup, for example a '<![...]>' section)"
                       % parser.getpos()[0],
                       "remove or rewrite that markup (code belongs in a plain <pre> element) and re-run")
            continue
        for item in found:
            where = "%s:%d" % (rel_html, item.line)
            if item.ref_text is not None:
                report.checked += 1
            if item.error:
                report.add(where, item.error[0], item.error[1])
                continue
            check_marked_element(report, repo, where, item)
            parsed = parse_ref_token(item.ref_text or "")
            if parsed:
                key = (normal_path(parsed[0]), parsed[1], parsed[2])
                shown.add(key)
                if planned is not None and key not in planned_keys:
                    report.add(where, "code %s is not in the plan" % item.ref_text,
                               "show only planned snippets; change the plan (and get approval) or remove this code")
    for scene_id, token, key, kind in planned or []:
        if kind == "snippet" and key not in shown:
            file = parse_ref_token(token)[0]  # type: ignore[index]
            report.add("scene %s" % scene_id,
                       'planned snippet %s is not on screen (no element with data-tour-ref="%s")' % (token, token),
                       'copy lines %d-%d of %s into the scene\'s code element and mark it data-tour-ref="%s"'
                       % (key[1], key[2], file, token))
    return report


def check_marked_element(report: Report, repo: str, where: str, item: Found) -> None:
    parsed = parse_ref_token(item.ref_text or "")
    if parsed is None:
        report.problems.append(malformed_ref(where, item.ref_text or ""))
        return
    file, start, end = parsed
    if end >= start and end - start + 1 > MAX_SNIPPET_LINES:
        report.add(where, "code %s is %d lines; at most %d" % (item.ref_text, end - start + 1, MAX_SNIPPET_LINES),
                   "show at most %d lines per snippet: pick a sub-range of at most %d lines (and update the plan)"
                   % (MAX_SNIPPET_LINES, MAX_SNIPPET_LINES))
        return
    problem, lines = check_ref(repo, file, start, end)
    if problem:
        report.add(where, problem[0], problem[1])
        return
    mismatch = compare_snippet(item.text, lines, file, start, end)
    if mismatch:
        report.add(where, mismatch[0], mismatch[1])


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

# run_plan also takes the music folder, so main() calls it directly; its entry here names the mode.
MODES = {"codemap": run_codemap, "plan": run_plan, "composition": run_composition}
DEFAULT_MUSIC_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  os.pardir, "assets", "music"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="check_refs.py",
        description="Check that file and line references in a tour match the repo.",
    )
    parser.add_argument("mode", choices=sorted(MODES),
                        help="codemap <codemap.json>, plan <tour-plan.md> or composition <dir>")
    parser.add_argument("path", help="the file (or directory, for composition) to check")
    parser.add_argument("--repo", default=None,
                        help="repo root that refs are relative to (default: current directory)")
    parser.add_argument("--music-dir", default=DEFAULT_MUSIC_DIR,
                        help="plan mode: the folder a 'Music:' track must be in "
                             "(default: the skill's assets/music folder)")
    return parser


def count_noun(count: int, singular: str, plural: str) -> str:
    return "%d %s" % (count, singular if count == 1 else plural)


def format_seconds(total: float) -> str:
    text = "%.1f" % round(total, 1)
    return text[:-2] if text.endswith(".0") else text


def summary_line(mode: str, path: str, report: Report) -> str:
    name = os.path.basename(os.path.normpath(os.path.abspath(path)))
    if mode == "composition":
        checked = count_noun(report.checked, "marked element", "marked elements")
    else:
        checked = count_noun(report.checked, "ref", "refs")
    extra = ""
    if mode == "plan":
        note = "".join(", " + text for text in (report.grounding_note, report.coverage_note, report.keep_note)
                       if text)
        extra = " (%s, %s s estimated%s)" % (count_noun(report.scenes, "scene", "scenes"),
                                            format_seconds(report.seconds), note)
    if mode == "codemap" and report.focus_note:
        extra = " (%s)" % report.focus_note
    if mode == "composition" and report.plan_note:
        extra = " (%s)" % report.plan_note
    if report.problems:
        return "FAILED: %s (%s checked) in %s%s" % (
            count_noun(len(report.problems), "problem", "problems"), checked, name, extra)
    return "OK: %s checked in %s%s" % (checked, name, extra)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo = args.repo if args.repo is not None else os.getcwd()
    if not os.path.isdir(repo):
        parser.error("--repo is not a directory: %s" % repo)
    if not os.path.exists(args.path):
        parser.error("path does not exist: %s" % args.path)
    if args.mode == "composition" and not os.path.isdir(args.path):
        parser.error("composition needs a directory, got: %s" % args.path)
    if args.mode != "composition" and not os.path.isfile(args.path):
        parser.error("%s needs a file, got: %s" % (args.mode, args.path))

    if args.mode == "plan":
        report = run_plan(args.path, repo, args.music_dir)
    else:
        report = MODES[args.mode](args.path, repo)
    for problem in report.problems:
        print(problem.render())
    print(summary_line(args.mode, args.path, report))
    return 1 if report.problems else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
