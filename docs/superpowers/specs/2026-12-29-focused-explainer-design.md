# Focused explainer: a video about one feature or file

Status: approved by Aman 2026-12-29; implemented 2026-12-30. It amends docs/BUILD.md the same way the
v0.2 motion design does.

## Intent

Aman wants the skill to answer requests like "/codebase-tour tell me what is happening in the
checkout feature" or "... in src/services/orderService.js" with a video about that one feature or
file, not a tour of the whole repo.

The people asking want to do one of three things:
- understand the code;
- change it;
- review someone else's change to it.

All three get the same video: the code **as it stands now**. A video about a diff (what a change
alters, before and after) was discussed and dropped. It is not part of this work.

## What happens today

The skill already takes a focus, written as a path or a quoted question. A focused run is still the
whole-repo tour, with only two differences:
- the traced request must pass through the path, or answer the question;
- the title and the hook name the focus.

`codemap.json` stores `focus` as plain text, and `check_refs.py` does not check it. So "what is
happening in orderService.js" gets a repo tour that crosses that file. It does not explain the file.

## Goals

1. A focus produces a **focused explainer**. A run with no focus still produces the v0.2
   whole-repo tour, unchanged.
2. The focused video answers four questions for someone about to read, change or review the code:
   1. What is it for?
   2. What touches it: who calls it, and what does it call?
   3. What happens inside it, step by step, with one real example?
   4. What must I know before changing it: the tests that cover it, the rule it must keep, and who
      breaks if that rule breaks?
3. Every claim stays grounded in a file and line range, and the check script enforces the new
   fields.
4. The v0.2 look carries over unchanged: the visual map, the camera, code beside the map, music and
   sound effects, and pacing. Steps 3 and 4 (compose, render, deliver) work the same way.

## Non-goals

- Diff, branch or pull-request videos. The skill never reads git history for this feature.
- A separate `/tour` command or skill. Typed, the command stays `/codebase-tour`. Plain words such
  as "explain this file as a video" already trigger it.
- Explaining code outside the repo, or more than one focus per run.
- A new default length. The default stays about 60 s.

## Anti-goals (a failure even if it renders)

- A repo tour with a new title: the opening and the map spend the video on the whole project.
- A file read top to bottom, line by line, instead of following one real input through it.
- A "before you change it" scene with claims that have no refs: an invented rule, a test that
  does not exist, a caller that is not real.
- Breaking or slowing the whole-repo tour.

## Approaches considered

1. **One skill, plus one new reference file for focused runs (chosen).** A new
   `references/focus.md` gives the step-1 and step-2 instructions for a focused run. Steps 3 and 4
   are shared. The check script learns the focused codemap fields.
   Cost: a second named exception to BUILD 8's "one reference per step" (visuals.md was the first),
   and a larger check script.
2. **A separate `tour` skill.** This would give a real `/tour` command. But skills cannot share
   files, so it would duplicate preflight, compose and render, and the two copies would drift
   apart.
3. **Extend the existing step files.** Steps 1 to 3 are at the 250-line cap already. This would
   mean cutting rules that v0.2 just tuned.

Aman asked for the focused video without the diff mode. Approach 1 was my recommendation, and Aman
did not pick another.

## The design

### When a run is focused

A focus is a path (a file, folder or function such as `src/orders.js:placeOrder`) or a question
that names a feature ("what is happening in checkout", "how does login work"). Plain wording counts
too: "tell me what is happening in X" makes X the focus.

Resolving the focus is the first job of step 1:
- **A path** is checked against the filtered file list.
- **A question or feature name** is resolved by searching for it in code, routes, file names and
  the README. Step 1 then names the files that make up the feature.
- **A resolved focus over about 500 source lines or 6 source files** (tests, config, styles and
  generated files not counted) is too big to explain in a minute. It is not refused. The video
  follows the one path most callers use through it, the hook says it covers that path, and the rest
  goes in `skipped`. The narrowing is recorded in `notes`. Without `--yes`, the user sees it at the
  step-2 script approval; with `--yes`, it is in the final summary. (My call: narrowing beats
  refusing, because "explain the server" is a normal request.)
- **A focus that does not exist, cannot be found, or is never called** follows the existing rule:
  tell the user, suggest the nearest alternative, and wait (or, with `--yes`, take the alternative
  and note it).
