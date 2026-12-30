# Design: tours that move (codebase-tour v0.2)

Date: 2026-12-29. Status: approved by Aman 2026-12-29; implemented.
Binding spec it amends: `docs/BUILD.md` (gitignored). Where this design and BUILD.md disagree,
this design wins and BUILD.md is updated to match as part of the work.

## Intent

Aman watched the v0.1 tours and they "feel flat, like a slideshow". Frames from the best one
(`examples/tiny-api/tour-output-2026-12-28-232044/tour.mp4`) show why:

- One layout for the whole video: a row of small identical grey boxes along the top, a code panel
  and a caption below. Scenes swap the panel; nothing else changes.
- No camera movement and no change of scale. Active parts only get an outline.
- Parts have no colour, icon or shape of their own, and the layout is always a row whatever the
  real relationship between parts is.
- Large empty regions; code shown small.
- Silence under the voice: no music, nothing sounds when something arrives.

The goal is a tour that holds a new developer's attention the way the `brag` skill's launch videos
do, without giving up the v0.1 guarantee that everything on screen is tied to a file and line.

## Goals

1. **Structure you can see.** Before storyboarding, the agent does the analysis the
   `visual-explainer` skill does before drawing: how the parts relate (a flow, layers, or a hub
   with spokes), one colour per part, one simple icon per part chosen from what it does. The
   relationship picks the layout, so different repos get different-looking maps.
2. **Motion with a purpose.** Each scene states what moves: the camera pushes into the part being
   discussed and its code opens large beside the still-visible map, then pulls back; items arrive one at a
   time as the voice names them; changing values count (`stock 60 → 56`); the hook lands within the
   first 3 seconds.
3. **Sound.** A quiet bundled music bed under the narration, and sparse sound effects on arrivals
   and transitions.
4. **Shorter.** Default length 60 seconds (was about 90). `--duration` still overrides.
5. **Still grounded.** Every word on screen still comes from the plan and every code element is
   still checked by `check_refs.py`. Icons, colour and motion carry no words.

## Non-goals

- Explaining a single function as its own kind of video. Agreed as a separate, later project that
  builds on this one. "Explain this function" stays a should-not-trigger prompt for now.
- AI-generated images. `visual-explainer` sends a prompt to OpenAI or Gemini; that costs money,
  needs a key, sends repo content off the machine, and draws text that cannot be checked. Only its
  analysis method is borrowed, not its image generation.
- Using the `superpowers` skills at run time. They guide how the skill is built (test-first skill
  edits, subagent build and review), but the tour skill must run in Codex and without them
  (BUILD 2.2), so it never names or depends on them.
- Beat-locking the whole video to the music. Narration sets the timing; music is a bed.

## Anti-goals (a failure even if it works)

- Motion that hides information: text pulled off screen before it can be read, code moving while
  the voice explains it, or a viewer unable to say afterwards what the parts were.
- Gimmicks that could belong to any video: glitch, chromatic splits, camera shake, random
  particles, colour washes. Every motion must point at something in this repo.
- Music that competes with the voice or makes narration harder to follow.
- Any data leaving the machine, any sign-in, or any new heavy dependency.
- Any weakening of the existing checks.

## Constraints (unchanged from v0.1)

- Portability (BUILD 2.2) and best practices (BUILD 8) in every skill file; SKILL.md under 150
  lines (it is at 149, so additions need equal cuts) and its description unchanged (427 chars).
- No Hyperframes composition code in the skill. Step 3 describes the result; the Hyperframes
  skills build it. The brief may name registry items to start from.
- Hyperframes commands run from `<output-dir>` with `HYPERFRAMES_NO_TELEMETRY=1`; no `feedback`,
  no `media-use` sign-in, `resolve` or `generate`.
- Aman handles git. No git state changes.

## Approaches considered

