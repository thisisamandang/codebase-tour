# Tours That Move (codebase-tour v0.2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make codebase-tour videos stop feeling like a slideshow: a visual map with a colour and icon per part, a motion line per scene, a bundled CC0 music bed and sparse sound effects, at a 60 s default, with every on-screen word still checked.

**Architecture:** Instruction changes only on the video side (the skill never contains composition code): a new `references/visuals.md` holds the visual analysis, motion, pacing and audio rules; step 2 writes a `## Visual map`, a `Music:` header and a `motion:` bullet per scene; step 3 copies the music and effects and briefs Hyperframes. `check_refs.py plan` and `validate.py` gain checks for the new plan parts and the music folder. The render-and-judge loop is the acceptance test.

**Tech Stack:** Markdown skill files; Python 3.9+ standard library (`check_refs.py`, `validate.py`, `unittest`); Hyperframes CLI via npx; ffmpeg/ffprobe.

**Spec:** `docs/superpowers/specs/2026-12-29-tour-motion-design.md` (amends `docs/BUILD.md`, which is gitignored; where they disagree, the design wins and BUILD.md is updated in Task 7).

## Global Constraints

- No git commands that change state (no add, commit, push, tag, branch, init). Aman handles git. Every "commit" point in this plan is "stop; no commit".
- Portability (BUILD 2.2) and best practices (BUILD 8) in every skill file: frontmatter only `name`, `description`, `license`, `metadata`; no Claude Code-only frontmatter, placeholders, `!` injection or agent tool names; `<skill-dir>` in words; neutral verbs; works without subagents. Never name or depend on `superpowers` inside the skill.
- `SKILL.md` under 150 lines (now 149: every added line needs a cut); description unchanged (427 chars, one line). Do not lengthen lines to save line count.
- Every reference file 100-250 lines; reference files never link to or mention each other; `SKILL.md` is the only place that points at them. `visuals.md` is the one named exception to "one reference per step".
- No Hyperframes composition code in the skill.
- Hyperframes commands run in a subshell from inside `<output-dir>` with `HYPERFRAMES_NO_TELEMETRY=1`; no `feedback`, no `media-use` sign-in, `resolve` or `generate`.
- Never weaken or skip a check to pass. Tests first for every checker change (show them failing).
- Python must run on 3.9 (CI matrix 3.9 and 3.12).
- Never open `examples/tiny-api/.env` or any file on the never-read list.
- Exact values (from the design): default duration 60 s → `round(60/7.5)` = 8 scenes; layouts `flow`, `layers`, `hub`; colours `#rrggbb`, distinct per part; icons one or two words naming a drawn shape; music under voice 0.12-0.15 volume, about 0.3 where nobody speaks, fade in over the first 1 s and out over the last 2 s; at most one sound effect per scene, 0.4-0.6 volume, only on arrivals, camera moves and the close; text enters in 0.3-0.6 s, then holds about 0.8 s for a 1-3 word label, about 0.3 s per word for a sentence, minimum 1.2 s; the hook lands within the first 3 s; banned effects: glitch, camera shake, chromatic split, particles, colour washes.
- Music: CC0 / public domain only, licence confirmed on the source's own page, shown to Aman before any file enters the repo. FreePD (closed) and Pixabay (standalone-distribution ban) are out.
- Sound effects come from the installed `media-use` skill's `audio/assets/sfx/` (they are never copied into this repo).

## Plan formats (fixed here; Tasks 2, 4, 5, 6 all use them)

Header line, next to `Voice:` above the first `##` section:

```
Music: <file name in <skill-dir>/assets/music/>      or      Music: none (--no-music)
```

Section, after the header and before `## Storyboard`:

```markdown
## Visual map

Layout: flow - <one sentence on why, from how the parts call each other>
- <module id>: colour #1f6feb, icon shield
- <module id>: colour #e3b341, icon box
```

`Layout:` value is `flow`, `layers` or `hub`, then ` - ` and the reason. Part lines accept `colour` or `color`. Each storyboard scene gains a fourth bullet:

```
- motion: <what moves and when, in words; never code or a registry item name>
```

## Review Focus

