"""Tests for scripts/validate.py. Each test builds a small temporary repo tree that
passes every check, breaks one thing, and asserts validate.py names it.

Run from the repo root:  python3 -m unittest scripts/test_validate.py
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate  # noqa: E402

DESCRIPTION = (
    "Turn the current codebase into a short narrated video tour. "
    'Use when someone says "/codebase-tour" or "give me a tour of this repo".'
)

SKILL_MD = """---
name: codebase-tour
description: {description}
license: MIT
metadata:
  version: "0.1.0"
---

# Codebase tour

Read: [references/step-1-map.md](references/step-1-map.md)
Then: [references/step-2-script.md](references/step-2-script.md)
Then: [references/step-3-compose.md](references/step-3-compose.md)
Then: [references/step-4-deliver.md](references/step-4-deliver.md)
Looks: [references/visuals.md](references/visuals.md)
Focus: [references/focus.md](references/focus.md)
"""

REFERENCES = ["step-1-map.md", "step-2-script.md", "step-3-compose.md", "step-4-deliver.md", "visuals.md",
              "focus.md"]

CREDITS = """# Music credits

| File | Title | Author | Licence | Source |
| --- | --- | --- | --- | --- |
| calm-1.ogg | Calm One | Someone | CC0 | https://example.org/calm-1 |
| calm-2.mp3 | Calm Two | Someone Else | Public domain | https://example.org/calm-2 |
"""

CLAUDE_PLUGIN = {
    "name": "codebase-tour",
    "description": "Turn the current codebase into a short narrated video tour.",
    "version": "0.1.0",
    "author": {"name": "Aman"},
    "license": "MIT",
    "repository": "https://github.com/<owner>/codebase-tour",
}

MARKETPLACE = {
    "name": "codebase-tour",
    "description": "Narrated video tours of any codebase.",
    "owner": {"name": "Aman"},
    "plugins": [{"name": "codebase-tour", "source": "./", "description": "A tour."}],
}

CODEX_PLUGIN = {
    "name": "codebase-tour",
    "version": "0.1.0",
    "description": "Turn the current codebase into a short narrated video tour.",
    "license": "MIT",
    "repository": "https://github.com/<owner>/codebase-tour",
    "skills": "./skills/",
}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def body_lines(n, prefix="line"):
    return "".join("%s %d\n" % (prefix, i) for i in range(n))


def make_repo(root):
    """A tree that passes every check."""
    skill = root / "skills" / "codebase-tour"
    write(skill / "SKILL.md", SKILL_MD.format(description=DESCRIPTION))
    for name in REFERENCES:
        write(skill / "references" / name, "# " + name + "\n" + body_lines(150))
    write(skill / "scripts" / "check_refs.py", "print('hi')\n")
    write(skill / "assets" / "music" / "CREDITS.md", CREDITS)
    write(skill / "assets" / "music" / "calm-1.ogg", "not really audio\n")
    write(skill / "assets" / "music" / "calm-2.mp3", "not really audio\n")
    write(skill / "agents" / "openai.yaml",
          "interface:\n  display_name: 'Codebase Tour'\n"
          "  default_prompt: '$codebase-tour: give me a tour of this repo'\n")
    write(root / ".gitattributes",
          "# symlinks\n.claude/skills/codebase-tour -text\n.agents/skills/codebase-tour -text\n")
    write(root / ".claude-plugin" / "plugin.json", json.dumps(CLAUDE_PLUGIN))
    write(root / ".claude-plugin" / "marketplace.json", json.dumps(MARKETPLACE))
    write(root / ".codex-plugin" / "plugin.json", json.dumps(CODEX_PLUGIN))
    for agent_dir in (".claude", ".agents"):
        link_dir = root / agent_dir / "skills"
        link_dir.mkdir(parents=True)
        os.symlink("../../skills/codebase-tour", str(link_dir / "codebase-tour"))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        make_repo(self.root)
        self.skill = self.root / "skills" / "codebase-tour"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_checks(self):
        return validate.run_checks(self.root)

    def assertFails(self, needle):
        failures = self.run_checks()
        text = "\n".join(f.what + " " + f.fix for f in failures)
        self.assertTrue(
            any(needle in f.what for f in failures),
            "expected a failure mentioning %r, got:\n%s" % (needle, text or "(none)"),
        )
        return failures

    def assertClean(self):
        failures = self.run_checks()
        self.assertEqual([], [f.what for f in failures])

    def edit_skill(self, old, new):
        p = self.skill / "SKILL.md"
        text = p.read_text(encoding="utf-8")
        self.assertIn(old, text)
        p.write_text(text.replace(old, new), encoding="utf-8")

    def edit_json(self, rel, fn):
        p = self.root / rel
        data = json.loads(p.read_text(encoding="utf-8"))
        fn(data)
        p.write_text(json.dumps(data), encoding="utf-8")


class HappyPath(Base):
    def test_valid_tree_passes(self):
        self.assertClean()

    def test_owner_placeholder_is_not_a_failure(self):
        self.assertIn("<owner>", (self.root / ".claude-plugin" / "plugin.json").read_text())
        self.assertClean()

    def test_main_exit_zero_and_summary(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = validate.main(["--root", str(self.root)])
        self.assertEqual(0, code)
        self.assertNotIn("FAIL", out.getvalue())
        self.assertIn("OK", out.getvalue().strip().splitlines()[-1])

    def test_main_exit_one_and_failure_line_format(self):
        self.edit_skill("name: codebase-tour", "name: other-name")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = validate.main(["--root", str(self.root)])
        self.assertEqual(1, code)
        lines = out.getvalue().strip().splitlines()
        fails = [l for l in lines if l.startswith("FAIL ")]
        self.assertTrue(fails)
        for line in fails:
            self.assertIn(" | Fix: ", line)
        self.assertIn("FAILED", lines[-1])

    def test_missing_skill_md_reports_and_does_not_crash(self):
        (self.skill / "SKILL.md").unlink()
        self.assertFails("SKILL.md")


class Frontmatter(Base):
    def test_extra_key_fails(self):
        self.edit_skill("license: MIT\n", "license: MIT\nallowed-tools: Read\n")
        self.assertFails("allowed-tools")

    def test_missing_name_fails(self):
        self.edit_skill("name: codebase-tour\n", "")
        self.assertFails("name")

    def test_missing_frontmatter_fails(self):
        (self.skill / "SKILL.md").write_text("# no frontmatter\n", encoding="utf-8")
        self.assertFails("frontmatter")

    def test_unterminated_frontmatter_fails(self):
        (self.skill / "SKILL.md").write_text("---\nname: codebase-tour\n", encoding="utf-8")
        self.assertFails("frontmatter")

    def test_name_must_match_folder(self):
        self.edit_skill("name: codebase-tour", "name: other-tour")
        self.assertFails("does not match the folder")

    def test_name_uppercase_fails(self):
        self.edit_skill("name: codebase-tour", "name: Codebase-Tour")
        self.assertFails("name")

    def test_name_double_hyphen_fails(self):
        self.edit_skill("name: codebase-tour", "name: codebase--tour")
        self.assertFails("name")

    def test_name_leading_hyphen_fails(self):
        self.edit_skill("name: codebase-tour", "name: -codebase-tour")
        self.assertFails("name")

    def test_name_over_64_chars_fails(self):
        long_name = "a" * 65
        self.edit_skill("name: codebase-tour", "name: " + long_name)
        self.assertFails("64")

    def test_description_empty_fails(self):
        self.edit_skill("description: " + DESCRIPTION + "\n", "description:\n")
        self.assertFails("description")

    def test_description_missing_fails(self):
        self.edit_skill("description: " + DESCRIPTION + "\n", "")
        self.assertFails("description")

    def test_description_501_chars_fails_and_500_passes(self):
        self.edit_skill("description: " + DESCRIPTION, "description: " + "a" * 501)
        self.assertFails("500")
        self.edit_skill("description: " + "a" * 501, "description: " + "a" * 500)
        self.assertClean()

    def test_description_folded_scalar_fails(self):
        self.edit_skill("description: " + DESCRIPTION + "\n", "description: >\n  one\n  two\n")
        self.assertFails("one line")

    def test_description_continuation_line_fails(self):
        self.edit_skill("description: " + DESCRIPTION + "\n", "description: first\n  second\n")
        self.assertFails("one line")

    def test_description_unquoted_colon_space_fails(self):
        self.edit_skill("description: " + DESCRIPTION, "description: Use it: now")
        self.assertFails("': '")

    def test_description_quoted_colon_is_fine(self):
        self.edit_skill("description: " + DESCRIPTION, "description: 'Use it: now'")
        self.assertClean()

    def test_metadata_extra_nested_key_is_allowed(self):
        self.edit_skill('  version: "0.1.0"\n', '  version: "0.1.0"\n  author: Aman\n')
        self.assertClean()

    def test_metadata_version_missing_fails(self):
        self.edit_skill('metadata:\n  version: "0.1.0"\n', "metadata:\n  author: Aman\n")
        self.assertFails("version")

    def test_license_missing_fails(self):
        self.edit_skill("license: MIT\n", "")
        self.assertFails("license")

    def test_license_must_match_manifests(self):
        self.edit_skill("license: MIT\n", "license: Apache-2.0\n")
        self.assertFails("license")


class Parser(unittest.TestCase):
    def test_parses_scalars_quotes_and_nested_map(self):
        text = "---\nname: a\ndescription: 'x y'\nmetadata:\n  version: \"1.2.3\"\n  k: v\n---\nbody\n"
        fm, errors = validate.parse_frontmatter(text)
        self.assertEqual([], errors)
        self.assertEqual("a", fm["name"])
        self.assertEqual("x y", fm["description"])
        self.assertEqual({"version": "1.2.3", "k": "v"}, fm["metadata"])

    def test_comments_and_blank_lines_ignored(self):
        text = "---\n# hi\nname: a\n\n---\n"
        fm, errors = validate.parse_frontmatter(text)
        self.assertEqual([], errors)
        self.assertEqual({"name": "a"}, fm)

    def test_no_frontmatter_returns_none(self):
        fm, errors = validate.parse_frontmatter("# title\n")
        self.assertIsNone(fm)
        self.assertTrue(errors)


class SkillLength(Base):
    def test_149_lines_passes(self):
        text = SKILL_MD.format(description=DESCRIPTION)
        n = len(text.splitlines())
        (self.skill / "SKILL.md").write_text(text + body_lines(149 - n), encoding="utf-8")
        self.assertEqual(149, len((self.skill / "SKILL.md").read_text().splitlines()))
        self.assertClean()

    def test_150_lines_fails(self):
        text = SKILL_MD.format(description=DESCRIPTION)
        n = len(text.splitlines())
        (self.skill / "SKILL.md").write_text(text + body_lines(150 - n), encoding="utf-8")
        self.assertFails("150")

    def test_500_lines_fails_naming_spec_limit(self):
        text = SKILL_MD.format(description=DESCRIPTION)
        n = len(text.splitlines())
        (self.skill / "SKILL.md").write_text(text + body_lines(500 - n), encoding="utf-8")
        failures = self.assertFails("500")
        self.assertTrue(failures)


class References(Base):
    def ref(self, name):
        return self.skill / "references" / name

    def test_99_lines_fails(self):
        self.ref("step-1-map.md").write_text(body_lines(99), encoding="utf-8")
        self.assertFails("step-1-map.md")

    def test_100_lines_passes(self):
        self.ref("step-1-map.md").write_text(body_lines(100), encoding="utf-8")
        self.assertClean()

    def test_250_lines_passes_and_251_fails(self):
        self.ref("step-1-map.md").write_text(body_lines(250), encoding="utf-8")
        self.assertClean()
        self.ref("step-1-map.md").write_text(body_lines(251), encoding="utf-8")
        self.assertFails("step-1-map.md")

    def test_missing_references_dir_fails(self):
        shutil.rmtree(str(self.skill / "references"))
        self.assertFails("references")

    def test_markdown_link_to_other_reference_fails(self):
        self.ref("step-1-map.md").write_text(
            body_lines(120) + "See [the script step](step-2-script.md).\n", encoding="utf-8"
        )
        self.assertFails("step-1-map.md")

    def test_link_to_other_reference_with_dot_slash_and_fragment_fails(self):
        self.ref("step-1-map.md").write_text(
            body_lines(120) + "See [x](./step-2-script.md#top).\n", encoding="utf-8"
        )
        self.assertFails("step-1-map.md")

    def test_bare_mention_of_other_reference_filename_fails(self):
        self.ref("step-3-compose.md").write_text(
            body_lines(120) + "Details are in step-2-script.md.\n", encoding="utf-8"
        )
        self.assertFails("step-3-compose.md")

    def test_link_back_to_skill_md_is_not_a_reference_link(self):
        self.ref("step-1-map.md").write_text(
            body_lines(120) + "Back to [the skill](../SKILL.md).\n", encoding="utf-8"
        )
        self.assertClean()

    def test_broken_link_in_reference_fails(self):
        self.ref("step-1-map.md").write_text(
            body_lines(120) + "See [x](../scripts/nope.py).\n", encoding="utf-8"
        )
        self.assertFails("nope.py")


class ReferenceSet(Base):
    def test_unexpected_reference_file_fails(self):
        write(self.skill / "references" / "extra.md", "# extra\n" + body_lines(150))
        self.assertFails("extra.md")

    def test_missing_visuals_md_fails(self):
        (self.skill / "references" / "visuals.md").unlink()
        self.assertFails("visuals.md")

    def test_focus_md_missing_fails(self):
        (self.skill / "references" / "focus.md").unlink()
        failures = self.assertFails("focus.md is missing")
        self.assertTrue(any("focus.md" in f.fix for f in failures))

    def test_focus_md_not_linked_fails(self):
        self.edit_skill("Focus: [references/focus.md](references/focus.md)\n", "")
        failures = self.assertFails("focus.md")
        self.assertTrue(any("not linked" in f.what for f in failures))

    def test_six_references_linked_pass(self):
        self.assertEqual(len(REFERENCES), 6)
        self.assertClean()

    def test_focus_md_follows_reference_rules(self):
        ref = self.skill / "references" / "focus.md"
        ref.write_text(body_lines(90), encoding="utf-8")
        self.assertFails("focus.md has 90 lines")
        ref.write_text(body_lines(120) + "Also see step-2-script.md.\n", encoding="utf-8")
        self.assertFails("mentions another reference file")

    def test_reference_not_linked_from_skill_md_fails(self):
        self.edit_skill("Looks: [references/visuals.md](references/visuals.md)\n", "")
        failures = self.assertFails("visuals.md")
        self.assertTrue(any("not linked" in f.what for f in failures))

    def test_mention_without_link_does_not_count_as_linked(self):
        self.edit_skill("Looks: [references/visuals.md](references/visuals.md)\n",
                        "Looks: references/visuals.md and `[x](references/visuals.md)`\n")
        self.assertFails("visuals.md")

    def test_link_resolving_to_the_file_by_another_spelling_counts(self):
        self.edit_skill("[references/visuals.md](references/visuals.md)",
                        "[the looks](./references/../references/visuals.md#top)")
        self.assertClean()

    def test_visuals_md_follows_reference_rules(self):
        ref = self.skill / "references" / "visuals.md"
        ref.write_text(body_lines(90), encoding="utf-8")
        self.assertFails("visuals.md has 90 lines")
        ref.write_text(body_lines(120) + "Also see step-2-script.md.\n", encoding="utf-8")
        self.assertFails("mentions another reference file")
        ref.write_text(body_lines(120) + "See [x](step-2-script.md).\n", encoding="utf-8")
        self.assertFails("links to another reference file")

    def test_hidden_reference_file_fails_but_ds_store_is_ignored(self):
        write(self.skill / "references" / ".extra.md", "# hidden\n" + body_lines(150))
        self.assertFails(".extra.md")
        (self.skill / "references" / ".extra.md").unlink()
        write(self.skill / "references" / ".DS_Store", "x")
        self.assertClean()

    def test_other_reference_mentioning_visuals_md_fails(self):
        (self.skill / "references" / "step-3-compose.md").write_text(
            body_lines(120) + "Details are in visuals.md.\n", encoding="utf-8")
        self.assertFails("step-3-compose.md")


class Music(Base):
    def music(self, name=""):
        return self.skill / "assets" / "music" / name

    def credits(self, text):
        self.music("CREDITS.md").write_text(text, encoding="utf-8")

    def assertMusicFails(self, needle):
        failures = self.run_checks()
        text = "\n".join(f.what for f in failures)
        self.assertTrue(any(f.check == "music" and needle in f.what for f in failures),
                        "expected a music failure mentioning %r, got:\n%s" % (needle, text or "(none)"))

    def test_valid_music_folder_passes(self):
        self.assertClean()

    def test_wav_track_with_credit_passes(self):
        self.music("loop.WAV").write_text("x", encoding="utf-8")
        self.credits(CREDITS + "| loop.WAV | Loop | A | cc0 | https://example.org/loop |\n")
        self.assertClean()

    def test_no_music_folder_fails(self):
        shutil.rmtree(str(self.music()))
        self.assertMusicFails("assets/music")

    def test_empty_music_folder_fails(self):
        shutil.rmtree(str(self.music()))
        self.music().mkdir(parents=True)
        self.assertMusicFails("no audio")

    def test_missing_credits_file_fails(self):
        self.music("CREDITS.md").unlink()
        self.assertMusicFails("CREDITS.md")

    def test_music_file_missing_from_credits_fails(self):
        self.music("extra.mp3").write_text("x", encoding="utf-8")
        self.assertMusicFails("extra.mp3")

    def test_music_credit_not_cc0_fails(self):
        self.credits(CREDITS.replace("| CC0 |", "| CC BY 4.0 |"))
        self.assertMusicFails("CC BY 4.0")

    def test_music_credit_without_source_url_fails(self):
        self.credits(CREDITS.replace("https://example.org/calm-1", "see the site"))
        self.assertMusicFails("calm-1.ogg")
        self.credits(CREDITS.replace("https://example.org/calm-1", ""))
        self.assertMusicFails("calm-1.ogg")

    def test_http_source_fails(self):
        self.credits(CREDITS.replace("https://example.org/calm-1", "http://example.org/calm-1"))
        self.assertMusicFails("calm-1.ogg")

    def test_markdown_link_source_passes(self):
        self.credits(CREDITS.replace("https://example.org/calm-1", "[page](https://example.org/calm-1)"))
        self.assertClean()

    def test_fenced_credits_table_does_not_count(self):
        self.credits("# Music credits\n\n```\n" + CREDITS.split("\n\n", 1)[1] + "```\n")
        self.assertMusicFails("no markdown table")

    def test_fenced_row_is_ignored_in_real_table(self):
        self.credits(CREDITS + "\n```\n| ghost.mp3 | G | A | CC BY | nope |\n```\n")
        self.assertClean()

    def test_duplicate_credits_row_fails(self):
        self.credits(CREDITS + "| calm-1.ogg | Calm One again | Someone | CC0 | https://example.org/calm-1 |\n")
        self.assertMusicFails("listed more than once")

    def test_music_credit_for_missing_file_fails(self):
        self.credits(CREDITS + "| ghost.mp3 | Ghost | A | CC0 | https://example.org/g |\n")
        self.assertMusicFails("ghost.mp3")

    def test_credits_without_table_fails(self):
        self.credits("# Music credits\n\nAll CC0, trust me.\n")
        self.assertMusicFails("table")

    def test_credits_table_missing_column_fails(self):
        self.credits("| File | Title | Author | Licence |\n| - | - | - | - |\n"
                     "| calm-1.ogg | A | B | CC0 |\n| calm-2.mp3 | A | B | CC0 |\n")
        self.assertMusicFails("Source")

    def test_non_audio_file_in_music_folder_fails(self):
        self.music("notes.txt").write_text("x", encoding="utf-8")
        self.assertMusicFails("notes.txt")

    def test_unlisted_audio_extension_fails(self):
        self.music("calm-3.flac").write_text("x", encoding="utf-8")
        self.assertMusicFails("calm-3.flac")

    def test_subfolder_in_music_folder_fails(self):
        self.music("more").mkdir()
        self.assertMusicFails("more")

    def test_symlinked_track_fails(self):
        real = self.root / "elsewhere.ogg"
        real.write_text("x", encoding="utf-8")
        os.symlink(str(real), str(self.music("linked.ogg")))
        self.credits(CREDITS + "| linked.ogg | L | A | CC0 | https://example.org/l |\n")
        self.assertMusicFails("symlink")

    def test_music_is_a_registered_check(self):
        self.assertIn(validate.check_music, validate.CHECKS)
        self.assertEqual(11, len(validate.CHECKS))


class Links(Base):
    def test_broken_relative_link_fails(self):
        self.edit_skill("references/step-2-script.md)", "references/missing.md)")
        self.assertFails("missing.md")

    def test_http_and_anchor_links_are_ignored(self):
        with (self.skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write("[web](https://example.com/x) [anchor](#top) [mail](mailto:a@b.c)\n")
        self.assertClean()

    def test_fragment_is_stripped_before_resolving(self):
        with (self.skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write("[x](references/step-1-map.md#section)\n")
        self.assertClean()

    def test_links_inside_code_fences_are_ignored(self):
        with (self.skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write("```\n[x](nowhere.md)\n```\n")
        self.assertClean()


class Versions(Base):
    def test_claude_plugin_version_mismatch_fails(self):
        self.edit_json(".claude-plugin/plugin.json", lambda d: d.update(version="0.2.0"))
        self.assertFails("version")

    def test_codex_plugin_version_mismatch_fails(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(version="0.2.0"))
        self.assertFails("version")

    def test_marketplace_version_checked_when_present(self):
        self.edit_json(".claude-plugin/marketplace.json", lambda d: d.update(metadata={"version": "0.9.0"}))
        self.assertFails("version")

    def test_marketplace_plugin_entry_version_checked_when_present(self):
        self.edit_json(
            ".claude-plugin/marketplace.json", lambda d: d["plugins"][0].update(version="0.9.0")
        )
        self.assertFails("version")

    def test_marketplace_matching_version_passes(self):
        self.edit_json(".claude-plugin/marketplace.json", lambda d: d.update(metadata={"version": "0.1.0"}))
        self.assertClean()

    def test_missing_manifest_version_fails(self):
        self.edit_json(".claude-plugin/plugin.json", lambda d: d.pop("version"))
        self.assertFails("version")

    def test_manifest_name_must_match_skill(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(name="other"))
        self.assertFails("name")

    def test_manifest_license_must_match_skill(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(license="Apache-2.0"))
        self.assertFails("license")


class Manifests(Base):
    def test_invalid_json_fails(self):
        (self.root / ".claude-plugin" / "plugin.json").write_text("{nope", encoding="utf-8")
        self.assertFails("plugin.json")

    def test_empty_manifest_fails(self):
        (self.root / ".codex-plugin" / "plugin.json").write_text("", encoding="utf-8")
        self.assertFails("plugin.json")

    def test_missing_manifest_fails(self):
        (self.root / ".claude-plugin" / "marketplace.json").unlink()
        self.assertFails("marketplace.json")

    def test_codex_skills_must_start_with_dot_slash(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(skills="skills/"))
        self.assertFails("./")

    def test_codex_skills_absolute_fails(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(skills="/skills/"))
        self.assertFails("./")

    def test_codex_skills_must_resolve_to_dir_with_skill(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(skills="./nowhere/"))
        self.assertFails("nowhere")

    def test_codex_skills_dir_without_skill_md_fails(self):
        (self.root / "other").mkdir()
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(skills="./other/"))
        self.assertFails("other")

    def test_codex_skills_may_not_escape_repo(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.update(skills="./../"))
        self.assertFails("outside")

    def test_codex_skills_missing_fails(self):
        self.edit_json(".codex-plugin/plugin.json", lambda d: d.pop("skills"))
        self.assertFails("skills")

    def test_marketplace_source_must_resolve(self):
        self.edit_json(
            ".claude-plugin/marketplace.json", lambda d: d["plugins"][0].update(source="./nowhere")
        )
        self.assertFails("nowhere")

    def test_marketplace_source_must_have_plugin_json(self):
        (self.root / "sub").mkdir()
        self.edit_json(
            ".claude-plugin/marketplace.json", lambda d: d["plugins"][0].update(source="./sub")
        )
        self.assertFails("sub")

    def test_marketplace_without_plugins_fails(self):
        self.edit_json(".claude-plugin/marketplace.json", lambda d: d.update(plugins=[]))
        self.assertFails("plugins")

    def test_marketplace_must_list_the_plugin(self):
        self.edit_json(
            ".claude-plugin/marketplace.json", lambda d: d["plugins"][0].update(name="something-else")
        )
        self.assertFails("plugin")

    def test_openai_yaml_missing_fails(self):
        (self.skill / "agents" / "openai.yaml").unlink()
        self.assertFails("openai.yaml")

    def test_openai_yaml_empty_fails(self):
        (self.skill / "agents" / "openai.yaml").write_text("", encoding="utf-8")
        self.assertFails("openai.yaml")


class Symlinks(Base):
    def test_missing_symlink_fails(self):
        (self.root / ".claude" / "skills" / "codebase-tour").unlink()
        self.assertFails(".claude/skills/codebase-tour")

    def test_regular_directory_instead_of_symlink_fails(self):
        link = self.root / ".agents" / "skills" / "codebase-tour"
        link.unlink()
        link.mkdir()
        self.assertFails("not a symlink")

    def test_text_file_instead_of_symlink_fails(self):
        link = self.root / ".agents" / "skills" / "codebase-tour"
        link.unlink()
        link.write_text("../../skills/codebase-tour", encoding="utf-8")
        self.assertFails("not a symlink")

    def test_symlink_to_wrong_target_fails(self):
        link = self.root / ".claude" / "skills" / "codebase-tour"
        link.unlink()
        (self.root / "elsewhere").mkdir()
        os.symlink("../../elsewhere", str(link))
        self.assertFails("resolves to")

    def test_absolute_symlink_fails(self):
        link = self.root / ".claude" / "skills" / "codebase-tour"
        link.unlink()
        os.symlink(str(self.skill), str(link))
        self.assertFails("absolute")

    def test_dangling_symlink_fails(self):
        link = self.root / ".agents" / "skills" / "codebase-tour"
        link.unlink()
        os.symlink("../../nope", str(link))
        self.assertFails(".agents/skills/codebase-tour")


class Portability(Base):
    def add(self, text, where="SKILL.md"):
        p = self.skill / where
        with p.open("a", encoding="utf-8") as f:
            f.write(text + "\n")

    def test_arguments_placeholder_fails(self):
        self.add("Use $ARGUMENTS here.")
        self.assertFails("$ARGUMENTS")

    def test_skill_dir_placeholder_fails(self):
        self.add("Run ${CLAUDE_SKILL_DIR}/scripts/x.py", "references/step-2-script.md")
        self.assertFails("CLAUDE_SKILL_DIR")

    def test_dollar_zero_fails(self):
        self.add("First arg is $0.")
        self.assertFails("$0")

    def test_dollar_zero_prefix_of_longer_token_is_not_flagged(self):
        self.add("It costs $05 apiece.")
        self.assertClean()

    def test_shell_injection_fails(self):
        self.add("Branch: !`git branch`")
        self.assertFails("!`")

    def test_claude_only_key_in_body_fails(self):
        self.add("allowed-tools: Read", "references/step-3-compose.md")
        self.assertFails("allowed-tools")

    def test_claude_only_key_in_reference_frontmatter_fails(self):
        p = self.skill / "references" / "step-4-deliver.md"
        p.write_text("---\nmodel: opus\n---\n" + body_lines(120), encoding="utf-8")
        self.assertFails("model")

    def test_word_model_in_prose_is_fine(self):
        self.add("The model: a small one, is used.", "references/step-3-compose.md")
        self.assertClean()

    def test_tool_name_read_tool_fails(self):
        self.add("Use the Read tool to open it.")
        self.assertFails("Read tool")

    def test_tool_name_bash_fails(self):
        self.add("Run it in Bash.", "references/step-1-map.md")
        self.assertFails("Bash")

    def test_tool_name_ask_user_question_fails(self):
        self.add("Call AskUserQuestion.")
        self.assertFails("AskUserQuestion")

    def test_tool_names_grep_glob_apply_patch_task_subagent_fail(self):
        for word in ("Grep", "Glob", "apply_patch", "Task tool", "subagent_type"):
            with self.subTest(word=word):
                self.setUp_again()
                self.add("uses %s" % word)
                self.assertFails(word)

    def test_lowercase_grep_is_fine(self):
        self.add("Use grep to search, or a glob pattern.")
        self.assertClean()

    def test_composition_code_fails(self):
        for snippet in ("<script src=x>", "gsap.to(x)", "tl.timeline(", "@keyframes spin",
                        '<div class="clip">', '<div data-start="0">'):
            with self.subTest(snippet=snippet):
                self.setUp_again()
                self.add(snippet, "references/step-3-compose.md")
                failures = self.run_checks()
                self.assertTrue(any("composition" in f.what for f in failures), snippet)

    def test_checks_cover_nested_markdown_files(self):
        write(self.skill / "references" / "extra" / "note.md", "Use $ARGUMENTS\n")
        self.assertFails("$ARGUMENTS")

    def test_failure_reports_file_and_line(self):
        self.add("clean line\nuse $ARGUMENTS")
        failures = self.assertFails("$ARGUMENTS")
        self.assertTrue(any("SKILL.md:" in f.what for f in failures))

    def setUp_again(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        make_repo(self.root)
        self.skill = self.root / "skills" / "codebase-tour"


class FailureText(Base):
    def test_every_failure_has_nonempty_what_and_fix(self):
        self.edit_skill("name: codebase-tour", "name: Bad_Name")
        self.add_bad_stuff()
        failures = self.run_checks()
        self.assertTrue(failures)
        for f in failures:
            self.assertTrue(f.what.strip())
            self.assertTrue(f.fix.strip())

    def add_bad_stuff(self):
        with (self.skill / "SKILL.md").open("a", encoding="utf-8") as fh:
            fh.write("Use $ARGUMENTS and [x](gone.md)\n")
        (self.root / ".claude-plugin" / "plugin.json").write_text("{", encoding="utf-8")


class LinkForms(Base):
    def add(self, text):
        with (self.skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write(text + "\n")

    def test_reference_style_link_to_missing_file_fails(self):
        self.add("See [the map][m].\n\n[m]: references/nope.md")
        self.assertFails("nope.md")

    def test_reference_style_link_to_existing_file_passes(self):
        self.add("See [the map][m].\n\n[m]: references/step-1-map.md")
        self.assertClean()

    def test_reference_definition_with_title_and_fragment(self):
        self.add('[m]: references/step-1-map.md#top "Map"')
        self.assertClean()
        self.add('[n]: references/gone.md "Gone"')
        self.assertFails("gone.md")

    def test_reference_style_http_definition_ignored(self):
        self.add("[w]: https://example.com/x")
        self.assertClean()

    def test_html_href_to_missing_file_fails(self):
        self.add('<a href="references/nope.md">x</a>')
        self.assertFails("nope.md")

    def test_html_src_to_missing_file_fails(self):
        self.add("<img src='assets/nope.png'>")
        self.assertFails("nope.png")

    def test_html_href_to_existing_file_passes(self):
        self.add('<a href="references/step-1-map.md">x</a>')
        self.assertClean()

    def test_html_href_http_and_anchor_ignored(self):
        self.add('<a href="https://example.com">x</a> <a href="#top">y</a>')
        self.assertClean()

    def test_reference_style_link_to_other_reference_file_fails(self):
        (self.skill / "references" / "step-1-map.md").write_text(
            body_lines(120) + "[x][a]\n\n[a]: step-2-script.md\n", encoding="utf-8"
        )
        self.assertFails("step-1-map.md")

    def test_definition_inside_code_fence_ignored(self):
        self.add("```\n[m]: nowhere.md\n```")
        self.assertClean()


class MorePlaceholders(Base):
    def add(self, text):
        with (self.skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write(text + "\n")

    def test_braced_arguments_fails(self):
        self.add("Use ${ARGUMENTS} here.")
        self.assertFails("ARGUMENTS")

    def test_positional_placeholders_fail(self):
        for n in range(1, 10):
            with self.subTest(n=n):
                self.setUp_again()
                self.add("The argument is $%d." % n)
                self.assertFails("$%d" % n)

    def test_plugin_root_fails(self):
        self.add("Run ${CLAUDE_PLUGIN_ROOT}/x.py")
        self.assertFails("CLAUDE_PLUGIN_ROOT")

    def test_skill_dir_still_fails(self):
        self.add("Run ${CLAUDE_SKILL_DIR}/x.py")
        self.assertFails("CLAUDE_SKILL_DIR")

    def test_prices_are_not_placeholders(self):
        self.add("It costs $0.50, or $1.25, or $10 or $0.")
        failures = self.run_checks()
        # "$0." at a sentence end is a bare $0 and is flagged; the priced ones are not
        whats = [f.what for f in failures]
        self.assertEqual(1, len(whats), whats)
        self.assertIn("$0", whats[0])

    def test_dollar_zero_point_digit_is_fine(self):
        self.add("It costs $0.50.")
        self.assertClean()

    def test_bare_dollar_zero_fails(self):
        self.add("First is $0 and then more.")
        self.assertFails("$0")

    def setUp_again(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        make_repo(self.root)
        self.skill = self.root / "skills" / "codebase-tour"


class MoreToolNames(Base):
    def test_more_tool_names_fail(self):
        for word in ("Write tool", "Edit tool", "WebFetch", "WebSearch", "Agent tool",
                     "NotebookEdit", "TodoWrite", "shell tool", "apply_patch"):
            with self.subTest(word=word):
                shutil.rmtree(self.tmp, ignore_errors=True)
                self.tmp = tempfile.mkdtemp()
                self.root = Path(self.tmp)
                make_repo(self.root)
                self.skill = self.root / "skills" / "codebase-tour"
                with (self.skill / "SKILL.md").open("a", encoding="utf-8") as f:
                    f.write("Please use %s now.\n" % word)
                self.assertFails(word)

    def test_plain_words_are_fine(self):
        with (self.skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write("Write the file, edit it, search the web, ask an agent, use a shell.\n")
        self.assertClean()


class DuplicateKeys(Base):
    def test_duplicate_top_level_key_fails_even_if_identical(self):
        self.edit_skill("license: MIT\n", "license: MIT\nlicense: MIT\n")
        self.assertFails("duplicate")

    def test_duplicate_metadata_key_fails(self):
        self.edit_skill('  version: "0.1.0"\n', '  version: "0.1.0"\n  version: "0.1.0"\n')
        self.assertFails("duplicate")

    def test_parser_records_duplicates(self):
        fm, errors = validate.parse_frontmatter("---\nname: a\nname: a\n---\n")
        self.assertEqual(["name"], sorted(fm.duplicates))


class NoUnpublishedDocReferences(unittest.TestCase):
    """docs/BUILD.md is not published, so nothing that ships may point at it."""

    def test_no_build_md_references(self):
        root = Path(os.path.dirname(os.path.abspath(__file__))).parent
        for rel in ("README.md", "docs/other-agents.md", "scripts/validate.py",
                    ".github/workflows/ci.yml"):
            text = (root / rel).read_text(encoding="utf-8")
            self.assertNotIn("BUILD.md", text, rel)


class CiWorkflow(unittest.TestCase):
    def setUp(self):
        root = Path(os.path.dirname(os.path.abspath(__file__))).parent
        self.text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    def test_read_only_token(self):
        self.assertRegex(self.text, r"(?m)^permissions:\s*\n\s+contents: read\s*$")

    def test_job_timeout(self):
        self.assertIn("timeout-minutes: 15", self.text)

    def test_push_only_on_main_plus_pull_request(self):
        self.assertRegex(self.text, r"(?m)^  push:\s*\n\s+branches: \[main\]")
        self.assertRegex(self.text, r"(?m)^  pull_request:")

    def test_node_22(self):
        self.assertRegex(self.text, r'node-version: "22"')

    def test_python_floor_runs_on_an_ubuntu_that_has_it(self):
        # ubuntu-latest (26.04) has no Python 3.9 for setup-python; 24.04 does.
        self.assertRegex(self.text, r'python: \["3\.9"')
        self.assertIn("os: [ubuntu-24.04, macos-latest]", self.text)

    def test_macos_runs_only_the_newest_python(self):
        # macOS arm64 runners are scarce; one macOS job (3.14) keeps pushes from stalling in the queue.
        self.assertRegex(self.text, r'(?m)^        exclude:\s*\n\s+- os: macos-latest\s*\n\s+python: "3\.9"\s*$')

    def test_action_majors_pinned(self):
        for pin in ("actions/checkout@v4", "actions/setup-python@v5", "actions/setup-node@v4"):
            self.assertIn(pin, self.text)


class GitAttributesAndPrompt(Base):
    def ga(self, text):
        (self.root / ".gitattributes").write_text(text, encoding="utf-8")

    def test_missing_gitattributes_fails(self):
        (self.root / ".gitattributes").unlink()
        self.assertFails(".gitattributes")

    def test_missing_one_symlink_line_fails(self):
        self.ga(".claude/skills/codebase-tour -text\n")
        self.assertFails(".agents/skills/codebase-tour")

    def test_line_without_minus_text_fails(self):
        self.ga(".claude/skills/codebase-tour -text\n.agents/skills/codebase-tour text\n")
        self.assertFails(".agents/skills/codebase-tour")

    def test_line_with_no_attribute_fails(self):
        self.ga(".claude/skills/codebase-tour\n.agents/skills/codebase-tour -text\n")
        self.assertFails(".claude/skills/codebase-tour")

    def test_minus_text_among_other_attributes_passes(self):
        self.ga(".claude/skills/codebase-tour binary -text\n.agents/skills/codebase-tour -text eol=lf\n")
        self.assertClean()

    def test_commented_out_line_does_not_count(self):
        self.ga("# .claude/skills/codebase-tour -text\n.agents/skills/codebase-tour -text\n")
        self.assertFails(".claude/skills/codebase-tour")

    def test_default_prompt_missing_fails(self):
        (self.skill / "agents" / "openai.yaml").write_text(
            "interface:\n  display_name: 'Codebase Tour'\n", encoding="utf-8")
        self.assertFails("default_prompt")

    def test_default_prompt_without_skill_name_fails(self):
        (self.skill / "agents" / "openai.yaml").write_text(
            "interface:\n  default_prompt: 'give me a tour'\n", encoding="utf-8")
        self.assertFails("default_prompt")

    def test_default_prompt_with_skill_name_passes(self):
        (self.skill / "agents" / "openai.yaml").write_text(
            'interface:\n  default_prompt: "Use $codebase-tour on this repo"\n', encoding="utf-8")
        self.assertClean()


class ReadmeContent(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.path.dirname(os.path.abspath(__file__))).parent

    def read(self, rel):
        return (self.root / rel).read_text(encoding="utf-8")

    def test_readme_discloses_telemetry_setting(self):
        self.assertIn("HYPERFRAMES_NO_TELEMETRY=1", self.read("README.md"))

    def test_readme_output_tree_lists_composition_brief(self):
        self.assertIn("composition-brief.md", self.read("README.md"))

    def test_codex_plugin_form_has_dollar_prefix(self):
        for rel in ("README.md", "docs/other-agents.md"):
            text = self.read(rel)
            self.assertIn("$codebase-tour:codebase-tour", text, rel)
            self.assertNotRegex(text, r"(?<![$/])codebase-tour:codebase-tour", rel)


if __name__ == "__main__":
    unittest.main()
