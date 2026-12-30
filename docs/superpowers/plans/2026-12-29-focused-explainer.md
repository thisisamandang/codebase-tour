# Focused Explainer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A focus (file, folder, function or feature question) makes a 60 s focused explainer of
that code as it stands: what it is for, what touches it, one real example through it, and what to
know before changing it. A run with no focus still makes the v0.2 whole-repo tour.

**Architecture:** Instruction changes plus checker changes. The skill never contains composition
code.
- A new `references/focus.md` holds the focused rules for steps 1, 2 and 4.
- `codemap.json` gains a `focus` object, which `check_refs.py codemap` enforces.
- `tour-plan.md` gains a `Kind:` header, which `check_refs.py plan` enforces together with a
  "before you change it" scene.
- Steps 3 and 4 are shared with the whole-repo tour.
- The render-and-judge loop is the acceptance test.

**Tech Stack:** Markdown skill files; Python 3.9+ standard library (`check_refs.py`,
`validate.py`, `unittest`); Hyperframes CLI via npx; ffmpeg/ffprobe.

**Spec:** `docs/superpowers/specs/2026-12-29-focused-explainer-design.md`. It amends
`docs/BUILD.md`, which is gitignored. Where they disagree, the design wins and BUILD.md is
updated in Task 7.

## Global Constraints

- **Git:**
  - No git commands that change state (no add, commit, push, tag, branch or init). Aman handles
    git, so every "commit" point in this plan means "stop; no commit".
  - Do not change the version (it stays 0.2.0) unless Aman asks.
- **Portability (BUILD 2.2) and best practices (BUILD 8)** apply in every skill file:
  - frontmatter only `name`, `description`, `license`, `metadata`;
  - no Claude Code-only frontmatter, placeholders, `!` injection or agent tool names;
  - `<skill-dir>` in words; works without subagents;
  - never name or depend on `superpowers` inside the skill.
- **SKILL.md:**
  - under 150 lines (it is at 149: every added line needs a cut);
  - do not lengthen lines to save line count;
  - the description stays one line, ≤1024 characters.
- **References:**
  - every reference file is 100-250 lines;
  - reference files never link to or mention each other; `SKILL.md` is the only place that
    points at them;
  - `visuals.md` and `focus.md` are the two named exceptions to "one reference per step";
  - `focus.md` is linked under steps 1, 2 and 4 as "Also read, when focused".
- **Composition code:** none in the skill. Steps 3 and 4 stay shared; the only step-3 addition
  allowed is one visuals.md sentence on the ring and stacked lanes.
- **Hyperframes commands** run in a subshell from inside `<output-dir>` with
  `HYPERFRAMES_NO_TELEMETRY=1`. No `feedback`, and no `media-use` sign-in, `resolve` or
  `generate`.
- **Checks:**
  - never weaken or skip a check to pass;
  - tests come first for every checker change (show them failing);
  - Python must run on 3.9 (the CI matrix is 3.9 and 3.12).
- **Never-read files:** never open `examples/tiny-api/.env` or any file on the never-read list.
- **Exact values (from the design):**
  - **Too big:** a focus over about 500 source lines or 6 source files (tests, config, styles and
    generated files not counted) is narrowed, never refused.
  - **Keep and breaks:** `keep` has 1-2 entries; `breaks` 0-2.
  - **Modules:** still 4-8.
  - **Spine at 60 s (8 scenes):** hook 1, where it sits 1, inside it 4, before you change it 1,
    where to start 1.
  - **Layouts:** `flow`, `layers`, `hub` and `ring`. In vertical format the ring becomes three
    stacked lanes: callers on top, the focus in the middle, called code at the bottom.

## Formats (fixed here; Tasks 2, 3, 5 and 6 use them)

`codemap.json`, focused run (`focus` stays `null` for a whole-repo run; old text values remain
legal):

