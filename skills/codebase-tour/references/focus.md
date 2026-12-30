# Focused runs: one file or feature

Read this beside the step 1, step 2 and step 4 instructions when the run has a focus. It says only
what changes: a focused run explains one file or feature to someone about to read, change or review
it. All else (numbered reads, refs, the example, the visual map, pacing, the gates) works as the
step instructions say. The video answers: what is it for, what touches it, what happens inside it
with one real example, and what must I know before changing it.

## 1. When a run is focused

A run is focused when the invocation names a path (a file, a folder, or a function such as
`src/billing.js:chargeCard`) or a question or feature ("how does login work", "the checkout
feature"). Plain wording counts: "tell me what is happening in X" makes X the focus. With no focus,
the run is the whole-repo tour and this file does not apply. One focus per run; code outside the
repo cannot be a focus.

## 2. Resolve the focus first

This is the first job of step 1, done right after the file list is filtered and before reading.
Step 1's closing lines to the user then say what the focus resolved to and any narrowing.

- **A path** is relative to `<repo-root>`. Check it against the filtered file list; a folder means
  the source files under it, a function means its line range once you have read the file.
- **A question or feature name**: search for its words in code, route definitions, file names and
  the README, only in files on the filtered list. Then name the files that make up the feature:
  those are the target. If two unrelated features match, ask which (with `--yes`, take the one the
  README or the routes lead with, and note it).
- **Too big.** A resolved focus over about 500 source lines or 6 source files does not fit a
  minute. Count the focus's whole code files (`wc -l`), not the line ranges you will cite; markup
  (HTML, templates), styles, tests, config and generated files do not count. Narrow it, never
  refuse: follow the one path the README leads with or the most tests exercise (say which), make
  its files the target, put the rest under `skipped` and the narrowing in `notes`. The hook says
  the video covers that path. Without `--yes` the user sees the narrowing at the script approval;
  with `--yes` it goes in the final summary.
- **Missing, unfindable or never called.** If the path does not exist, the search finds nothing, or
  nothing calls the code (dead code), tell the user what you found, suggest the nearest alternative,
  and wait. With `--yes`, take the alternative and record the switch in `notes`.
- **A never-read path** (`.env`, a key, anything under `secrets/`, any path on SKILL.md's never-read
  list): refuse and stop the run. Tell the user the right reason the skill never opens it (it may
  hold secrets, or build output and lock files are never read). Do not open it to check, and do
  not suggest a workaround. A focus named as such a path is refused before the output folder or
  preflight; a search that leads only to one is refused here.

## 3. The focus object

`focus` in `codemap.json` becomes an object (it stays `null` for a whole-repo run). This one comes
from a small CSV query tool; every value must come from the repo you are mapping:

```json
"focus": {
  "asked": "how does csvq decide what type a cell is",
  "target": {"name": "Cell typing", "refs": [{"file": "csvq/inference.py", "start": 20, "end": 34}, {"file": "csvq/inference.py", "start": 45, "end": 49}]},
  "callers": [{"what": "execute() streams the typed rows into the query", "refs": [{"file": "csvq/evaluator.py", "start": 39, "end": 44}]},
              {"what": "infer_schema() types every row for the schema command", "refs": [{"file": "csvq/inference.py", "start": 59, "end": 71}]}],
  "calls": [],
  "tests": [{"what": "a zip code like 02134 stays text, while 0 is a number", "refs": [{"file": "tests/test_evaluator.py", "start": 36, "end": 38}]}],
  "keep": [{"rule": "a whole number with a leading zero stays text", "refs": [{"file": "csvq/inference.py", "start": 27, "end": 31}]}],
  "breaks": [{"what": "where filters compare a zip-code column as text; dropping the rule would change what = and > match", "refs": [{"file": "csvq/evaluator.py", "start": 114, "end": 122}]}]
}
```

- **`asked`** is the user's words in full, as typed, never cut to the path. **`target`** names the
  focus plainly and points at its code; the files its refs name are the **target files**.
- **`callers`** has at least one entry: search the filtered list for imports of the target and its
  exported names. For an entry point (a CLI `main`, a route), name what invokes it (the command
  line, the framework) with a ref to where that happens (the route registration, the `bin` entry).
- **`calls`** is the code the target calls outside itself; `[]` for self-contained code (as above:
  the typing code calls only the standard library).
- **`tests`** is the tests that exercise the target, each `what` saying what it proves. `[]` is a
  finding: the video says no test covers it, and `notes` says which folders and names you searched.
- **`keep`** has 1 or 2 entries, each a rule the code enforces at the cited lines: an invariant
  ("a whole number with a leading zero stays text"), never advice ("validate input carefully").
- **`breaks`** has 0 to 2 entries: callers or behaviour that rely on a `keep` rule, each with refs
  to the code that relies on it. Write none rather than guess.

Every entry needs its text (`what`, or `rule` in `keep`) and at least one ref, and no ref may point
into a never-read path. Read every cited file with line numbers, as for any other ref.

## 4. Modules: inner pieces plus direct neighbours

`modules` (still 4 to 8) are the focus's inner pieces plus its direct neighbours, not the repo's
parts. The pieces are the stages of the target ("row stream", "empty check", "number test") and
make up most of the map; split one file into several pieces by line range. The neighbours are the
callers and the called code, one module each, the role in the name ("Evaluator (caller)",
"Session store (called)"). The first ref of the first `breaks` entry should lie in a module, so
the scene can light it. Nothing else is a module; put in `skipped` what a newcomer might look for.

## 5. The trace runs through the target

`trace` follows one real input from the repo (as in step 1) through the focus. It enters through
the first caller the way it really arrives (for a route, an API test or README request through the
route, never a unit test calling the function while the map shows the route) and ends on that
caller's real result (for a route, the status, headers or body). If only a unit test exercises
the focus, say the example comes from that test and draw the test as the caller.

- **With 3 or more steps, every step except the first and the last has at least one ref in a
  target file.** Those steps may also cite the called neighbour's code they reach (a store call
  the focus makes), so the map's neighbours are shown, not hidden.
