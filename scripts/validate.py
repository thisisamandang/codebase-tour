#!/usr/bin/env python3
"""Repo checks for codebase-tour, run by CI. Python 3.9+, standard library only.

Run from the repo root:  python3 scripts/validate.py

Prints one line per problem, "FAIL <what> | Fix: <what to do>", then a summary line.
Exit code 0 when every check passes, 1 otherwise.

These checks guard the portability rules that keep one skill tree working unchanged in Claude Code
and Codex (see docs/other-agents.md). They never get weakened to make a build pass; fix the file.
"""

import argparse
import json
import os
import re
import sys
from collections import namedtuple
from pathlib import Path

SKILL_NAME = "codebase-tour"
ALLOWED_FRONTMATTER_KEYS = ("name", "description", "license", "metadata")
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
NAME_MAX = 64  # Codex's verified cap; the open spec says the same
DESCRIPTION_MAX = 500  # our own cap, inside the spec's 1,024 and Claude Code's listing cut
SKILL_MD_MAX_LINES = 150  # the user's stricter limit: under 150 lines (the spec allows under 500)
SKILL_MD_SPEC_LINES = 500
REFERENCE_MIN_LINES = 100
REFERENCE_MAX_LINES = 250
# The references folder holds exactly these files, and SKILL.md links to each one.
EXPECTED_REFERENCES = ("step-1-map.md", "step-2-script.md", "step-3-compose.md", "step-4-deliver.md",
                       "visuals.md", "focus.md")
MUSIC_REL = "assets/music"  # inside the skill folder
MUSIC_EXTENSIONS = (".mp3", ".ogg", ".wav")
MUSIC_CREDITS = "CREDITS.md"
CREDITS_COLUMNS = ("File", "Title", "Author", "Licence", "Source")
CREDITS_LICENCES = ("cc0", "public domain")

# Frontmatter keys that only Claude Code understands. In any skill markdown file's frontmatter.
CLAUDE_ONLY_KEYS = (
    "allowed-tools", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
    "when_to_use", "context", "model", "effort", "agent", "hooks", "paths", "shell",
)
# Distinctive enough to flag anywhere in the text (generic words like "model" are not).
CLAUDE_ONLY_TOKENS = ("allowed-tools", "argument-hint", "disable-model-invocation", "user-invocable")

# In a label, {m} is replaced by the text that matched.
PLACEHOLDER_PATTERNS = (
    (re.compile(r"\$\{?ARGUMENTS\}?"), "{m}",
     "write 'parse the options from the invocation text' instead (Codex has no placeholders)"),
    (re.compile(r"\$\{?CLAUDE_[A-Z_]+\}?"), "{m}",
     "define <skill-dir> as 'the directory containing this SKILL.md' instead of using a Claude Code variable"),
    # $0 to $9 are positional arguments; "$0.50" or "$10" are prices, not placeholders
    (re.compile(r"\$[0-9](?![0-9]|\.[0-9])"), "{m}",
     "describe the argument in words instead of using a positional placeholder"),
    (re.compile(r"!`"), "!` (shell injection)",
     "run the command as a normal step instead; this syntax is Claude Code only"),
)
TOOL_NAME_RE = re.compile(
    r"\bRead tool\b|\bWrite tool\b|\bEdit tool\b|\bAgent tool\b|\bTask tool\b|\b[Ss]hell tool\b"
    r"|\bBash\b|AskUserQuestion|\bGrep\b|\bGlob\b|apply_patch|subagent_type"
    r"|WebFetch|WebSearch|NotebookEdit|TodoWrite"
)
COMPOSITION_RE = re.compile(r"<script|gsap|timeline\(|@keyframes|class=\"clip\"|data-start=")