```json
"focus": {
  "asked": "<the user's words>",
  "target": {"name": "<plain name>", "refs": [<ref>, ...]},
  "callers": [{"what": "<caller>", "refs": [<ref>, ...]}],
  "calls":   [{"what": "<called code>", "refs": [<ref>, ...]}],
  "tests":   [{"what": "<what the test proves>", "refs": [<ref>, ...]}],
  "keep":    [{"rule": "<rule the code enforces>", "refs": [<ref>, ...]}],
  "breaks":  [{"what": "<what depends on the rule>", "refs": [<ref>, ...]}]
}
```

- **"Target files"** are the normalised `file` values of `focus.target.refs`.
- **The trace rule:**
  - with 3 or more steps, every step except the first and the last has at least one ref in a
    target file;
  - with 1 or 2 steps, at least one step does.
- **`start_here[0].file`** must be a target file.

`tour-plan.md` header line, next to `Voice:` and `Music:`:

```
Kind: focused        or        Kind: whole repo
```

- **One `Kind:` line.** The value is case-insensitive and must match the codemap: a `focus`
  object means `focused`; `null` or text means `whole repo`. Without a codemap beside the plan,
  the line is checked for form only.
- **A focused plan needs a "before you change it" scene:** at least one scene's `refs:` contains
  a ref in the same file as a `focus.keep` ref, with overlapping lines. Without a codemap beside
  the plan, the summary notes "keep scene not checked".
- **`Layout:`** in `## Visual map` also accepts `ring`.

## Review Focus

1. **Old codemap with `"focus": "some text"`:** passes the codemap gate unchanged, prints the note
   "focused checks not run", and its plan must say `Kind: whole repo`. Test in Task 2 (codemap)
   and Task 3 (plan).
2. **Target refs written as `./src/x.js` versus trace refs written as `src/x.js`:** the trace and
   start_here rules match them after normalisation, with no false FAIL. Test in Task 2.
3. **`focus.target` or a `keep` ref pointing at `.env`:** FAIL with the never-read fix, and the
   file is never opened. Test in Task 2.
4. **`Kind: focused` with `"focus": null` beside it, or `Kind: whole repo` with a focus object:**
   FAIL naming both values. Test in Task 3.
5. **A focused plan whose only scene citing the keep file uses non-overlapping lines:** FAIL. Lines
   that touch the keep range exactly at its edge pass. Test in Task 3.

---

### Task 1: Rollback copy and baseline renders (no repo edits)

**Files:** scratchpad only. Copy `skills/codebase-tour/` to `<scratchpad>/v02-skill/` before any
other task edits it.

- [ ] **Step 1:** Copy the skill folder and check that `diff -r` between the copy and the live
  folder prints nothing.
- [ ] **Step 2: v0.2 baseline render.** Run in the background, alongside Tasks 2-4. A fresh agent
  uses the copy `<scratchpad>/v02-skill/` as the skill, on `examples/tiny-api`, with Prompt E:
  `/codebase-tour tell me what is happening in src/services/orderService.js --yes`.
  - Expected: a `tour-output-*` folder with `tour.mp4` of 51-69 s, and every gate passing.
  - Record the folder name.
- [ ] **Step 3: no-skill baseline.** A fresh agent with no skill makes a 60 s Hyperframes video
  answering the same question for the same repo, into `examples/tiny-api/tour-output-baseline-focused/`.
  It follows the same safety rules (never open `.env`).
- [ ] **Step 4:** Stop; no commit.

### Task 2: check_refs.py codemap mode: the focus object

**Files:**
- Modify: `skills/codebase-tour/scripts/check_refs.py` (`run_codemap`, plus new helpers near
  `check_trace`)
- Test: `skills/codebase-tour/scripts/test_check_refs.py` (new class `FocusCodemapTests(CodemapTestCase)`)