- **With 1 or 2 steps, at least one step has a ref in a target file.**
- Follow the input through the code; never read the file top to bottom instead.

In the example, the README's query `... where age > 30 ...` reads Max Placeholder's row of
`data/people.csv`: `execute()` asks for typed rows (`csvq/evaluator.py`); `typed_rows()` passes
each cell to `infer_value()`, which turns `"58"` into 58 (both citing `csvq/inference.py`); the
filter keeps the row, `order by age desc` puts it first and the CLI prints `Max Placeholder  |  58`.

`data_model`, `surprises` and `skipped` keep their meaning, scoped to the focus.

## 6. start_here

`start_here` still lists two to four files. The first is a target file; the second is the test file
when `tests` is not empty, otherwise the main caller. Each `why` stays at most 12 words. The test
file belongs to no module, so where step 2 has a closing card cite a file's module ref, the test
file's card cites its `focus.tests` ref instead.

## 7. The focused spine

Step 2 sizes the tour as usual (`round(target / 7.5)` scenes, words per scene, the 15% limit), but
on these five beats. There is no whole-repo opening and no whole-repo map act.

| Beat | At 60 s (8 scenes) | Holds |
|---|---|---|
| Hook: the question and the example | 1 | Never a static title: the question (or, for a bare path, the target) on screen within 1 s, the example input and the first caller by about 3 s, then on to "Where it sits" as soon as the line ends. The voice says what this code is for. |
| Where it sits | 1 | The full ring (section 9): the focus's pieces in the middle, callers on one side, called code on the other, each neighbour landing as the voice names it. The only zoomed-out view. |
| Inside it | 4 | The example's journey through the pieces, step by step, on the rail (section 9): camera push, snippet beside the map, token. The trace rules of the step 2 and visuals instructions, unchanged. |
| Before you change it | 1 | On the rail, one at a time: the labelled rule beside its code, the test card, then the `breaks` caller lit with its own code line or result (section 8). |
| Where to start | 1 | The first `start_here` files (the focus file, then its test file) with their whys, and the test command. Cards arrive one by one as named (not all in the first 2 s); the rail lights each card's part (for the test file, the piece its test covers). |

This closing replaces step 2's: it shows the test command, and the run command only if it fits;
TOUR.md still lists both.

Longer `--duration` values add "Inside it" scenes first (a step's second scene for its snippet, a
surprise or the failure branch). Under about 40 s, one scene per beat (five scenes) overrides the
scene count, with lines cut to fit. `--format`, `--no-voice`, `--no-music`, `--voice`: as usual.