1. Two parts given the same colour in different case (`#1F6FEB` and `#1f6feb`): must FAIL as a duplicate. Test in Task 2.
2. `Music:` naming a path (`../x.mp3`, `music/x.mp3`, an absolute path) or a name differing only in case from a bundled file: must FAIL; only a bare file name that exists in the music folder passes. Test in Task 2.
3. A plan checked without `codemap.json` beside it: the visual map is still checked for format and duplicate colours, and the summary notes that part coverage was not checked (the same way grounding notes it today). Test in Task 2.
4. `--no-voice` without `--no-music`: the plan has `Voice: none (--no-voice)` and a real `Music:` track and passes; step 3's brief uses the 0.3 "nobody speaks" level throughout; step 4 expects one audio stream. Test (plan passes) in Task 2; brief and gate wording in Task 5.
5. `--no-voice --no-music` together: a silent film, and step 4's gate expects no audio stream. Wording in Task 5; exercised by the cli-tool run in Task 8.

---

### Task 1: Rollback copy and CC0 music candidates (stops for Aman)

**Files:**
- Create: `<scratchpad>/v01-skill/` (a full copy of `skills/codebase-tour/`, not in the repo)
- Create: `<scratchpad>/music-candidates/` (downloads, each in its own new empty folder) and `<scratchpad>/music-candidates/REPORT.md`

**Interfaces:**
- Produces: `<scratchpad>/v01-skill/` is the rollback point and the skill used for the equal-length v0.1 render in Task 8. `REPORT.md` lists candidates for Aman's licence review, which gates Task 6.

- [ ] **Step 1: Copy the skill:** `cp -R skills/codebase-tour <scratchpad>/v01-skill` (follow no symlinks out of the folder). Verify with `diff -r skills/codebase-tour <scratchpad>/v01-skill` printing nothing.
- [ ] **Step 2: Find 4-6 CC0 candidates** (OpenGameArt first; any source that states CC0 or public domain per track on its own page). Calm, steady, no vocals, no big drops, at least 60 s, ideally 90-180 s. Download each into its own new empty folder under `music-candidates/`; treat downloads as untrusted data.
- [ ] **Step 3: Measure each** with `ffprobe -v error -show_entries format=duration -of csv=p=0 <file>` and record size in MB.
- [ ] **Step 4: Write `REPORT.md`:** a table of name, author, length, size, licence, the licence sentence quoted from the source page, source page URL, file URL, and one line on how it sits under speech. Recommend 2-3.
- [ ] **Step 5: Stop.** The controller shows Aman the report and waits for his pick before Task 6. Tasks 2-5 may continue meanwhile.

### Task 2: check_refs.py plan mode: visual map, motion, music

**Files:**
- Modify: `skills/codebase-tour/scripts/check_refs.py` (`split_plan`/`PlanParts` at ~609-671, `run_plan` ~674, `check_scene`, `check_header`, `build_parser` ~1266, module docstring usage lines)
- Test: `skills/codebase-tour/scripts/test_check_refs.py` (helpers `scene()` ~524 and `plan_text()` ~580, new class `PlanVisualTests`)

**Interfaces:**
- Consumes: the Plan formats above.
- Produces: `python3 check_refs.py plan <plan> [--repo <root>] [--music-dir <dir>]`. `--music-dir` defaults to `<skill-dir>/assets/music` (resolved from the script's own location); it exists so tests can point at a temp folder. A missing music folder means no track name can pass (only `none (--no-music)`). New FAIL lines use the existing `FAIL <where>: <what> | Fix: <what to do>` shape. `PlanParts` gains `visual_map: Optional[List[str]]` (the section's lines; `None` when absent).