**Interfaces:**
- Produces:
  - `MIN_KEEP = 1`, `MAX_KEEP = 2`, `MAX_BREAKS = 2`, `FOCUS_KEYS = ("asked", "target",
    "callers", "calls", "tests", "keep", "breaks")`;
  - `focus_target_files(data: Any) -> Optional[Set[str]]`: normalised target files, or `None`
    when `focus` is not an object;
  - `check_focus(report: Report, repo: str, data: Dict[str, Any]) -> None`, called from
    `run_codemap` after `check_trace`;
  - `Report.focus_note`: `"focused checks not run"` when `focus` is a non-empty string. It is
    printed in the summary the same way `coverage_note` is.
- Consumes: `normal_path`, `check_ref_list`, `check_file`.

- [ ] **Step 1: Write failing tests.** Each test builds a codemap from the existing valid fixture
  plus a `focus` object pointing at fixture files.
  - `test_valid_focus_object_passes`
  - `test_focus_null_passes_without_note`
  - `test_focus_text_passes_with_note`: exit 0; stdout contains `focused checks not run`.
  - `test_focus_missing_key_fails`: one per key in `FOCUS_KEYS`; the problem line names the key.
  - `test_focus_asked_empty_fails`
  - `test_focus_target_name_empty_fails`
  - `test_focus_target_without_refs_fails`
  - `test_focus_callers_empty_fails`
  - `test_focus_calls_and_tests_empty_pass`
  - `test_focus_keep_zero_fails`
  - `test_focus_keep_three_fails`
  - `test_focus_breaks_three_fails`
  - `test_focus_entry_without_what_fails`
  - `test_focus_keep_entry_without_rule_fails`
  - `test_focus_entry_without_refs_fails`
  - `test_focus_ref_into_env_fails_with_excluded_fix` (Review Focus 3)
  - `test_focus_middle_step_outside_target_fails`: the problem names `trace.steps[i]`.
  - `test_focus_first_and_last_steps_may_sit_outside_target`
  - `test_focus_middle_step_may_also_cite_a_neighbour`: one ref in the target plus one outside
    passes.
  - `test_focus_two_step_trace_needs_one_step_in_target`
  - `test_focus_target_paths_normalised` (Review Focus 2): `./src/a.js` against `src/a.js`.
  - `test_focus_start_here_first_must_be_target_file`
  - `test_focus_object_not_a_dict_or_string_or_null_fails`: for example, a list.
- [ ] **Step 2:** Run `python3 -m unittest test_check_refs` from the scripts folder. Expected: the
  new tests FAIL and every existing test passes.
- [ ] **Step 3:** Implement `focus_target_files` and `check_focus`. Each Fix text says what to
  write, in the file's existing style.
- [ ] **Step 4:** Run the tests. Expected: everything passes, and the existing count (304) plus
  the new tests run.
- [ ] **Step 5:** Stop; no commit.

### Task 3: check_refs.py plan mode: Kind line, ring layout, keep scene

**Files:**
- Modify: `check_refs.py` (`check_header` or a new `check_kind`; `LAYOUTS`; `run_plan`)
- Test: `test_check_refs.py` (new class `FocusPlanTests`)

**Interfaces:**
- Consumes: `focus_target_files`, and `load_codemap` (existing).
- Produces:
  - `KIND_LINE` regex;
  - `check_kind(report: Report, header: List[str], codemap: Any) -> Optional[str]`, which returns
    `"focused"`, `"whole repo"` or `None`;
  - `check_keep_scene(report: Report, scenes: List[Tuple[str, List[str]]], codemap: Any) -> None`;
  - `Report.keep_note`: `"keep scene not checked"`;
  - `LAYOUTS = ("flow", "layers", "hub", "ring")`.