REF_DEF_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
HTML_ATTR_RE = re.compile(r"\b(?:href|src)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.I)
LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")

Failure = namedtuple("Failure", "check what fix")


# --- frontmatter -------------------------------------------------------------------------------


class Frontmatter(dict):
    """Parsed top-level keys. `multiline` holds keys whose value spans more than one line;
    `raw` holds each scalar's text exactly as written (before quotes were stripped);
    `end_line` is the 1-based line number of the closing fence."""

    def __init__(self):
        dict.__init__(self)
        self.multiline = set()
        self.raw = {}
        self.duplicates = set()
        self.end_line = 0


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_frontmatter(text):
    """Parse the leading `---` block. Handles top-level `key: value` scalars and one level of
    nested `key:` maps, which is all this repo's frontmatter uses. Returns (Frontmatter or None,
    list of error strings)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, ["the file does not start with a '---' frontmatter fence"]
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None, ["the frontmatter has no closing '---' fence"]

    fm = Frontmatter()
    fm.end_line = end + 1
    errors = []
    current = None  # key whose indented lines we are collecting
    for n in range(1, end):
        line = lines[n]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indented = line[:1] in (" ", "\t")
        if indented:
            if current is None:
                errors.append("line %d is indented but follows no key" % (n + 1))
                continue
            value = fm[current]
            m = re.match(r"^\s+([A-Za-z0-9_.-]+)\s*:\s*(.*)$", line)
            if isinstance(value, dict) and m:
                if m.group(1) in value:
                    fm.duplicates.add("%s.%s" % (current, m.group(1)))
                value[m.group(1)] = _unquote(m.group(2).strip())
            else:
                # An indented line under a scalar is a continuation: the value is not one line.
                fm.multiline.add(current)
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            errors.append("line %d is not 'key: value'" % (n + 1))
            current = None
            continue
        key, rest = m.group(1), m.group(2).strip()
        if key in fm:
            fm.duplicates.add(key)
        current = key
        if rest == "":
            fm[key] = {}  # becomes a map if indented lines follow, else stays empty
            fm.raw[key] = ""
        elif rest[0] in ">|":
            fm[key] = ""
            fm.raw[key] = rest
            fm.multiline.add(key)
        else:
            fm[key] = _unquote(rest)
            fm.raw[key] = rest
    # An empty `key:` with no nested lines is an empty scalar, not a map.
    for key, value in list(fm.items()):
        if value == {} and key not in fm.multiline:
            fm[key] = ""
    return fm, errors


# --- helpers -----------------------------------------------------------------------------------


class Repo:
    """Paths and cached reads for one repo root."""

    def __init__(self, root):
        self.root = Path(root)
        self.skill_dir = self.root / "skills" / SKILL_NAME
        self.skill_md = self.skill_dir / "SKILL.md"
        self.refs_dir = self.skill_dir / "references"
        self._json = {}

    def rel(self, path):
        try:
            return Path(path).relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    def read(self, path):
        try:
            return Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def frontmatter(self):
        text = self.read(self.skill_md)
        if text is None:
            return None, ["SKILL.md could not be read"]
        return parse_frontmatter(text)

    def load_json(self, rel_path):
        """(data, error). error is None on success."""
        if rel_path in self._json:
            return self._json[rel_path]
        path = self.root / rel_path
        if not path.is_file():
            result = (None, "%s does not exist" % rel_path)
        else:
            text = self.read(path)
            if text is None or not text.strip():
                result = (None, "%s is empty" % rel_path)
            else:
                try:
                    data = json.loads(text)
                except ValueError as exc:
                    result = (None, "%s is not valid JSON (%s)" % (rel_path, exc))
                else:
                    if isinstance(data, dict):
                        result = (data, None)
                    else:
                        result = (None, "%s must contain a JSON object" % rel_path)
        self._json[rel_path] = result
        return result

    def skill_markdown(self):
        if not self.skill_dir.is_dir():
            return []
        return sorted(p for p in self.skill_dir.rglob("*.md") if p.is_file())

    def reference_files(self):
        if not self.refs_dir.is_dir():
            return []
        return sorted(p for p in self.refs_dir.rglob("*.md") if p.is_file())

    def music_dir(self):
        return self.skill_dir / "assets" / "music"


def blank_code(text):
    """Blank fenced code blocks and inline code spans, keeping line numbers, so links and
    filenames shown as examples are not mistaken for real ones."""
    out = []
    fence = None
    for line in text.splitlines():
        m = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence is None and m:
            fence = m.group(1)[0]
            out.append("")
        elif fence is not None:
            if m and m.group(1)[0] == fence:
                fence = None
            out.append("")
        else:
            out.append(re.sub(r"`[^`]*`", "", line))
    return out


def iter_links(text):
    """Yield (line_number, target) for each relative link outside code: inline links and images,
    reference-style definitions, and HTML href/src attributes."""
    for n, line in enumerate(blank_code(text), start=1):
        found = [m.group(1) for m in LINK_RE.finditer(line)]
        d = REF_DEF_RE.match(line)
        if d:
            found.append(d.group(1))
        found.extend(m.group(1) or m.group(2) for m in HTML_ATTR_RE.finditer(line))
        for target in found:
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1]
            if not target or target.startswith(("#", "//")) or SCHEME_RE.match(target):
                continue
            yield n, target.split("#", 1)[0] or target


def inside(child, parent):
    try:
        Path(os.path.realpath(str(child))).relative_to(os.path.realpath(str(parent)))
        return True
    except ValueError:
        return False


# --- checks ------------------------------------------------------------------------------------
# Each check takes a Repo and returns a list of Failure.


def check_frontmatter(repo):
    c = "frontmatter"
    if not repo.skill_md.is_file():
        return [Failure(c, "skills/%s/SKILL.md does not exist" % SKILL_NAME,
                        "create skills/%s/SKILL.md with frontmatter and the skill body" % SKILL_NAME)]
    fm, errors = repo.frontmatter()
    if fm is None:
        return [Failure(c, "SKILL.md frontmatter is unusable: %s" % errors[0],
                        "start SKILL.md with a '---' block holding name, description, license and metadata, "
                        "closed by a second '---'")]
    out = [Failure(c, "SKILL.md frontmatter problem: %s" % e,
                   "write each frontmatter line as 'key: value'") for e in errors]

    for key in sorted(fm.duplicates):
        out.append(Failure(c, "SKILL.md frontmatter has a duplicate key '%s'" % key,
                           "keep one copy of the key; strict YAML parsers reject duplicates"))
    for key in fm:
        if key not in ALLOWED_FRONTMATTER_KEYS:
            out.append(Failure(c, "SKILL.md frontmatter key '%s' is not allowed" % key,
                               "remove it; only %s are allowed (Codex ignores other keys and other "
                               "hosts reject them)" % ", ".join(ALLOWED_FRONTMATTER_KEYS)))

    # name
    name = fm.get("name")
    if not isinstance(name, str) or not name:
        out.append(Failure(c, "SKILL.md frontmatter is missing the required key 'name'",
                           "add 'name: %s'" % repo.skill_dir.name))
    else:
        if len(name) > NAME_MAX:
            out.append(Failure(c, "SKILL.md name is %d characters, over the %d limit" % (len(name), NAME_MAX),
                               "shorten the name to at most %d characters" % NAME_MAX))
        if not NAME_RE.match(name):
            out.append(Failure(c, "SKILL.md name '%s' is not lowercase letters, digits and single hyphens" % name,
                               "use only a-z, 0-9 and single hyphens, with no leading or trailing hyphen"))
        if name != repo.skill_dir.name:
            out.append(Failure(c, "SKILL.md name '%s' does not match the folder name '%s'" % (name, repo.skill_dir.name),
                               "make the name and the folder match; rename the folder, the name field, both "
                               "manifests and the symlinks together"))

    # description
    desc = fm.get("description")
    if "description" not in fm:
        out.append(Failure(c, "SKILL.md frontmatter is missing the required key 'description'",
                           "add a one-line 'description:' of at most %d characters" % DESCRIPTION_MAX))
    elif "description" in fm.multiline:
        out.append(Failure(c, "SKILL.md description is not on one line",
                           "put the whole description on a single line after 'description:' (no '>' or '|' "
                           "block, no wrapped continuation lines)"))
    elif not isinstance(desc, str) or not desc.strip():
        out.append(Failure(c, "SKILL.md description is empty",
                           "write a one-line description saying what the skill does and when to use it"))
    else:
        if len(desc) > DESCRIPTION_MAX:
            out.append(Failure(c, "SKILL.md description is %d characters, over the %d limit" % (len(desc), DESCRIPTION_MAX),
                               "shorten it to at most %d characters" % DESCRIPTION_MAX))
        raw = fm.raw.get("description", "")
        if raw and raw[0] not in "\"'":
            if ": " in raw:
                out.append(Failure(c, "SKILL.md description has an unquoted ': ' which strict YAML parsers reject",
                                   "reword it without ': ', or wrap the whole description in quotes"))
            if " #" in raw:
                out.append(Failure(c, "SKILL.md description has an unquoted ' #' which YAML reads as a comment",
                                   "reword it without ' #', or wrap the whole description in quotes"))

    # license and metadata
    if not isinstance(fm.get("license"), str) or not fm.get("license"):
        out.append(Failure(c, "SKILL.md frontmatter is missing the key 'license'", "add 'license: MIT'"))
    meta = fm.get("metadata")
    if not isinstance(meta, dict) or not isinstance(meta.get("version"), str) or not meta.get("version"):
        out.append(Failure(c, "SKILL.md frontmatter is missing metadata.version",
                           "add 'metadata:' with an indented 'version: \"0.1.0\"'"))
    elif not VERSION_RE.match(meta["version"]):
        out.append(Failure(c, "SKILL.md metadata.version '%s' is not a version like 0.1.0" % meta["version"],
                           "use MAJOR.MINOR.PATCH"))
    return out


def check_skill_length(repo):
    text = repo.read(repo.skill_md)
    if text is None:
        return []
    n = len(text.splitlines())
    if n >= SKILL_MD_MAX_LINES:
        return [Failure("skill-length",
                        "SKILL.md has %d lines; it must be under %d (the open spec allows under %d)"
                        % (n, SKILL_MD_MAX_LINES, SKILL_MD_SPEC_LINES),
                        "move detail into the step's reference file under references/, or cut it")]
    return []


def check_references(repo):
    c = "references"
    files = repo.reference_files()
    if not files:
        return [Failure(c, "skills/%s/references/ has no markdown files" % SKILL_NAME,
                        "add the four step files, step-1-map.md to step-4-deliver.md, visuals.md and focus.md")]
    out = []
    names = [p.name for p in files]
    present = set(p.relative_to(repo.refs_dir).as_posix() for p in repo.refs_dir.rglob("*")
                  if p.is_file() and p.name != ".DS_Store")
    for rel_name in sorted(present - set(EXPECTED_REFERENCES)):
        out.append(Failure(c, "skills/%s/references/%s is not an expected reference file" % (SKILL_NAME, rel_name),
                           "the folder holds exactly %s; delete it or fold it into one of them"
                           % ", ".join(EXPECTED_REFERENCES)))
    for name in EXPECTED_REFERENCES:
        if name not in present:
            out.append(Failure(c, "skills/%s/references/%s is missing" % (SKILL_NAME, name),
                               "add it; the folder holds exactly %s" % ", ".join(EXPECTED_REFERENCES)))
    skill_text = repo.read(repo.skill_md)
    if skill_text is not None:
        linked = set()
        for _, target in iter_links(skill_text):
            linked.add(os.path.realpath(str(repo.skill_md.parent / target)))
        for name in EXPECTED_REFERENCES:
            path = repo.refs_dir / name
            if path.is_file() and os.path.realpath(str(path)) not in linked:
                out.append(Failure(c, "skills/%s/references/%s is not linked from SKILL.md" % (SKILL_NAME, name),
                                   "add a markdown link to it in SKILL.md, the only place that points to "
                                   "reference files"))
    for path in files:
        rel = repo.rel(path)
        text = repo.read(path)
        if text is None:
            out.append(Failure(c, "%s cannot be read as UTF-8 text" % rel, "save it as UTF-8"))
            continue
        n = len(text.splitlines())
        if n < REFERENCE_MIN_LINES or n > REFERENCE_MAX_LINES:
            out.append(Failure(c, "%s has %d lines; a reference file must be %d-%d"
                               % (rel, n, REFERENCE_MIN_LINES, REFERENCE_MAX_LINES),
                               "split it or trim it into that range"))
        reported = set()
        for line_no, target in iter_links(text):
            resolved = (path.parent / target)
            if resolved.is_file() and resolved.resolve().parent == repo.refs_dir.resolve() \
                    and resolved.resolve() != path.resolve() and resolved.suffix == ".md":
                reported.add(resolved.name)
                out.append(Failure(c, "%s:%d links to another reference file (%s)" % (rel, line_no, resolved.name),
                                   "remove the link; each reference file stands alone, SKILL.md is the only "
                                   "place that points to them"))
        for other in names:
            if other == path.name or other in reported:
                continue
            for line_no, line in enumerate(text.splitlines(), start=1):
                if re.search(r"(?<![\w.-])%s" % re.escape(other), line):
                    out.append(Failure(c, "%s:%d mentions another reference file (%s)" % (rel, line_no, other),
                                       "remove the mention; each reference file stands alone"))
                    break
    return out


def _credits_rows(text):
    """(header, rows) from the first markdown table in `text`. header is the list of its cells,
    rows is a list of (line_number, cells). (None, []) when there is no table."""
    header, rows = None, []
    fence = None
    for n, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        m = re.match(r"^(`{3,}|~{3,})", stripped)
        if fence is None and m:
            fence = m.group(1)[0]
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence:
                fence = None
            continue
        if not stripped.startswith("|"):
            if header is not None:
                break
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if header is None:
            header = cells
        elif not all(re.match(r"^:?-+:?$", cell) for cell in cells if cell) or not any(cells):
            rows.append((n, cells))
    return header, rows


def _source_url(cell):
    """The https URL in a Source cell: bare, in <>, or as a markdown link; None otherwise."""
    m = re.match(r"^\[[^\]]*\]\(\s*<?([^)\s>]+)>?\s*\)$", cell)
    url = (m.group(1) if m else cell).strip("<>")
    return url if re.match(r"^https://[^\s/]+\S*$", url) else None


def check_music(repo):
    c = "music"
    music = repo.music_dir()
    rel_dir = "skills/%s/%s" % (SKILL_NAME, MUSIC_REL)
    if not music.is_dir():
        return [Failure(c, "%s/ does not exist; the skill bundles its music there" % rel_dir,
                        "add the CC0 / public-domain tracks (%s) and a %s listing them"
                        % (", ".join(MUSIC_EXTENSIONS), MUSIC_CREDITS))]
    out = []
    tracks = []
    for entry in sorted(music.iterdir(), key=lambda p: p.name):
        name = entry.name
        rel = "%s/%s" % (rel_dir, name)
        if name == ".DS_Store" or (name == MUSIC_CREDITS and entry.is_file() and not entry.is_symlink()):
            continue
        if entry.is_symlink():
            out.append(Failure(c, "%s is a symlink; a bundled file must be a real file" % rel,
                               "replace it with a copy of the file"))
        elif not entry.is_file():
            out.append(Failure(c, "%s is not a file; the folder holds only tracks and %s" % (rel, MUSIC_CREDITS),
                               "remove it"))
        elif name.lower().endswith(MUSIC_EXTENSIONS):
            tracks.append(name)
        else:
            out.append(Failure(c, "%s is not an audio file (%s) or %s" % (rel, ", ".join(MUSIC_EXTENSIONS), MUSIC_CREDITS),
                               "remove it, or convert the track to one of those formats"))
    if not tracks:
        out.append(Failure(c, "%s has no audio files" % rel_dir, "add the bundled tracks"))
    credits = music / MUSIC_CREDITS
    credits_rel = "%s/%s" % (rel_dir, MUSIC_CREDITS)
    text = repo.read(credits) if credits.is_file() and not credits.is_symlink() else None
    if text is None:
        out.append(Failure(c, "%s is missing or cannot be read as UTF-8 text" % credits_rel,
                           "add it: a table with columns %s" % " | ".join(CREDITS_COLUMNS)))
        return out
    header, rows = _credits_rows(text)
    if header is None:
        out.append(Failure(c, "%s has no markdown table" % credits_rel,
                           "add a table with columns %s" % " | ".join(CREDITS_COLUMNS)))
        return out
    index = {}
    for col in CREDITS_COLUMNS:
        for i, cell in enumerate(header):
            low = cell.lower()
            if low == col.lower() or (col == "Licence" and low == "license"):
                index.setdefault(col, i)
    missing = [col for col in CREDITS_COLUMNS if col not in index]
    if missing:
        out.append(Failure(c, "%s table has no %s column" % (credits_rel, ", ".join(missing)),
                           "use the columns %s" % " | ".join(CREDITS_COLUMNS)))
        return out
    listed = set()
    for n, cells in rows:
        def cell(col):
            i = index[col]
            return cells[i] if i < len(cells) else ""
        name = cell("File").strip("`").strip()
        where = "%s:%d" % (credits_rel, n)
        if not name:
            out.append(Failure(c, "%s has a row with no file name" % where, "fill in the File column or delete the row"))
            continue
        if name in listed:
            out.append(Failure(c, "%s lists %s, which is listed more than once" % (where, name),
                               "keep one row per file"))
            continue
        listed.add(name)
        if name not in tracks:
            out.append(Failure(c, "%s credits %s, which is not in the music folder" % (where, name),
                               "delete the row, or add the file"))
        if cell("Licence").lower() not in CREDITS_LICENCES:
            out.append(Failure(c, "%s: licence for %s is '%s'; only CC0 or Public domain may be bundled"
                               % (where, name, cell("Licence")),
                               "use a CC0 or public-domain track, confirmed on the source's own page"))
        if _source_url(cell("Source")) is None:
            out.append(Failure(c, "%s: source for %s is not an https:// URL" % (where, name),
                               "put the page that shows the licence in the Source column"))
    for name in tracks:
        if name not in listed:
            out.append(Failure(c, "%s has no row for %s" % (credits_rel, name),
                               "add a row with its title, author, licence and source"))
    return out


def check_links(repo):
    c = "links"
    out = []
    targets = [repo.skill_md] + repo.reference_files()
    for path in targets:
        text = repo.read(path)
        if text is None:
            continue
        rel = repo.rel(path)
        for line_no, target in iter_links(text):
            resolved = path.parent / target
            if not resolved.exists():
                out.append(Failure(c, "%s:%d link '%s' does not resolve" % (rel, line_no, target),
                                   "fix the path, or create the file it points to"))
            elif not inside(resolved, repo.skill_dir):
                out.append(Failure(c, "%s:%d link '%s' points outside the skill folder" % (rel, line_no, target),
                                   "keep links inside skills/%s/ so the skill still works when copied alone" % SKILL_NAME))
    return out


def _manifest_versions(repo):
    """Yield (rel_path, label, version_value_or_None, required) for every manifest."""
    claude, _ = repo.load_json(".claude-plugin/plugin.json")
    codex, _ = repo.load_json(".codex-plugin/plugin.json")
    market, _ = repo.load_json(".claude-plugin/marketplace.json")
    if claude is not None:
        yield ".claude-plugin/plugin.json", "version", claude.get("version"), True
    if codex is not None:
        yield ".codex-plugin/plugin.json", "version", codex.get("version"), True
    if market is not None:
        meta = market.get("metadata")
        if isinstance(meta, dict) and "version" in meta:
            yield ".claude-plugin/marketplace.json", "metadata.version", meta["version"], False
        plugins = market.get("plugins")
        if isinstance(plugins, list):
            for i, plugin in enumerate(plugins):
                if isinstance(plugin, dict) and "version" in plugin:
                    yield ".claude-plugin/marketplace.json", "plugins[%d].version" % i, plugin["version"], False


def check_versions(repo):
    c = "versions"
    fm, _ = repo.frontmatter()
    meta = fm.get("metadata") if fm else None
    skill_version = meta.get("version") if isinstance(meta, dict) else None
    if not skill_version:
        return []  # the frontmatter check already reported it
    out = []
    seen = set()
    for rel, label, value, _required in _manifest_versions(repo):
        seen.add(rel)
        if value != skill_version:
            out.append(Failure(c, "%s %s is %r but SKILL.md metadata.version is %r" % (rel, label, value, skill_version),
                               "make the version identical in SKILL.md and all manifests"))
    for rel in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        data, err = repo.load_json(rel)
        if data is not None and rel not in seen:
            out.append(Failure(c, "%s has no version" % rel, "add \"version\": \"%s\"" % skill_version))
    return out


def check_manifest_identity(repo):
    """name and license in the manifests agree with SKILL.md."""
    c = "manifest-identity"
    fm, _ = repo.frontmatter()
    skill_license = fm.get("license") if fm else None
    out = []
    for rel in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/marketplace.json"):
        data, _err = repo.load_json(rel)
        if data is None:
            continue
        if data.get("name") != repo.skill_dir.name:
            out.append(Failure(c, "name %r in %s is not %r" % (data.get("name"), rel, repo.skill_dir.name),
                               "use the skill's name; the install commands in the README depend on it"))
        if rel.endswith("marketplace.json"):
            continue
        if skill_license and data.get("license") != skill_license:
            out.append(Failure(c, "license %r in %s differs from SKILL.md license %r" % (data.get("license"), rel, skill_license),
                               "make the licence identical in SKILL.md and the manifests"))
    return out


def check_manifests(repo):
    c = "manifests"
    out = []
    for rel in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", ".codex-plugin/plugin.json"):
        data, err = repo.load_json(rel)
        if err:
            out.append(Failure(c, err, "restore the manifest from the repo, or write valid JSON with name, version, description and license"))

    # Codex: "skills" points at a directory holding <name>/SKILL.md
    codex, err = repo.load_json(".codex-plugin/plugin.json")
    if codex is not None:
        value = codex.get("skills")
        if not isinstance(value, str) or not value:
            out.append(Failure(c, ".codex-plugin/plugin.json has no \"skills\" path",
                               "add \"skills\": \"./skills/\""))
        elif not value.startswith("./"):
            out.append(Failure(c, ".codex-plugin/plugin.json skills %r must start with ./" % value,
                               "write it relative to the repo root, as \"./skills/\""))
        else:
            target = repo.root / value
            if not inside(target, repo.root):
                out.append(Failure(c, ".codex-plugin/plugin.json skills %r points outside the repo" % value,
                                   "point it at ./skills/"))
            elif not target.is_dir():
                out.append(Failure(c, ".codex-plugin/plugin.json skills %r is not a directory" % value,
                                   "point it at the folder that holds %s/SKILL.md, ./skills/" % repo.skill_dir.name))
            elif not (target / repo.skill_dir.name / "SKILL.md").is_file():
                out.append(Failure(c, ".codex-plugin/plugin.json skills %r does not contain %s/SKILL.md" % (value, repo.skill_dir.name),
                                   "point it at ./skills/"))

    # Claude marketplace: every plugin source resolves to a plugin
    market, err = repo.load_json(".claude-plugin/marketplace.json")
    if market is not None:
        plugins = market.get("plugins")
        if not isinstance(plugins, list) or not plugins:
            out.append(Failure(c, ".claude-plugin/marketplace.json has no plugins",
                               "list the plugin: {\"name\": \"%s\", \"source\": \"./\"}" % repo.skill_dir.name))
        else:
            names = []
            for i, plugin in enumerate(plugins):
                if not isinstance(plugin, dict):
                    out.append(Failure(c, ".claude-plugin/marketplace.json plugins[%d] is not an object" % i,
                                       "make each plugin an object with name and source"))
                    continue
                names.append(plugin.get("name"))
                source = plugin.get("source")
                if not isinstance(source, str) or not source.startswith("./"):
                    out.append(Failure(c, ".claude-plugin/marketplace.json plugin source %r must be a path starting with ./" % (source,),
                                       "use \"source\": \"./\" for this repo"))
                    continue
                target = repo.root / source
                if not inside(target, repo.root) or not target.is_dir():
                    out.append(Failure(c, ".claude-plugin/marketplace.json plugin source %r does not resolve to a folder in the repo" % source,
                                       "use \"source\": \"./\""))
                elif not (target / ".claude-plugin" / "plugin.json").is_file():
                    out.append(Failure(c, ".claude-plugin/marketplace.json plugin source %r has no .claude-plugin/plugin.json" % source,
                                       "point the source at the folder that holds .claude-plugin/plugin.json"))
            claude, _ = repo.load_json(".claude-plugin/plugin.json")
            expected = (claude or {}).get("name", repo.skill_dir.name)
            if expected not in names:
                out.append(Failure(c, ".claude-plugin/marketplace.json lists no plugin named %r" % expected,
                                   "add a plugin entry with that name"))

    yaml_path = repo.skill_dir / "agents" / "openai.yaml"
    text = repo.read(yaml_path) if yaml_path.is_file() else None
    if text is None:
        out.append(Failure(c, "skills/%s/agents/openai.yaml does not exist" % repo.skill_dir.name,
                           "write it with an 'interface:' block holding display_name, short_description and default_prompt"))
    elif not text.strip() or not re.search(r"^interface:\s*$", text, re.M):
        out.append(Failure(c, "skills/%s/agents/openai.yaml is empty or has no 'interface:' block" % repo.skill_dir.name,
                           "write it with an 'interface:' block holding display_name, short_description and default_prompt"))
    else:
        m = re.search(r"^\s*default_prompt:\s*(.*)$", text, re.M)
        if not m:
            out.append(Failure(c, "skills/%s/agents/openai.yaml has no default_prompt" % repo.skill_dir.name,
                               "add a default_prompt such as '$%s: give me a tour of this repo'" % repo.skill_dir.name))
        elif repo.skill_dir.name not in m.group(1):
            out.append(Failure(c, "skills/%s/agents/openai.yaml default_prompt does not mention '%s'"
                               % (repo.skill_dir.name, repo.skill_dir.name),
                               "start the prompt with '$%s' so the prompt invokes this skill" % repo.skill_dir.name))
    return out


def check_symlinks(repo):
    c = "symlinks"
    out = []
    expected = os.path.realpath(str(repo.skill_dir))
    for agent_dir in (".claude", ".agents"):
        rel = "%s/skills/%s" % (agent_dir, SKILL_NAME)
        link = repo.root / rel
        fix = "run: ln -s ../../skills/%s %s" % (SKILL_NAME, rel)
        if not os.path.lexists(str(link)):
            out.append(Failure(c, "%s does not exist" % rel, fix))
        elif not link.is_symlink():
            out.append(Failure(c, "%s exists but is not a symlink" % rel,
                               "delete it, then " + fix + " (a copy drifts from the real skill)"))
        else:
            target = os.readlink(str(link))
            if not link.exists():
                out.append(Failure(c, "%s is a symlink to %r, which does not exist" % (rel, target),
                                   "delete it, then " + fix))
            elif os.path.realpath(str(link)) != expected:
                out.append(Failure(c, "%s resolves to %s, not skills/%s" % (rel, repo.rel(os.path.realpath(str(link))), SKILL_NAME),
                                   "delete it, then " + fix))
            elif os.path.isabs(target):
                out.append(Failure(c, "%s is an absolute symlink (%s) and breaks on other machines" % (rel, target),
                                   "delete it, then " + fix))
    return out


def check_gitattributes(repo):
    """.gitattributes keeps Git from rewriting the discovery symlinks as text files."""
    c = "gitattributes"
    path = repo.root / ".gitattributes"
    text = repo.read(path) if path.is_file() else None
    if text is None:
        return [Failure(c, ".gitattributes does not exist",
                        "create it with one line per symlink: '.claude/skills/%s -text' and "
                        "'.agents/skills/%s -text'" % (SKILL_NAME, SKILL_NAME))]
    listed = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        listed[parts[0]] = parts[1:]
    out = []
    for agent_dir in (".claude", ".agents"):
        rel = "%s/skills/%s" % (agent_dir, SKILL_NAME)
        if rel not in listed:
            out.append(Failure(c, ".gitattributes has no line for %s" % rel,
                               "add the line '%s -text' so Git never rewrites the symlink" % rel))
        elif "-text" not in listed[rel]:
            out.append(Failure(c, ".gitattributes line for %s does not set -text" % rel,
                               "write the line as '%s -text'" % rel))
    return out


def _frontmatter_end(text):
    fm, _ = parse_frontmatter(text)
    return fm.end_line if fm is not None else 0


def check_portability(repo):
    c = "portability"
    out = []
    for path in repo.skill_markdown():
        text = repo.read(path)
        if text is None:
            continue
        rel = repo.rel(path)
        fm_end = _frontmatter_end(text)
        for line_no, line in enumerate(text.splitlines(), start=1):
            loc = "%s:%d" % (rel, line_no)
            for pattern, label, fix in PLACEHOLDER_PATTERNS:
                for m in pattern.finditer(line):
                    out.append(Failure(c, "%s uses %s, which only Claude Code substitutes"
                                       % (loc, label.replace("{m}", m.group(0))), fix))
            if line_no > fm_end:
                for token in CLAUDE_ONLY_TOKENS:
                    if token in line:
                        out.append(Failure(c, "%s mentions the Claude Code-only key %s" % (loc, token),
                                           "remove it; frontmatter is name, description, license and metadata only"))
            for m in TOOL_NAME_RE.finditer(line):
                out.append(Failure(c, "%s names an agent tool (%s)" % (loc, m.group(0)),
                                   "say what to do in neutral words: 'read the file', 'run the command', 'ask the user'"))
            for m in COMPOSITION_RE.finditer(line):
                out.append(Failure(c, "%s contains composition code (%s)" % (loc, m.group(0)),
                                   "move composition markup out of the skill; Hyperframes' own skills hold it, "
                                   "and the step file only says what to build"))
        # Claude-only keys in the frontmatter of any file under the skill (SKILL.md is covered above)
        if path != repo.skill_md and fm_end:
            fm, _ = parse_frontmatter(text)
            for key in fm:
                if key in CLAUDE_ONLY_KEYS:
                    out.append(Failure(c, "%s frontmatter has the Claude Code-only key '%s'" % (rel, key),
                                       "delete the key; these files carry no frontmatter extensions"))
    return out


CHECKS = (
    check_frontmatter,
    check_skill_length,
    check_references,
    check_music,
    check_links,
    check_versions,
    check_manifest_identity,
    check_manifests,
    check_symlinks,
    check_gitattributes,
    check_portability,
)


def run_checks(root):
    """Run every check against the repo at `root`; return a list of Failure."""
    repo = Repo(root)
    failures = []
    for check in CHECKS:
        failures.extend(check(repo))
    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate the codebase-tour repo.")
    parser.add_argument("--root", default=None,
                        help="repo root (default: the folder above this script)")
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else Path(__file__).resolve().parent.parent

    failures = run_checks(root)
    for f in failures:
        print("FAIL %s | Fix: %s" % (f.what, f.fix))
    total = len(CHECKS)
    if failures:
        failed = len(set(f.check for f in failures))
        print("FAILED: %d problem%s (%d of %d checks failed)"
              % (len(failures), "" if len(failures) == 1 else "s", failed, total))
        return 1
    print("OK: all %d checks passed" % total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
