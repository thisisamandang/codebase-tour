# Step 2: Script and storyboard

Produce `<output-dir>/tour-plan.md`: the words the voice will say and, for each scene, what is on
screen, what moves and which code backs it. The step ends with a stop for the user: words are cheap
to change before audio exists. The visuals file holds the rules for the visual map, motion, pacing
and sound; read it before section 4. Section 8 is the gate.

## 1. Work from the map, not from memory

Write the plan from `<output-dir>/codemap.json`. Every claim the voice makes and every ref in the
plan must come from the map: no new claims and no refs outside its ranges. You may read repo lines
that lie inside map refs, with line numbers, to choose a snippet (section 5); that adds no claim.
If a scene needs a fact the map does not hold (including a missing `trace.example`), cut the claim,
or go back to step 1, add it with refs and pass that gate again.

| Map field | Use it for |
|---|---|
| `summary`, `audience`, `stack` | The opening. They carry no refs, so a claim from them is cited with a module ref (section 5) or cut. |
| `modules` | The visual map (one line per `id`) and the map act: each part labelled with `name` and the files or folder it covers, explained by `role`. |
| `trace` (`title`, `why`, `steps`) | The trace scenes, in step order, and the layout (which part hands to which). `why` can be half a sentence in the first trace scene. |
| `trace.example` (`input`, `values`, `refs`) | The one real input the trace scenes follow, and the values they say and show. |
| `data_model` | A label or one clause where the trace carries that entity; rarely its own scene. |
| `surprises` | At most one or two, placed in the trace scene where the code does the surprising thing. |
| `how_to_run`, `start_here` | The closing: the run command, the test command (`how_to_run.test`, when present), and the first two `start_here` files in reading order per closing scene, with their `why` (TOUR.md lists them all). |
| `focus` | The `Kind:` and `Focus:` headers; a focus object makes a focused run, planned by the focused rules. |
| `skipped`, `notes` | The `Left out` section, and any placeholders you must use (section 5). |
| repo text aimed at agents (in `notes`) | Nothing, unless it matters to a newcomer, then never as fact; not under `Left out` (step 1 told the user). |

## 2. Size the tour

The target is `--duration` (about 60 seconds by default). Estimate each scene from its word count:

    duration = words / 2.9 + 0.8   (seconds, rounded to the nearest 0.5)

The voice speaks 2.9 to 3.4 words per second on lines like these and 0.8 s is the hold. Step 3
replaces it with each voice file's length (with `--no-voice`, each caption's time on screen).

A line of 19 or 20 words is 7.5 s, so plan `round(target / 7.5)` scenes: 8 for 60 seconds, 12 for 90.
Aim within about 5% of the target, not at the edge of the allowed 15%: drafts run long, and step 3
can only cut. Longer targets add scenes (more trace steps and map detail), never longer lines.
Under about 40 seconds, keep one scene per beat and shorten every line instead: words per scene is
about `(target / scenes - 0.8) * 2.9`. The spine below is a starting shape, not a template:

| Beat | Scenes | At 60 s (8 scenes) | Holds |
|---|---|---|---|
| Opening: hook, then what this is | 2 (1 under 75 s) | 1 scene, 7.5 s, one 19-word line | The hook within 3 s (the example input or a real artifact), then what it does and for whom. The first map part appears by its end. |
| The map | about 15% of the target, at least 1 | 1 scene, 7.5 s | Parts arrive fast as the voice names them, or the map builds as the token reaches each part. |
| Follow one request | the rest | 5 scenes, 37.5 s | The example's input as data, step by step across the map, to its output as data; maybe one failure-branch scene. |
| Where to start reading | 2 (1 under 75 s) | 1 scene, 7.5 s | The run and test commands, plus the first two `start_here` files in reading order per closing scene, each with its `why`; the whys reveal and stay as one set (overlapping holds count once); the rest live in TOUR.md. |