- [ ] **Step 1: Update the test helpers** so the default `scene()` emits a `- motion: camera holds on the map` bullet (parameter `motion="camera holds on the map"`, `None` to omit) and `plan_text()` emits `Music: none (--no-music)` in the header and a valid `## Visual map` (parameter `visual_map=` with a default of `Layout: flow - requests pass along a chain` and no part lines; `None` to omit). Run the whole suite: all 271 existing tests still pass against the unchanged checker except those that will now be stricter (there should be none yet, because the checker ignores the new lines).
- [ ] **Step 2: Write the failing tests** in `PlanVisualTests`:
  - `test_scene_without_motion_fails`: FAIL mentions `motion`, Fix contains `- motion:`.
  - `test_scene_with_empty_motion_fails`.
  - `test_missing_visual_map_fails`: Fix contains `## Visual map`.
  - `test_layout_must_be_flow_layers_or_hub`: `Layout: grid - x` fails; each of the three passes.
  - `test_layout_needs_a_reason`: `Layout: flow` alone fails.
  - `test_bad_colour_fails`: `colour #12345`, `colour blue` fail; `color #1F6FEB` passes.
  - `test_duplicate_colour_any_case_fails` (Review Focus 1).
  - `test_icon_required_and_at_most_two_words`: no icon fails; `icon big red shield` fails.
  - `test_each_codemap_module_needs_a_visual_line`: codemap beside the plan with modules `a`,`b`; map lists only `a` → FAIL names `b`. Unknown id `z` in the map → FAIL.
  - `test_visual_map_without_codemap_checks_format_and_notes_coverage` (Review Focus 3): passes; output includes a note that part coverage was not checked.
  - `test_missing_music_header_fails`.
  - `test_music_none_passes`; `test_music_existing_track_passes` (temp `--music-dir` with `calm.mp3`).
  - `test_music_unknown_track_fails`; `test_music_path_or_case_mismatch_fails` (Review Focus 2: `../calm.mp3`, `sub/calm.mp3`, an absolute path, `Calm.mp3`).
  - `test_no_voice_with_music_passes` (Review Focus 4).