Visuals had one sensible approach: since composition code is banned, the change lives in the
instructions (a visual analysis in step 2, a motion line per scene, a richer step-3 brief that
points Hyperframes at its registry's camera moves, kinetic type and transitions), plus checks.

Music had three:

| Approach | Trade-off |
|---|---|
| **Bundle 2-3 licence-clean tracks in the skill (chosen by Aman)** | Offline, same result every run, no account. Adds a few MB; tracks must be licence-clean. |
| Generate locally with MusicGen (via `media-use`) | Fully local, no account, but ~300 MB first download, slow without Apple GPU, uneven quality. |
| HeyGen music catalogue (via `media-use`) | Best tracks, free, but needs an account and sign-in, and a mood query leaves the machine. |

Sound effects need no choice: the Hyperframes `media-use` skill already ships about 20 local,
licence-free (Pixabay) effects (pop, whoosh, click-soft, chime, typing...). The tour uses those
from the installed `media-use` skill rather than copying them, since Hyperframes' skills are
already a requirement.

## What Aman decided

- Videos should pop the way `brag` videos do; the problem is "flat, like a slideshow".
- Default length 60 s.
- Music: bundle tracks in the skill, CC0 only. Licences are shown to Aman before any file is added.
- The new visual rules go in one new reference, `references/visuals.md` (visual map, motion,
  pacing, audio), linked from SKILL.md and read in steps 2 and 3. BUILD 8's "one reference file
  per step" gets this one named exception; the 100-250 line limit and the no-cross-links rule
  still apply to every reference, including this one. Step files keep their current size apart
  from the lines that point to it.
- Function-level explainer: later, separate project.
- The proposal (colour and icon per part, layout from the relationship, camera push and pull,
  one-at-a-time arrivals, count-ups, a 3-second hook, quiet music, soft effects, `--no-music`)
  was approved as sketched.

## The design

### Options (SKILL.md)

- `--duration` default becomes about 60.
- New `--no-music`: no music bed and no sound effects; narration unaffected. (My call: one flag
  for both, because a quiet-music-but-clicks setting is not worth a second option.)
- `--no-voice` keeps music and effects unless `--no-music` is also given.

### Step 1 (map): unchanged

The code map stays a description of the code. Visual choices go in the plan.

### Step 2 (script): add a visual map and a motion line

- Sizing at 60 s: `round(60 / 7.5)` = 8 scenes. The opening and the close take one scene each
  under 75 s (existing rule). Update the worked numbers and examples from 90 s to 60 s.
- New plan section `## Visual map`, written before the storyboard, from the code map:
  - `Layout: flow | layers | hub` with one sentence on why (from how the parts call each other).
  - An optional `Accent: #rrggbb` line says where the accent came from (a file on the step 1
    filtered list, or neutral); the checker ignores it.
  - One line per code-map module: `- <module id>: colour #rrggbb, icon <one or two words>`.
    Icons are simple shapes Hyperframes draws (shield, box, funnel, gear, database, arrow fork...),
    chosen from what the part does. Colours are distinct, readable on the dark theme, and include
    the accent.
- Each storyboard scene gains a fourth bullet, `motion:`, naming what moves and when, in words
  (for example "camera pushes into Validation; snippet opens beside the map; token `pencil-set × 4`
  slides in on 'four'"). It is description, never code or a registry item name.
- Pacing rules taken from `brag`'s planning guidance: text enters fast (0.3-0.6 s) and then holds
  for its reading time (about 0.8 s for a 1-3 word label, about 0.3 s per word for a sentence,
  minimum 1.2 s); code holds still while the voice explains it; sequential items arrive one at a
  time on the words that name them. The first scene's first 3 seconds show the example input or a
  real artifact in motion, not a title card.

### Step 3 (compose): a brief that asks for movement and sound

- The brief gains the visual map, each scene's `motion:` line, and replaces "One restrained dark
  theme... One diagram that grows" with direction to:
  - lay the map out by `Layout:`, each part in its colour with its icon and its file label;
  - push the camera into the active part and open its snippet large beside the map (the map
    stays visible with the active part lit), then return to
    the map between parts;
  - keep labels 24 px or larger after any scale change;
  - start from registry items where one fits (camera moves, kinetic type, transitions,
    counters), restyled to the visual map;
  - never use effects that point at nothing (glitch, shake, chromatic split, particles).
- `Audio:` line becomes: narration per scene; music bed from the copied bundled track at about
  0.12-0.15 volume under the voice (about 0.3 only in gaps of 2 s or more where nobody speaks),
  fading in over the first second and out over the final hold, after the last spoken word
  (revised after judge round 1); sound effects only on arrivals, camera moves and the
  closing, at most one per scene, chosen from `media-use`'s bundled effects, at 0.4-0.6 volume.
  Under `--no-music`: narration only, as in v0.1.
- The step copies the chosen track from `<skill-dir>/assets/music/` and the chosen effects from
  the installed `media-use` skill's `audio/assets/sfx/` into `composition/assets/` before
  handing off, because Hyperframes serves only files inside the project.
- The grounding rule "no music, sound ... icons" becomes "no media beyond the voice files, the
  copied music and effects; icons are drawn shapes; no stock or AI images".
- The hand-off still skips `media-use` sign-in, `resolve` and `generate`: the music is decided.

### Bundled music

- `skills/codebase-tour/assets/music/`: four tracks chosen by Aman (2026-12-29), all CC0 from
  OpenGameArt: `lofi-hip-hop.ogg` (lofi hip hop, the default), `happy-lofi-day.mp3`,
  `lofi-again.ogg` and `calm-piano-1.mp3`. Each is long enough for 60 s and usable up to about
  3 minutes (loop or crossfade is Hyperframes' job), calm and steady enough to sit under speech.
  `CREDITS.md` names each track, author, source URL and licence; the default is its first row.
- Licence: CC0 / public domain only (Aman's decision), so no credit has to travel with each video.
  `CREDITS.md` still records each track's author, source page and licence. Ruled out on 2026-12-29: FreePD (site permanently closed) and Pixabay music
  (its licence forbids distributing an unedited file "on a Standalone basis", which a file in a
  repo is). CC BY sources (incompetech, the ende.app tracks `brag` ships) are out under the CC0
  rule. Candidates to check: CC0 tracks on OpenGameArt and other sources that publish a CC0
  licence per track. Each licence is confirmed from the source's own page, not a third party's credit.
  No track is added until Aman has seen the candidates and their licences.
- Step 2 picks one track per tour (default the first row of `CREDITS.md`); the plan names it on an
  `Music:` header line next to `Voice:`, or `none (--no-music)`.

### Checks

- `check_refs.py plan`: FAIL when a scene has no non-empty `motion:` bullet; when `## Visual map`
  is missing, its `Layout:` is not one of `flow`, `layers`, `hub`, a codemap module (when
  `codemap.json` sits beside the plan) has no visual-map line, a colour is not `#rrggbb`, or two
  parts share a colour; when the `Music:` header is missing or names a track that is not in
  `<skill-dir>/assets/music/` and is not `none (--no-music)`. Tests first (M1 rule).
- `validate.py`: every file in `assets/music/` is listed in `CREDITS.md` with licence CC0; the
  reference checks accept `visuals.md` as the one non-step reference (still 100-250 lines, linked
  from SKILL.md, no links to other references).
- Step 4 gate adds: `ffprobe` finds one audio stream unless both `--no-voice` and `--no-music`.

### Spec, docs and evals

- BUILD.md: decisions table (length 60 s, music on and bundled, effects on), options, sections 5
  and 6 for the above, section 10 note on `media-use`'s effects path.
- README: options, credits, "how it works", the sample poster from a new 60 s render.
- `evals/cases.md`: add a "does it feel like a slideshow?" score (engagement) to the blind
  comparison, and a case using `--no-music`. Trigger prompts unchanged.
- Re-render the three examples at 60 s. Blind-judge the new tiny-api tour against the v0.1 tour
  and the no-skill baseline. Success: it wins on engagement and does not lose on accuracy,
  specificity or trace quality.
- Equal length (my call): the v0.1 comparison tour is re-rendered at `--duration 60` from a
  saved copy of the v0.1 skill, so the judge compares motion and sound, not coverage. The
  no-skill baseline is also asked for 60 s.
- What the judge gets (my call), since a model cannot watch or hear a video: frames at 2 per
  second for every scene, the narration and plan, the composition's timeline (what moves when),
  and audio measurements from `ffmpeg` (loudness of music under voice vs. voice alone, so masking
  shows). Engagement is scored from that. At most 3 render-and-judge rounds; then stop and report.
  Aman watches the final candidate before it counts as done (one human checkpoint).
- The cli-tool `--no-voice` eval now expects an audio stream (music) unless `--no-music`.

## Builder notes (my calls)

- Before any edit, copy the v0.1 skill to the scratchpad as the rollback point and the source of
  the equal-length comparison (the repo has no git history yet).
- The accent-colour search moves from step 3 to step 2, because the visual map needs it.
- Count-ups only show values the code map's `trace.example` records (`stock 60 → 56`), so they
  stay grounded; the number on screen is in the plan's on-screen line.
- The build pauses at the licence review; nothing else waits on Aman until the final watch.

## How it gets built

Following `superpowers:writing-skills`: the v0.1 tiny-api tour is the failing baseline (judged a
slideshow); change the instructions, render, judge, repeat until the success bar above is met.
Implementation runs as subagent tasks with a review after each, as in v0.1.

## Left to the builder

- Exact track choice among licence-clean candidates (after Aman sees them).
- Exact colours and icon vocabulary guidance, the wording of the new rules, and where cuts come
  from to keep SKILL.md under 150 lines.
- Which registry items the brief suggests, after checking `npx hyperframes catalog`.
- Whether the visual map's colour rule needs a contrast check, and how strict.