- [ ] **Step 1: Write failing tests.**
  - `test_kind_missing_fails`
  - `test_kind_twice_fails`
  - `test_kind_bad_value_fails`
  - `test_kind_case_insensitive_passes`
  - `test_kind_focused_with_null_focus_fails` (Review Focus 4)
  - `test_kind_whole_repo_with_focus_object_fails` (Review Focus 4)
  - `test_kind_whole_repo_with_text_focus_passes` (Review Focus 1)
  - `test_kind_without_codemap_checks_form_only`
  - `test_focused_plan_with_keep_scene_passes`
  - `test_focused_plan_without_keep_scene_fails`
  - `test_keep_scene_same_file_non_overlapping_fails` (Review Focus 5)
  - `test_keep_scene_touching_edge_passes`
  - `test_focused_plan_without_codemap_notes_keep_not_checked`
  - `test_layout_ring_passes`

  Update the existing plan fixtures to carry `Kind: whole repo`. This is a fixture update, not a
  weakened check; record it in the report.
- [ ] **Step 2:** Run the tests. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement. The Kind check runs alongside `check_music`, and the keep-scene check
  runs after the scenes.
- [ ] **Step 4:** Run the tests and check the examples. Expected:
  - every test passes;
  - a scratchpad copy of `examples/tiny-api/tour-output-2026-12-29-074015/` (`tour-plan.md`
    plus `codemap.json`), with `Kind: whole repo` added to the plan header, passes
    `check_refs.py plan`; without the line it fails on `Kind:` only;
  - `python3 scripts/validate.py` passes 11/11.
- [ ] **Step 5:** Stop; no commit.

### Task 4: validate.py: focus.md is an expected reference

**Files:**
- Modify: `scripts/validate.py` (`EXPECTED_REFERENCES`, and the Fix text in `check_references`)
- Test: `scripts/test_validate.py`

- [ ] **Step 1: Write failing tests.**
  - `test_focus_md_missing_fails`
  - `test_focus_md_not_linked_fails`
  - `test_six_references_linked_pass`

  Update the existing fixtures to include a linked `focus.md` of 100+ lines.
- [ ] **Step 2:** Run the tests. Expected: they FAIL.
- [ ] **Step 3:** Implement. The Fix text names the four step files, visuals.md and focus.md.
- [ ] **Step 4:** Run the tests. Expected: they pass. `validate.py` on the real repo now FAILS
  only on the missing focus.md; Task 5 fixes that, so record the failure.
- [ ] **Step 5:** Stop; no commit.

### Task 5: references/focus.md

**Files:**
- Create: `skills/codebase-tour/references/focus.md` (100-250 lines)