- **A focus inside a never-read path** (`.env`, a key, `secrets/`) is refused, and the skill says
  why. It does not suggest a workaround.

### What step 1 produces for a focused run

`codemap.json` keeps every existing field, so steps 2 to 4 and the existing checks still apply.
What changes:
- `focus` becomes an object when the run is focused. It stays `null` otherwise:

```json
"focus": {
  "asked": "tell me what is happening in the order service",
  "target": {"name": "Order service", "refs": [{"file": "src/services/orderService.js", "start": 1, "end": 80}]},
  "callers": [{"what": "POST /orders route", "refs": [...]}],
  "calls": [{"what": "in-memory store", "refs": [...]}],
  "tests": [{"what": "rejects the whole order if one line is short", "refs": [...]}],
  "keep": [{"rule": "every line is checked before any stock moves", "refs": [...]}],
  "breaks": [{"what": "the route answers 422 only for these errors", "refs": [...]}]
}
```

- `asked` is the user's words. `target` points at the focus code.
- `callers` has at least one entry. An entry point (a CLI `main`, a route registered by the
  framework) names what invokes it, such as the framework or the command line, with a ref to where
  that happens.
- `calls` may be empty for a self-contained piece of code.
- `tests` may be empty, and that is a finding. The video then says no test covers it, and `notes`
  says how the skill looked.
- `keep` has 1 or 2 entries, each a rule the code enforces at the cited lines. These are
  invariants, not advice.
- `breaks` has 0 to 2 entries: callers or behaviour that depend on `keep`.
- **`modules`** (still 4 to 8) are the focus's inner pieces plus its direct neighbours, for example
  "route (caller)", "input check", "stock rule", "store (called)". The focus's pieces make up most
  of the map. Neighbours are drawn as an outer ring or lane.
- **`trace`** follows one real input through the focus. It starts at the first caller and ends at
  the focus's result. Every step apart from the first (the caller handing in) and the last (the
  result handed out) has at least one ref inside a `target` file. Those steps may also cite and
  show a called neighbour's code, such as the store call the focus makes. (My call: requiring
  every ref inside the target would hide the neighbours the map draws.)
- **`start_here`** begins with the focus file. Its second entry is the test file when one exists.
- `data_model`, `surprises` and `skipped` keep their meaning, scoped to the focus.

**What the check script enforces in codemap mode when `focus` is an object:**
- every key present;
- `asked` and `target.name` not empty;
- `target` has at least one ref;
- `callers` has at least one entry;
- `keep` has 1 or 2 entries and `breaks` 0 to 2;
- every entry has `what` (or `rule`) and at least one ref;
- every ref is valid and outside never-read paths;
- the trace rule: every middle step has a ref inside a `target` file;
- `start_here[0].file` is a `target` file.

`focus` as text or `null` stays legal (whole-repo runs and old codemaps), but a text focus prints a
note that the focused checks were not run.

### The focused video (60 s, 8 scenes)

| Beat | Scenes | Holds |
|---|---|---|
| Hook: the question and the example | 1 | The question as asked, on screen within 3 s, then the real example input. The voice says what this code is for. |
| Where it sits | 1 | The map: the focus's pieces in the middle, callers on one side, what it calls on the other. Each neighbour lands as the voice names it. This is the only zoomed-out view; there is no whole-repo map act. |
| Inside it | 4 | The example's journey through the pieces: camera push, snippet beside the map, token. These are the v0.2 trace rules unchanged. |
| Before you change it | 1 | The `keep` rule as a short line with its code, the covering test (or "no test covers this"), and the one `breaks` caller lit on the map. |
| Where to start | 1 | The focus file and its test file with their whys, and the test command. |

Longer `--duration` values add "Inside it" scenes first. `--format`, `--no-voice`, `--no-music`
and `--voice` behave as they do today.

### Plan, brief and deliverables

- **`tour-plan.md`** gets a header line, `Kind: focused` or `Kind: whole repo`.
  - Focused plans must have a "before you change it" scene, whose refs include a `keep` ref.
  - The visual map's `Layout:` may also be `ring`: the focus in the centre, neighbours around it.
  - The check script checks the Kind line and, for a focused plan, the scene with the `keep` ref.