- **Quote marks on screen only around copied text** (a test name, a code comment, a literal
  value); a paraphrase, such as a `why`, shows without them. A focused run adds three plain forms:
  `Rule: <keep rule>` with its keep ref (section 8), a test's `what` with its `tests` ref, and the
  question, written `<focus.asked> (asked)` in the plan and shown as the question itself, such as
  `how does csvq decide what type a cell is (asked)`; it needs no ref, being the user's words. Only
  when the focus is a bare path given alone (`server/`, a file) is the hook's title the target's
  name and path, like a part label (`Cell typing · csvq/inference.py`), never the path as a
  question; a sentence around a path stays the question, and `asked` is never shortened.
- **Too big, narrowed:** the hook's line says which path the video follows.
- `Focus:` in the plan header is `focus.asked`, and the title names the focus.

## 8. The Kind line and the "before you change it" scene

The plan header gets one more line next to `Voice:` and `Music:`: `Kind: focused` when `focus` is
an object, `Kind: whole repo` otherwise (also for an older codemap with text `focus`); any case.

A focused plan needs a "before you change it" scene, built from `focus.keep`, `focus.tests` and
`focus.breaks`, each cited with its ref:

- **The rule:** `Rule: <keep rule>`, a plain labelled line under about 10 words, never in quote
  marks (it is your summary, not the file's text), beside a snippet inside the keep ref showing
  the lines that enforce it (at most 12, prefer short).
- **The test:** a card with the test's real name in quote marks, as copied, or its `what` without
  them; or, with `tests` empty, "no test covers this", backed by `notes` on how you looked.
- **The breaks:** the module holding the first ref of the first `breaks` entry lights on the rail
  and shows what relies on the rule: one or two of its code lines (a second snippet, which only
  this scene may have: the focused-run exception to step 2's one snippet per scene) or its real
  result, with that entry's refs on the `refs:` line; shown, not only spoken. With `breaks` empty,
  nothing lights.
- **The refs line** must include a range in the same file as a `keep` ref with overlapping lines
  (touching its first or last line counts); the plan check fails a focused plan without one.

The three items reveal one at a time, in that order, beside the rail (section 9), and hold as one
set, so their reads fit one 7.5 s scene; cut words before cutting a visual. The voice says why the
rule matters and who relies on it, never reading the rule back. In the example: `- on screen:
Rule: a whole number with a leading zero stays text (csvq/inference.py:27-31); snippet
csvq/inference.py:27-31; "test_leading_zero_values_stay_text" (tests/test_evaluator.py:36-38);
Evaluator (caller) lights with snippet csvq/evaluator.py:114` (one physical line in the plan).

## 9. The map's shape: ring and stacked lanes

`Layout:` may be `ring`, and in a focused run it usually is: the focus in the centre, its pieces in
the order the trace crosses them, callers on one side (left) and called code on the other (right),
as an outer ring. With `calls: []`, every neighbour sits on the caller side and the voice says
the code calls nothing outside itself; never leave an empty side. Write the evidence in the reason:
`Layout: ring - the evaluator and the schema command both pull rows through the typing code`.
Pick `flow`, `layers` or `hub` instead only when the hand-offs plainly fit one of them better, and
still keep the neighbours at the edges.

**Ring, then rail.** The full ring appears only in "Where it sits". From "Inside it" on, the map
regroups into the rail (callers, then the pieces, then the called code, in that order; in vertical,
the stacked lanes below already serve as the rail), and the camera push and the snippet work as in a
whole-repo tour; "Before you change it" uses the rail too. Write each motion line so it can be built
inside the snippet budget (push, open, hold to the scene's end): never a pull-back to the full ring,
and no extra move before the push. The first regroup from ring to rail is that scene's push; later,
the highlight travels down the rail and the snippet panel slides beside the new part, as the visuals
instructions say for a rail that fills the frame, never "the camera pans down the rail".

In `--format vertical` the ring becomes three stacked lanes: callers on top, the focus's pieces in
the middle, called code at the bottom (with `calls: []` the bottom lane is left out, never shown
empty); the token drops through the lanes and the result climbs back.
The map's footprint, label sizes, colours, icons and camera rules are those of the visuals
instructions; give the focus's pieces the accent and the far-apart hues, the neighbours the rest.

## 10. TOUR.md, chapters and the summary

**Chapters** use the beat names: "Where it sits", "Inside it", "Before you change it", "Where to
start" (the hook has no chapter of its own). The step 4 merge rules apply, and a merged chapter
keeps its first beat's name. At 60 s the hook merges into "Where it sits" and "Where to start"
merges into "Before you change it", which leaves three chapters: "Where it sits", "Inside it" and
"Before you change it". Each time is the start of the chapter's first scene in the brief, rounded
down by step 4's rule; never copy a time from an example.

If "Inside it" must be split to reach three chapters, name the halves after what happens, each
starting "Inside it:" ("Inside it: the number test"), within five words.

**TOUR.md** keeps the step 4 shape, with these changes:

- The title is `# <project name>: <focus.target.name>, a focused tour`. In its first line, a
  sentence on what the focus is for replaces the codemap summary; the "This is the text version of
  tour.mp4 (<M:SS>)..." sentence stays after it. The whole-repo map description is dropped;
  "Where it sits" describes only the callers and the called code.
- It has one `## Before you change it` section listing every `keep` rule, every `tests` entry (or
  "No test covers this", and how you looked) and every `breaks` entry, each with its linked refs,
  then the run and test commands and every `start_here` file with its reason. When a chapter is
  named "Before you change it", that chapter is this section; otherwise it goes after the chapter
  sections, before `## Left out`.

**The final summary:** a narrowing (section 2) or a `--yes` switch goes in "Skipped or replaced".

## 11. When the check fails

These are the focus problems the step 1 and step 2 checks add. Each FAIL line's `Fix:` text says
what to change; the table adds how.

| FAIL says | Fix it by |
|---|---|
| `'focus' must be an object, a string or null` | Writing the object of section 3 for a focused run, or `null` for a whole-repo tour. |
| `missing required key 'focus.<key>'` | Adding that key. `calls`, `tests` and `breaks` may be `[]`, but only after looking. |
| `'focus.asked' must be a non-empty string` | Copying the user's words for the focus, as typed. |
| `'focus.target' must be an object`, or `'focus.target.name' must be a non-empty string` | Writing `{"name": "<plain name>", "refs": [...]}` with the focus's code. |
| `focus.target has no refs`, or an entry `has no refs` | Adding refs to the code read with line numbers, or removing an entry no code supports. |
| `'focus.<key>' must be a list`, or `a focus.<key> entry must be an object` | Writing the key as a list of `{"what": ..., "refs": [...]}` objects (`rule` in `keep`). |
| `entry has no non-empty 'what'` (or `'rule'`) | Saying the caller, the call, what the test proves, the rule or what breaks, in plain words. |
| `'focus.keep' has N entries; a focused tour needs 1 to 2` (or `breaks`, 0 to 2) | Keeping the one or two strongest invariants or dependents, cited at the code; never padding. |
| `'focus.callers' is empty` | Searching the filtered list for imports of the target; for an entry point, naming what invokes it. Never called: section 2. |
| a focus ref `is an excluded path` | For the target, refusing the focus (section 2); for another entry, citing the code that reads the file. Never open it. |
| `no step cites a focus target file`, or `this middle step cites no focus target file` | Adding the target lines that step runs to its refs, or tracing an input that passes through the target (section 5). |
| `start_here[0]: '<file>' is not a focus target file` | Putting a target file first in `start_here`, its test file second. |
| the codemap summary notes `focused checks not run` | Nothing for an older codemap: its `focus` is text, so the plan says `Kind: whole repo`. For a new focused run, write the object instead. |
| no `Kind:` line, more than one, empty, extra spaces, or not `focused` or `whole repo` | One header line, `Kind: focused` or `Kind: whole repo`, with one space between the words. |
| `the 'Kind:' line says '<value>' but codemap.json has ...` | Making the plan match the codemap; change the codemap only if the run's kind is wrong, then re-run its check. |
| `no scene cites the code of a focus.keep rule` | Adding the "before you change it" scene (section 8), or a keep range to its refs line. |
| the plan summary notes `keep scene not checked` | Putting `codemap.json` beside the plan, or fixing its `keep` refs, and running the check again. |
| `the layout '<x>' is not flow, layers, hub or ring` | Writing `Layout: ring - <reason>` (or one of the other three). |