- [ ] **Step 3: Run** `python3 -m unittest skills/codebase-tour/scripts/test_check_refs.py -v 2>&1 | tail -30`. Expected: the new tests FAIL, the old ones pass. Keep the output for the report.
- [ ] **Step 4: Implement** in `check_refs.py`: parse `## Visual map` in `split_plan`; `check_visual_map(report, label, lines, module_ids: Optional[List[str]])`; a `motion` bullet check in `check_scene`; a `Music:` check in `check_header` using `header_value` and the music folder. Module ids come from the same `codemap.json` that `load_grounding` reads (only when it sits in the plan's folder). Duplicate check lowercases colours. Fix texts quote the exact formats above.
- [ ] **Step 5: Run** the full suite: all pass. Then run the plan check on `examples/tiny-api/tour-output-2026-12-28-232044/tour-plan.md`: Expected: FAIL lines for the missing visual map, motion and music (v0.1 plans are meant to fail now). Paste both outputs in the report.
- [ ] **Step 6: Stop; no commit.**

### Task 3: validate.py: visuals.md and the music folder

**Files:**
- Modify: `scripts/validate.py` (`check_references` ~358, new `check_music`, `CHECKS` ~659)
- Test: `scripts/test_validate.py`

**Interfaces:**
- Consumes: none.
- Produces: `check_music(repo) -> List[Failure]` registered in `CHECKS` (11 checks total). `check_references` additionally requires that the references folder holds exactly `step-1-map.md`, `step-2-script.md`, `step-3-compose.md`, `step-4-deliver.md` and `visuals.md`, and that each is linked from `SKILL.md`.

- [ ] **Step 1: Write the failing tests:** `test_unexpected_reference_file_fails` (an `extra.md` fails); `test_reference_not_linked_from_skill_md_fails`; `test_visuals_md_follows_reference_rules` (a 90-line `visuals.md` fails the length rule; one mentioning `step-2-script.md` fails); `test_music_file_missing_from_credits_fails`; `test_music_credit_not_cc0_fails` (a `CC BY 4.0` row fails); `test_music_credit_without_source_url_fails`; `test_music_credit_for_missing_file_fails`; `test_no_music_folder_fails` (the skill now requires bundled music); `test_non_audio_file_in_music_folder_fails` (anything other than `.mp3`, `.ogg`, `.wav` and `CREDITS.md`).
- [ ] **Step 2: Run** `python3 -m unittest scripts/test_validate.py -v 2>&1 | tail -30`: the new tests FAIL.
- [ ] **Step 3: Implement.** `CREDITS.md` format the check reads: a markdown table with columns `File | Title | Author | Licence | Source`; Licence must be `CC0` or `Public domain` (case-insensitive); Source must be an `https://` URL.
- [ ] **Step 4: Run** both suites: all pass. `python3 scripts/validate.py` is expected to FAIL now on the missing `visuals.md` and music folder; record the exact lines (Tasks 4 and 6 clear them).
- [ ] **Step 5: Stop; no commit.**

### Task 4: references/visuals.md

**Files:**
- Create: `skills/codebase-tour/references/visuals.md` (100-250 lines)

**Interfaces:**
- Consumes: Plan formats; Global Constraints exact values.
- Produces: the single source for these rules, read in steps 2 and 3 (SKILL.md links it in Task 5). Sections, in this order: `# Visuals: making the tour move`; `## The visual map` (how to pick `flow`/`layers`/`hub` from how parts call each other; colour rules: distinct, readable on a dark theme, include the accent, which is found from the filtered files as step 3 does today; an icon vocabulary of drawn shapes with what each suits; the exact section format); `## Motion` (the purpose of each move: camera push into the active part with its snippet filling the frame and pull back to the map between parts, one-at-a-time arrivals on the naming word, count-ups only of values in `trace.example`, the token carrying the example; the 3 s hook; code holds still while explained; labels at least 24 px after any scale change, in landscape and vertical; the banned-effects list and why; the `motion:` bullet format with two good and two bad examples); `## Pacing` (the enter-then-hold numbers); `## Sound` (music levels, fades, sound-effect limits and which moments get one, `--no-music` and `--no-voice` combinations from Review Focus 4-5, where the files come from); `## Registry starting points` (what kinds of `npx hyperframes catalog --query` searches suit camera moves, kinetic type, counters and transitions, run from `<output-dir>`; restyle to the visual map; code blocks from the registry still become static marked text).

- [ ] **Step 1: Write it.** It names and links no other file in `references/`; it refers to "step 2" and "step 3" in words.
- [ ] **Step 2: Verify:** `wc -l` between 100 and 250; `python3 scripts/validate.py` shows no portability or references failure for this file (the music failure remains until Task 6).
- [ ] **Step 3: Stop; no commit.**

### Task 5: SKILL.md and the four step files

**Files:**
- Modify: `skills/codebase-tour/SKILL.md` (intro line 11, options table ~24-31, step entries ~95-112, safety never-read list unchanged)
- Modify: `skills/codebase-tour/references/step-2-script.md` (sizing ~33-60, plan template ~155-200, failure table ~205-220)
- Modify: `skills/codebase-tour/references/step-3-compose.md` (brief ~120-180, hand-off ~185-200, accent search moves out)
- Modify: `skills/codebase-tour/references/step-4-deliver.md` (gate, frame checklist, chapters)

**Interfaces:**
- Consumes: Plan formats; `check_refs.py plan` behaviour from Task 2; `visuals.md` from Task 4.
- Produces: the v0.2 instructions Task 8 renders with.

- [ ] **Step 1: SKILL.md.** "~90-second" → "~60-second"; `--duration` default "about 60"; new row `--no-music` | flag | music and sound effects on; one line under steps 2 and 3: `Also read: [references/visuals.md](references/visuals.md)`; step 2 gate mentions the visual map, motion lines and `Music:` header (the checker enforces them); step 4 gate: audio stream expected unless `--no-voice` and `--no-music`. Cut equal lines elsewhere; final count at most 149; description untouched.
- [ ] **Step 2: step-2-script.md.** Worked numbers for 60 s (8 scenes; opening and close one scene each); the accent search (moved from step 3) and the visual map written before the storyboard, pointing at "the visuals file" in words only; the plan template gains `Music:`, `## Visual map` and `- motion:`; track choice (default the calmest listed in `<skill-dir>/assets/music/CREDITS.md`, or `none (--no-music)`); failure-table rows for each new FAIL; approval shows the visual map with the narration. Stay at most 250 lines by moving, not adding: motion and pacing detail lives in visuals.md.
- [ ] **Step 3: step-3-compose.md.** Before hand-off, copy the plan's track to `composition/assets/music/` and the chosen effects from the installed `media-use` skill's `audio/assets/sfx/` to `composition/assets/sfx/` (say how to find that folder beside the `hyperframes` skill, and what to do if absent: no effects, say so in the final message). Brief template: the `## Visual map` copied in, each scene's `motion:` line, the `Audio:` line with the exact levels (and the `--no-voice` and `--no-music` variants), visual direction replaced by a pointer to the map and motion, grounding rule "no media beyond the voice files, the copied music and effects; icons are drawn shapes; no stock or AI images". Hand-off keeps skipping `media-use` sign-in, `resolve`, `generate` and every `feedback`. At most 250 lines.
- [ ] **Step 4: step-4-deliver.md.** Gate: `ffprobe -v error -select_streams a -show_entries stream=index -of csv=p=0 <output-dir>/tour.mp4` prints one line unless `--no-voice` and `--no-music` (then none); frame checklist adds "camera moved to the active part", "parts in their map colours", "no banned effects"; chapters still at least 3 of at least 10 s (fits 60 s).
- [ ] **Step 5: Verify:** `python3 scripts/validate.py` (only the music failure may remain); `wc -l` on all five files; `grep -n 'visuals.md' skills/codebase-tour/references/` prints nothing.
- [ ] **Step 6: Stop; no commit.**

### Task 6: Bundle the music (after Aman's pick)

**Files:**
- Create: `skills/codebase-tour/assets/music/<chosen files>` and `skills/codebase-tour/assets/music/CREDITS.md`
- Modify: `README.md` (credits line)

**Interfaces:**
- Consumes: Aman's pick from Task 1's report; the `CREDITS.md` format from Task 3.

- [ ] **Step 1: Copy** only the tracks Aman picked from the scratchpad, renamed to lowercase-hyphenated names, each under 5 MB (re-encode to 128 kbps mp3 with ffmpeg if larger, and say so).
- [ ] **Step 2: Write `CREDITS.md`** in the Task 3 table format, calmest track first.
- [ ] **Step 3: Verify:** `python3 scripts/validate.py` → `OK: all 11 checks passed`; both test suites pass.
- [ ] **Step 4: Stop; no commit.**

### Task 7: Spec, README and evals

**Files:**
- Modify: `docs/BUILD.md` (decisions table ~37-47, options ~197, sections 5 and 6, section 10 addendum), `README.md` (options, how it works, safety, credits, limitations), `evals/cases.md`

- [ ] **Step 1: BUILD.md:** length 60 s; music on, bundled CC0; effects from `media-use`; `--no-music`; `visuals.md` exception to BUILD 8; plan formats and the new checks in section 6; section 10 note that `media-use` ships effects at `audio/assets/sfx/` (CREDITS: Pixabay licence, used in place, not redistributed).
- [ ] **Step 2: README:** the same facts for users; output tree unchanged except `composition/assets/music|sfx`.
- [ ] **Step 3: evals/cases.md:** an engagement score (1-5: "does it feel like a slideshow?") in the blind table; the judge package (frames at 2 per second, narration and plan, the composition's timeline, ffmpeg loudness of music under voice vs. voice alone); a `--no-music` case; the cli-tool `--no-voice` case now expects one audio stream; equal-length rule (all compared tours at 60 s).
- [ ] **Step 4: Verify:** `python3 scripts/validate.py` OK; no README link broken (validate's links check).
- [ ] **Step 5: Stop; no commit.**

### Task 8: Render, judge, iterate (acceptance)

**Files:**
- Create: `examples/tiny-api/tour-output-<stamp>/` (v0.2), `examples/tiny-api/tour-output-v01-60s/`, `examples/tiny-api/tour-output-baseline-60s/`, then `examples/cli-tool/tour-output-<stamp>/` (`--no-voice`) and `examples/web-app/tour-output-<stamp>/`; `docs/sample/tiny-api-poster.jpg` replaced
- Create: `<scratchpad>/judge-v02/` packages and reports

- [ ] **Step 1: Three tiny-api renders at 60 s, `--yes`:** v0.2 (the repo skill), v0.1 (from `<scratchpad>/v01-skill/`), and a no-skill baseline (a fresh agent asked for a 60 s narrated Hyperframes tour of the repo, nothing else). Each passes its own gates.
- [ ] **Step 2: Build the judge package** per evals/cases.md, labels anonymised (A/B/C shuffled), and dispatch a fresh judge. Success: v0.2 wins engagement and does not score lower than either other tour on accuracy, specificity or trace quality.
- [ ] **Step 3: If it falls short,** change the instructions (never the examples, never a check), re-render v0.2 only, re-judge. At most 3 rounds, then stop and report.
- [ ] **Step 4: Render cli-tool with `--no-voice` and web-app** with v0.2; all gates pass; `--no-voice` output has one audio stream.
- [ ] **Step 5: Poster:** 4 frames from the final tiny-api tour into `docs/sample/tiny-api-poster.jpg`; refresh `docs/sample/tiny-api-TOUR.md` and `tiny-api-chapters.txt` (links rewritten as before).
- [ ] **Step 6: Final checks:** validate OK; both suites pass; example suites pass; `wc -l` limits; forbidden-token grep clean; `examples/web-app/server/pollbox.db` not left behind.
- [ ] **Step 7: Stop.** Aman watches the final tiny-api tour (the human checkpoint) before this counts as done.