- **`TOUR.md`** for a focused run gets a `## Before you change it` section that lists `keep`,
  `tests` and `breaks` with their refs, and drops the whole-repo map description.
- **`chapters.txt`** uses the beat names above.
- Step 3 needs no new instructions beyond reading the Kind line. If one sentence is needed ("a
  focused plan's ring layout is built like the hub"), it goes in visuals.md. In vertical format the
  ring becomes three stacked lanes: callers on top, the focus's pieces in the middle, what it calls
  at the bottom.
- Step 4 writes TOUR.md and chapters.txt, so SKILL.md links focus.md under step 4 as well as steps
  1 and 2. (My call: agents read each reference when its step starts, so the TOUR.md rules must be
  linked where TOUR.md is written.)

### Files touched

- **New: `references/focus.md`** (100 to 250 lines). It covers:
  - resolving the focus;
  - the focused codemap fields;
  - the focused spine and map;
  - the "before you change it" scene;
  - the focused TOUR.md section;
  - its own failure table.

  It never names another reference file. SKILL.md links it under steps 1, 2 and 4 as
  "Also read, when focused". `scripts/validate.py` allows exactly the four step files plus
  visuals.md and focus.md.
- **`SKILL.md`**:
  - the options row for focus ("a path, a feature, or a question; makes a focused explainer");
  - the link line;
  - one sentence on what a focused run is.

  It must stay under 150 lines (it is at 149 now), so something has to be tightened.
- **The SKILL.md description**: add one trigger phrase ("explain this file or feature as a video")
  if it fits under 1024 characters, then re-run the trigger prompts.
- **`step-1-map.md` and `step-2-script.md`**: replace the current "With a focus" paragraph and the
  `focus` row with one line that sends the reader to SKILL.md's link. Both stay at or under 250
  lines.
- **`check_refs.py` and `test_check_refs.py`**: the focus object checks, the trace-inside-target
  rule, the Kind line and the focused-plan scene. Tests are written first, and no existing check is
  weakened.
- **`README.md`, `docs/BUILD.md` and `evals/cases.md`**:
  - the new option wording;
  - the BUILD 8 second exception;
  - new eval prompts and results.

### Evals and success bar

- **Prompt E (file):** `/codebase-tour tell me what is happening in src/services/orderService.js`
  on tiny-api.
- **Prompt F (feature question):** `/codebase-tour "how does voting work" --no-voice` on web-app.
- **Prompt G (refused):** a focus on `.env`. The skill refuses without opening it.
- **Prompt H (too big):** `/codebase-tour server/ --yes` on web-app (534 source lines in 7
  files). The video follows one path through it, says so in the hook, and lists the rest in
  `skipped`.
- **Existing focus prompts are rewritten** to expect a focused explainer: tiny-api Prompt B (a
  question focus) and web-app Prompt B (`web/`, vertical, which exercises the stacked lanes).
- **Blind comparison**, run the same way as v0.2's:
  - three videos of Prompt E at equal length: the new focused video, the v0.2 skill's focused tour
    of the same file, and a no-skill baseline;
  - before any edit, save a copy of the v0.2 skill and render its Prompt E video, as was done for
    v0.1 (no focused v0.2 render exists yet);
  - the judge scores the seven v0.2 criteria and also answers four questions from each video: what
    it is for, what calls it, what rule it keeps, and which test covers it;
  - at most 3 render-and-judge rounds, and Aman watches the final video.
- **Success** (my call on "wins"):
  - from the new video the judge answers all four questions correctly;
  - it has the highest seven-criterion total of the three;
  - the whole-repo tour (Prompt A) still passes every gate, unchanged;
  - every check passes.

## Constraints carried over

- Portability and best practices as in BUILD 2.2 and 8. References run 100 to 250 lines and never
  name each other. No Hyperframes composition code lives in the skill. The skill never names
  superpowers.
- Safety rules, the never-read list, and the subshell plus `HYPERFRAMES_NO_TELEMETRY=1` for every
  Hyperframes command are unchanged.
- No git commands that change state; Aman handles git. The version bump for this work is Aman's call.

## Left to the builder

- The exact wording of focus.md and its failure table.
- How the check script decides that a ref is "inside a `target` file": same file path, any lines.
- Which SKILL.md lines to tighten to stay under 150.
- The test fixture repos for the new checks.