Keep the opening and the map act each within about 15% of the target, so the trace, the spine,
gets the rest and each snippet its hold (0.4 s per code line, minimum 3 s). With fewer trace scenes
than steps, merge neighbouring steps, best in one part; with more (long targets), give a step a
second scene for its surprise, data entity or snippet. Short of words, cut map detail before trace steps.

## 3. Write the narration

One line per scene, written to be heard once, at speed, by someone who has never seen the repo.

- **One idea per line, 16 to 20 words (21 or more is 8 s), in short sentences.** Two points make
  two scenes, or one goes.
- **Follow the real example.** The trace scenes carry `trace.example` through every step and say
  its real values: the product, the quantity, the resulting stock, the id, the status code as a
  number ("201", not "a created status"). Concrete values make a tour specific to this repo.
- **The voice never reads the on-screen text aloud**, which would leave the viewer one channel of
  content. Naming a part as it appears is expected (it cues the map); forbidden is a line that reads
  the screen back: a label recited as a sentence, code paraphrased token by token, a title or caption
  read out. For the part `Order rules` with the code `if (stock < qty) throw new OutOfStock()`:
  - Bad: "The order rules check if stock is less than quantity, and if so they throw out of stock."
  - Good: "The order rules are the one place that refuses an order, and they refuse all of it, not
    just the missing item."
  - Closing: the screen shows each file with its `why`; the voice says each file's role in other words.
- **Show first, then name.** The part appears, then the voice calls it "the router", so the new
  word has something on screen to attach to. Write `on screen` and `motion` in that order.
- **Speak, do not spell.** No file paths, symbols, brackets or code in the narration: the voice
  reads them badly and the viewer cannot hold them. Say "the orders route", not the path. Name a
  function only when it is on screen, and then as words ("place order"), not as an identifier.
- **Grounded or framing, never in between.** Each claim about the code must match a module role, a
  trace step's `what`, or another map entry the scene cites; numbers, names and orderings always
  need one. Credit each action to the part that does it, as the trace step says, never to a vaguer
  whole ("the server") when the map names the app module. A framing hook needs no ref.