Contents, in this order, all taken from the design:
1. When a run is focused.
2. Resolving the focus:
   - a path;
   - a question or feature name;
   - too big (narrow, don't refuse; recorded in `notes`; shown at approval or in the summary);
   - missing, unfindable or never called (the existing nearest-alternative rule);
   - a never-read path (refuse and say why).
3. The focus object, with the Formats block above and the rules for each field.
4. Modules for a focused run: inner pieces plus direct neighbours.
5. The trace rule and the example input.
6. `start_here`.
7. The focused spine table (the design's five beats, with longer durations adding "Inside it"
   scenes first).
8. The `Kind:` line and the "before you change it" scene: the keep rule as a short line with its
   code; the covering test or "no test covers this"; the `breaks` caller lit on the map.
9. The ring layout and vertical stacked lanes, as the map's shape (no composition code).
10. TOUR.md's `## Before you change it` section and the chapter names.
11. A failure table: one row per new check_refs problem, giving what to do.

- [ ] **Step 1:** Write the file. It never names another reference file.
- [ ] **Step 2:** Check that the example focus object in the file passes when pasted into a
  fixture codemap and run through `check_refs.py codemap` against `examples/tiny-api`.
- [ ] **Step 3:** Stop; no commit.

### Task 6: SKILL.md, step 1, step 2, visuals.md

**Files:**
- Modify: `SKILL.md`, `references/step-1-map.md`, `references/step-2-script.md` and
  `references/visuals.md`

- [ ] **Step 1: SKILL.md.**
  - The focus row: `a path, a feature, or a question; makes a focused explainer`.
  - Add `Also read, when focused: [references/focus.md](references/focus.md)` under steps 1, 2
    and 4.
  - Add one sentence saying what a focused run is.
  - Step 2's gate names the `Kind:` line.
  - Tighten other lines to stay under 150.
  - Add the trigger phrase "explain this file or feature as a video" to the description only if
    it fits naturally.
- [ ] **Step 2: step-1-map.md.** Replace the "With a focus" paragraph with one line: "With a
  focus, the focused rules replace sections 4 and 5's trace and parts guidance". The line says
  this without naming focus.md (SKILL.md links it). In the codemap template, `focus` stays `null`
  with a note that a focused run writes an object.
- [ ] **Step 3: step-2-script.md.**
  - The `focus` row points at the focused rules.
  - The plan template header gains `Kind: whole repo`.
  - The failure table gains `Kind:` rows.
- [ ] **Step 4: visuals.md.** Add one or two sentences: the ring layout (focus centred,
  neighbours around it) is built like the hub; in vertical format it becomes three stacked lanes.
- [ ] **Step 5: Verify.**
  - `python3 scripts/validate.py` reports OK 11/11;
  - both test suites pass;
  - the line counts are within their caps (SKILL <150; references 100-250).
- [ ] **Step 6:** Stop; no commit.

### Task 7: Spec, README and evals

**Files:**
- Modify: `docs/BUILD.md` (gitignored), `README.md`, `evals/cases.md`, and the design status line

- [ ] **Step 1: BUILD.md.**
  - The options row.
  - BUILD 8 #3's second named exception (focus.md).
  - A section 10 addendum dated 2026-12-29 pointing at the design.
- [ ] **Step 2: README.md.**
  - The focus option, with one example each for a file and a feature question.
  - A "How it works" line on focused runs.
  - Limitations, after Task 8.
- [ ] **Step 3: evals/cases.md.**
  - Prompts E-H, as in the design.
  - Rewrite tiny-api Prompt B and web-app Prompt B to expect focused explainers (web-app Prompt B
    exercises the stacked lanes).
  - A "Blind comparison (focused)" section: three videos, the seven v0.2 criteria, the four
    comprehension questions, at most 3 rounds.
  - Add the trigger prompts "explain src/app.js as a video" (should start) and "what does
    orderService.js do?" (should not start: a text question).
- [ ] **Step 4:** Stop; no commit.

### Task 8: Render, judge, iterate (acceptance)

- [ ] **Step 1: Renders,** each by a fresh agent with the live skill. Notes go to the scratchpad.
  - **Prompt E** on tiny-api.
  - **Prompt F** on web-app (`"how does voting work" --no-voice`).
  - **Prompt G:** a `.env` focus on tiny-api. Expected: refused, `.env` never opened, and no
    render.
  - **Prompt H** on web-app (`server/ --yes`). Expected: the narrowing is in `notes`, the hook
    and `skipped`.
  - **web-app Prompt B** (vertical).
  - **Prompt A** on tiny-api, as the whole-repo regression. Expected: `Kind: whole repo`, and
    every gate passes.
- [ ] **Step 2: Gates.** For every render, check ffprobe duration, audio streams and size, then
  look at a contact sheet.
- [ ] **Step 3: Blind judge** on Prompt E. Label the three videos randomly; the judge gets frames,
  the transcript and the repo.
  - Success: the new video answers all four questions correctly and has the highest
    seven-criterion total.
  - Otherwise, change the instructions (never the examples or the checks) and repeat, up to 3
    rounds.
- [ ] **Step 4: Trigger prompts.** Re-run them if the description changed.
- [ ] **Step 5: Record and finish.**
  - Record results in `evals/cases.md` and finish the README limitations.
  - Set the design status to implemented.
  - Aman watches the final Prompt E video.
  - Stop; no commit.