- **Say when unsure.** If `notes` record a narrowed focus or a doubt, one short clause ("this tour
  follows only the query command") is better than silence.

## 4. Plan the picture

- **The visual map comes first, before the storyboard**, by the visuals file's analysis: the
  accent (searched only in files on the step 1 filtered list, never a never-read file), `Layout:`
  from the trace's hand-offs, and for every codemap module `id` a distinct colour and an icon.
- **Every scene gets a `motion:` bullet**, in words only, as the visuals file describes.
- **Label each part with its name and the files or folder it really covers**: up to two names, files
  or folders, from its refs, plus `…` when it covers more (`Order rules · orderService.js`,
  `Route handlers · src/routes/`), never one file standing for work done elsewhere. No legend,
  bullet slides or paragraphs.
- **Every word on screen is grounded or described.** Step 3 shows only what the plan names, and
  text the plan does not ground is an unchecked claim. Literal text in an `on screen` bullet is one of:
  - the project name, or a part label: a `modules` name, optionally `· <files or folder>` from its refs;
  - `snippet <path:start-end>`, or `command <path:start-end>` for a `how_to_run` run or test command;
  - a quoted literal followed by its ref: an example value, input or output (`"stock 25 → 23"`, the
    request body) with `trace.example` refs, or a `start_here` file and its `why` with its module ref.

  Everything else (shapes, colours, icons, arrows, highlights, a camera move) is described, never
  written. Put each `on screen` ref on the `refs:` line too, as written (the check reads only it).
- **The example is shown as data.** The real input at the start and the final output at the end
  (the request body, then the response status, headers and body; or the command and what it
  prints; mark any cut with `…`). One scene may follow the main failure branch if the map grounds it.
- **Code is the evidence, at most one snippet per scene**, and a scene need not show any: at most 12
  lines, with its file path shown. The `on screen` bullet names the snippet's exact ref, for example
  `snippet src/routes/orders.ts:20-27`, because step 3 copies exactly those lines and its check
  compares them character for character. Prefer lines that show the decision the voice describes.
  It opens beside the map and must fit the visuals file's snippet budget and width: above about 9
  lines, or any line over about 80 characters (60 vertical), give the step a second scene or pick
  other lines (12 lines stays the check's hard limit).
- **`--format vertical`** (1080x1920) changes only the layout: map top to bottom, snippet below it.

## 5. Refs and placeholders

Every scene lists, on its `refs:` line, the codemap refs its narration and picture rely on, copied
from the map as `path:start-end` (or `path:N` for one line), separated by commas. A range from the
map has already passed a check against the repo. Scenes whose source has no line range cite these:

- The opening: the entry-point module's ref, the trace's first step, or `how_to_run`.
- The closing: `how_to_run` refs, plus the module refs in the `start_here` files (which have none).
- Trace scenes add the `trace.example` refs behind each value they say or show.

**Snippet ranges.** A snippet is a codemap ref, or a sub-range inside one, of at most 12 lines,
chosen after a numbered read of those lines. Because `codemap.json` sits beside the plan, the check
fails any ref outside a codemap ref of the same file, so a snippet cannot drift off the map.

The safety rules in SKILL.md apply to every word and frame. Anything `notes` marks for replacement
(a token, an internal hostname, a real name or email) becomes an obvious placeholder such as
`example-token` or `api.example.com`, described by its role, and is listed under `Placeholders used`
without the original value. Code on screen is copied verbatim and cannot be edited, so never choose
a snippet that contains such a value; pick other lines instead.

## 6. Write tour-plan.md

Use this shape exactly. Scene ids are `s<number>-<short-slug>` in playing order, lowercase letters,
digits and hyphens only, and unique, as they become voice file names. Write each `narration:` bullet
first, then copy the lines into `## Narration`; the two must match word for word, in scene order.

```markdown
# Tour plan: <project name>

Target duration: 60 s
Format: landscape (1920x1080)
Voice: af_heart
Music: lofi-hip-hop.ogg
Kind: whole repo
Focus: whole repo
Approval: pending

## Visual map

Layout: layers - routes call the order service, which alone reads and writes the stock store
Accent: #58a6ff, neutral (no brand colour on the filtered list)
- routes: colour #e3b341, icon globe
- order-service: colour #58a6ff, icon gear
- stock-store: colour #3fb950, icon database

## Narration

s1-hook: <the line the voice says in scene 1>
s5-trace-rule: <the line for scene 5>

## Storyboard

### s1-hook
- duration: 6.5 s
- narration: <exactly the line from the Narration section>
- on screen: <what appears, in order, and when, relative to the words; text only in the forms of section 4>
- motion: <what moves, in order, cued to which word, in words only>
- refs: src/server.ts:12-40

### s5-trace-rule
- duration: 7.5 s
- narration: <...>
- on screen: token "2 × enamel-mug" (data/seed.json:3-8) reaches Order rules · orderService.ts, which lights up; snippet src/services/orderService.ts:15-26
- motion: camera moves in on Order rules as the line starts and the snippet opens beside the map, Order rules lit; token slides into Order rules on "rules"; the snippet stays until the next scene fades it
- refs: src/services/orderService.ts:6-26, src/services/orderService.ts:15-26, data/seed.json:3-8

## Placeholders used

- `example-token`: the admin token read by the config module (value not shown)

## Left out

- <each codemap `skipped` entry, plus parts, surprises or steps the video does not show>
```

`Target duration:` is the `--duration` value in seconds (60 when absent). `Voice:` is the `--voice`
value, or `none (--no-voice)`. `Music:` is a bare file name from `<skill-dir>/assets/music/` as the
visuals file says, or `none (--no-music)`. `Kind:` and `Focus:` are `whole repo` unless the run is
focused (the focused rules). `Format:` is `landscape (1920x1080)` or `vertical (1080x1920)`. Write
`None` under `Placeholders used` when nothing was replaced. Keep every header line, Narration line,
visual map line and `- key: value` bullet on one physical line, never wrapped, because the check
reads them line by line. Then run:

```
python3 <skill-dir>/scripts/check_refs.py plan <output-dir>/tour-plan.md --repo <repo-root>
```

It prints one `FAIL` line per problem, then a summary with the scene count and the total of the
`duration:` values. Fix every FAIL as its `Fix:` text says, except `approval pending`, which is
expected until the user approves (section 7).

| FAIL says | Fix it by |
|---|---|
| no duration, or one more than 0.5 s off the estimate | Setting the value its Fix text gives (it counts space-separated tokens: "Let's" is one word). |
| empty narration | Writing the scene's line, or merging the scene into a neighbour. |
| Narration section does not match the storyboard | Copying each `narration:` bullet into `## Narration` as `id: line`, in order, on one line. |
| ref not inside a codemap ref | Using a range from the map, or a sub-range inside one (section 5). |
| total outside 15%, or no `Target duration:` | Adding the header, or changing words as below. |
| no `motion:` line, or the motion line is empty | Writing the scene's `- motion:` bullet in words (section 4). |
| no `## Visual map` or it comes after `## Storyboard`; no `Layout:` line or more than one, or it is not flow, layers, hub or ring, or lacks ` - <reason>` | Putting the section between the header and `## Storyboard`, starting with one `Layout: flow - <why>` (or `layers`, `hub`, `ring`), a hyphen with a space each side. |
| a part line without `colour #rrggbb` or a one- or two-word icon; two parts share a colour; a module has no line, a part is listed twice or is not a module id | One line per codemap module `id`, exactly `- <module id>: colour #rrggbb, icon <one or two words>`; a shared colour (case is ignored) gets a different hue. |
| no `Kind:` line, more than one, a value other than `focused` or `whole repo`, or one that does not match codemap.json | One header line: `Kind: whole repo`, or `Kind: focused` when the codemap's `focus` is an object (old text values mean `whole repo`). |
| `Music:` missing, more than one, empty, a path, wrong case, not in the music folder | One `Music:` header line with a bundled file name exactly as its Fix lists, or `none (--no-music)`. |

If the total is more than about 5% off the target, cut or add words, or merge or split scenes,
recompute the durations and run the check again. Never adjust the numbers alone: step 3 measures
the real audio, so a number that does not follow from the words only moves the overrun there.

## 7. Stop for approval

Show the user the whole narration, one line per scene with its id, each scene's duration and the
total against the target, then the visual map (layout and why, each part's colour and icon) and
the music track; on-screen and motion notes stay in the file. Say in one line which request and
example the tour follows, and what is left out or replaced. Ask to approve or change, then wait.

- **Changes:** edit the storyboard bullet and copy it into `## Narration`, recompute the durations,
  run the check, and compare the new total with the target. If it is now more than about 5% off,
  say so and propose cuts (or a new target) in the same reply. Then show the changed lines and ask
  again. A change that needs a new fact goes back through the map (section 1).
- **Approved:** set the header to `Approval: approved by user on YYYY-MM-DD` with today's date and
  run the check again; it now exits 0. Any word changed after approval, for any reason, sets the
  line back to `Approval: pending` and goes to the user again. Never edit approved words silently.
- **`--yes`, or the user said not to stop:** set `Approval: skipped (--yes)`, run the check, and
  continue without waiting, showing the narration and visual map in your reply so they are on record.

## 8. Gate

Step 2 is done when all of these are true:
- `<output-dir>/tour-plan.md` exists in the shape of section 6, and every scene has at least one ref.
- The estimated total in the check's summary line is within 15% of the target duration.
- The `Approval:` line says `approved by user on <date>` or `skipped (--yes)`.
- The plan check command from section 6 exits 0, run after the last edit.

If the check still fails after three honest attempts, stop and show the user its output rather
than removing refs or claims to make it pass. When the gate holds, go on to step 3.
