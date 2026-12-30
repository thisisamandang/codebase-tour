# Visuals: making the tour move

Step 2 reads this to write the plan's visual map, each scene's `motion:` bullet and the `Music:`
header; step 3 reads it to turn them into the brief's visual direction and audio. One rule set
serves both, so the plan and the video cannot drift apart. The rules answer what made early tours
feel like a slideshow: one layout for every repo, identical grey boxes in a row, no camera movement
or change of scale, large empty regions, small code and silence under the voice. Every rule below
still serves the accuracy rules: colour, icons, motion and sound carry no words and assert nothing.

## The visual map

Do this analysis from `codemap.json` before writing the storyboard, because the layout decides
where every scene's motion goes. Type how the parts relate, using the trace steps (which part
hands to which) and each module's `role`:

| Layout | Pick it when | It looks like |
|---|---|---|
| `flow` | The trace passes through the parts in a chain, each handing to the next (a pipeline: parse, run, print). | Parts in a line, left to right (top to bottom in vertical), arrows between; the token travels along it. |
| `layers` | Parts stack by who may call whom (routes call services, services call storage, never upwards), and the result climbs back. | Bands stacked with the entry on top; the token drops down and the result rises back up. |
| `hub` | One part calls, or is called by, most of the others (a core, a store, a dispatcher, an event bus). | That part in the centre, the others on spokes; the token goes out along a spoke and back. |

Count the hand-offs: if most go through one part, it is `hub`; if they run one way down a stack and
the trace returns the same way, `layers`; otherwise `flow`. When two fit, pick the one that makes
the trace easiest to follow, because the trace is the spine. The reason on the `Layout:` line names
that evidence ("every command goes through the dispatcher"), not a taste. Different repos must look
different: a row of equal boxes is only right when the code really is a chain.

A focused run (the focused rules) may use `ring`, built like the hub: the focus in the centre, its
callers and called code around it. In vertical format it becomes three stacked lanes: callers on
top, the focus in the middle, called code at the bottom.

**Accent.** Find it first, because one part gets it. Look only in files on the step 1 filtered list:
a brand colour in CSS or theme settings, a README badge, a logo's fill. If none, use one neutral
accent such as `#58a6ff`. Never open a file on the never-read list to find a colour.

**Colours.** One per part, written `#rrggbb`, distinct, and readable on a dark background near
`#0d1117`:

- The accent goes to the part the trace centres on (where the decision happens), or the entry.
- Distinct means a different hue, not a different case or a slightly lighter shade: `#1F6FEB` and
  `#1f6feb` are the same colour and the plan check fails them. Avoid two neighbours on the wheel
  (blue and indigo) and red for an ordinary part, since red reads as an error.
- Use mid-to-light tones; a dark colour vanishes on a dark theme. Colour goes on borders, icons, the
  arrow into the part and the token while it is there. Label text stays light, never coloured text
  on a coloured fill, so contrast holds.
- A starting set that works on dark, in the order to take them, so neighbouring parts get far-apart
  hues: `#58a6ff` blue, `#e3b341` yellow, `#3fb950` green, `#f778ba` pink, `#bc8cff` violet,
  `#ff9e64` orange, `#39c5cf` cyan, `#a0e75a` lime. The accent replaces its nearest and comes first.
- A part's colour follows it everywhere: its box, its snippet panel's frame when the camera pushes
  in, the token's tint while it is inside. The viewer learns where code lives without reading.

**Icons.** One or two words naming a simple shape that Hyperframes draws as lines in the part's
colour, chosen from what the part does. Icons carry no words: no letters, logos, stock images or
icon fonts. Give each part a different icon where you can.

| Icon | Suits |
|---|---|
| `terminal` | A command-line entry point |
| `globe` | An HTTP server, a network client |
| `arrow fork` | A router or dispatcher that picks a path |
| `funnel` | Parsing, filtering, input validation |
| `shield` | Authentication, permission checks, guards |
| `gear` | Business rules, a service doing the main work |
| `database` | Storage, persistence, a cache |
| `box` | Data models, types, a package of helpers |
| `document` | Config, templates, files read or written |
| `clock` | Schedulers, jobs, retries |
| `envelope` | Queues, events, messages |
| `plug` | Adapters and integrations with other systems |

**Section format.** In `tour-plan.md`, after the header and before `## Storyboard`, one line per
codemap module, using its `id` (`colour` or `color` both pass). An optional `Accent:` line after
`Layout:` names the colour's source (a file, or neutral); the plan check ignores it:

```markdown
## Visual map

Layout: layers - routes call the order service, which alone reads and writes the stock store
Accent: #58a6ff, neutral (no brand colour on the filtered list)
- routes: colour #e3b341, icon globe
- order-service: colour #58a6ff, icon gear
- stock-store: colour #3fb950, icon database
```

## Motion

Every move points at something in this repo and says where to look next. Write what moves and when
in each scene's `motion:` bullet, in words tied to the narration.

- **Camera push, code beside the map.** When the voice explains one part's code, the camera moves
  into that part in a real move of at least 0.8 s that the viewer watches, never a scale hidden by
  a crossfade or a cut to a full-screen panel. The snippet opens from the part beside the map, never
  over or instead of it: the map stays on screen (it moves aside, or regroups into a rail: the parts
  in one compact column, icon and name at 24 px or more, files dropped, never the whole map scaled
  down; the snippet goes below a flow row too wide to leave room beside it) with the active part and
  the path so far lit, so the viewer always sees where the request is. The snippet stays fully open
  to its scene's end; the next scene opens by fading it (about 0.4 s) at its own size, never
  shrinking it, so code never drops below 24 px, then the camera pulls back, or pans straight to the
  next part when it is near. On a rail filling the frame's height, where a pan moves a few pixels,
  the highlight travels down the rail and the panel slides beside the new part instead, together a
  watched move of at least 0.8 s. Scenes that only add parts stay wide.
- **No ghost frames.** Once its fade (0.3-0.6 s) ends, every element is fully shown or gone; a map
  or panel left half-faded, or two pictures crossfading through a move, is a defect.
- **One at a time, fast.** Parts, arrows, list items and data fields arrive one by one, each landing
  just before the word that names it (show first, then name). The map act is short, so its parts
  arrive in quick succession as they are named, or the map builds as the token first reaches each
  part. The order of arrival teaches the structure; a finished diagram dropped in at once does not.
- **Count-ups only of real values.** A number may count from its old to its new value
  (`stock 60 → 56`) only when `trace.example` records both and the plan's `on screen` line shows
  them with their refs; before its cue only the old value shows (never `60 → 60`), and the new one
  lands on its spoken word. Never invent a metric. A changing value (a counter, the token's data)
  sits on or next to its part, never in a far corner.
- **The token carries the example.** A chip with the example's values travels along the arrows,
  takes each part's colour as it enters, and changes its values where the code changes them; the
  path so far stays lit, so the request's route is visible at a glance.
- **The 3-second hook.** Within the first 3 s the viewer sees the example input or a real artifact
  in motion (the request body sliding in, the command appearing, the seed data), never a title
  card, logo or empty frame. The first part arrives by the end of the first scene.
- **Code holds still while it is explained.** A snippet arrives whole and settles; while the voice
  talks about it, nothing scrolls, the camera does not move and the code is not typed on. A band may
  light the line the voice names. Moving code cannot be read, and typed-on code is built by script,
  which the code check cannot verify.
- **Labels at least 24 px after any scale change.** When the camera pulls back, labels shrink with
  the map: size them so they are still 24 px or larger at the widest view, at 1080p in landscape and
  in vertical, where the narrower frame means shorter labels (drop the files), not smaller ones.
  Code stays at least 24 px when pushed in.
- **The map uses the frame.** The map's full laid-out footprint, with every part's position
  reserved from the start, spans at least about 60% of the frame's width in the wide view (its
  height in vertical), never a strip across the top or a cluster in one corner.
- **One move at a time.** A camera move and an arrival never compete for the eye; the arrival waits
  for the camera to settle.
- **One map, one scene.** The persistent map with its token and trace counts as one scene in
  Hyperframes' "one scene per sub-composition" rule, so one sub-composition may span the storyboard
  scenes that show it.
- **Banned:** glitch, camera shake, chromatic split, particles and colour washes. They point at
  nothing in the code, they blur or hide text, and they could belong to any video. The registry
  and the sound-effect folder contain such items; skip them.

**The `motion:` bullet** is the fourth bullet of each scene, one physical line (the examples below
wrap for width), in words: what moves, in what order, cued to which spoken word. Never code, timings
in a code form, or a registry item name; step 3 and Hyperframes choose how to build it.

- Good: `- motion: camera moves in on Order rules; snippet opens beside the map, which regroups into
  a rail with Order rules lit; token "2 × enamel-mug" slides in on "two"; the snippet stays until
  the next scene`
- Good: `- motion: Route handlers, Order rules and Stock store arrive one at a time on their names,
  each with its arrow drawing in; camera stays wide`
- Bad: `- motion: zoom-through transition into the code with a strong ease-out` (a registry item
  and an implementation detail; describe what the viewer sees instead).
- Bad: `- motion: dynamic and energetic, lots of movement` (says nothing about what moves or when,
  so step 3 cannot build it and nobody can check it).

## Pacing

Pace comes from fast entrances and tight moves, never from pulling text off before it can be
read. Everything a viewer must read enters fast, then holds fully visible and settled:

| Element | Enters in | Then holds at least |
|---|---|---|
| Label or line of 1-3 words | 0.3-0.6 s | about 0.8 s |
| Sentence or data panel | 0.3-0.6 s | about 0.3 s per word, minimum 1.2 s |
| Snippet | 0.3-0.6 s | the whole time the voice explains it, and at least 0.4 s per code line, minimum 3 s |
| The hook | lands within the first 3 s | the longest hold of the opening |

- **Count the reads.** Add up each text item's enter time and hold, data panels included: the sum
  must fit the scene's duration. If it does not, cut text or split the scene in step 2; never speed
  it up. Items revealed in order and then held as one set count their overlapping holds once: after
  the last item lands, the set holds for its longest item's read; the closing reveals its cards in
  its first 2 s and holds them to the end, end hold included.
- **Sequential text keeps its hold.** When the naming words come faster than the holds, reveal
  the items quickly in order and keep the whole set on screen afterwards, rather than replacing
  each one before it is read.
- **Nothing leaves early.** A label or panel exits only after its hold, and the map stays on
  screen throughout, beside every snippet, so the viewer can say afterwards what the parts were.
- **Time goes to code, not to the map.** The map act is short (about 15% of the target), which
  pays for the snippet holds: a 12-line snippet needs 4.8 s still on screen, so it opens early.
- **The snippet budget.** A snippet scene starts with the push (at least 0.8 s) and the open (about
  0.5 s); the hold runs to the scene's end, and all three fit its measured length (audio plus about
  0.6 s). A token move waits until the snippet is open (the token moves on the map, the code stays
  still). The fade and pull-back open the next scene.

## Sound

Narration sets the timing; music is a bed under it, never beat-locked, never competing.

**Music.** Step 2 picks one track from `<skill-dir>/assets/music/`: the first row of that folder's
`CREDITS.md` by default, or another listed track the user asks for. It names it on the `Music:`
header line next to `Voice:` as a bare file name, or writes `Music: none (--no-music)`. In the video
it plays at 0.12-0.15 volume under the voice. It rises to about 0.3 only in a gap of 2 s or more
where nobody speaks; shorter pauses between lines stay at the voice level, so the bed never pumps.
It fades in over the first 1 s and out over the final hold, starting after the last spoken word.
Step 3 copies the track into the composition's `assets/`, because Hyperframes serves only files
inside its project.

**Sound effects.** At most one per scene, at 0.4-0.6 volume, and only on these moments:

| Moment | Suits | Example from the folder |
|---|---|---|
| A part, token or data panel arrives | a short soft accent | `pop`, `click-soft` |
| The camera pushes in or pulls back | a short swipe | `whoosh-short` |
| The close (the last file or command lands) | a gentle confirming tone | `chime` |

Never use glitch, bass impacts, risers or typing sounds: they point at nothing, swamp the voice,
or suggest code being typed when it is copied. Effects come from `audio/assets/sfx/` inside the
installed media-use skill (next to the hyperframes skill), whose `manifest.json` describes each
file. Step 3 copies the chosen ones only into the composition's `assets/`, never into this skill.
Step 3 chooses the moment from each scene's motion line and records it, with the file, in the brief.

**Flag combinations.** Step 4 checks the audio streams these imply.

| Flags | Plan header | Audio in the video |
|---|---|---|
| none | `Voice: <voice>`, `Music: <track>` | Voice, music at 0.12-0.15 under it, effects; one audio stream |
| `--no-music` | `Voice: <voice>`, `Music: none (--no-music)` | Voice only: no music and no effects; one audio stream |
| `--no-voice` | `Voice: none (--no-voice)`, `Music: <track>` | Music at about 0.3 throughout (nobody speaks), fading out over the final hold, effects; one audio stream |
| `--no-voice --no-music` | both `none` | A silent film: no music, no effects, no audio stream |

## Registry starting points

Hyperframes' registry holds ready-made camera moves, kinetic type, counters and transitions. Step 3
searches it before hand-building a move, from `<output-dir>` (or the project folder once it exists)
in a subshell, never from `<repo-root>`, through step 3's launcher, written `<hf>`. Use the default
search; do not take the optional on-device model download:

```
(cd <output-dir> && HYPERFRAMES_NO_TELEMETRY=1 <hf> catalog --query "camera zoom" --json)
```

Search is local. The JSON lists `results`, each with a `name`, a `type` (block or component) and a
`description`; read the descriptions, not just the names. Ignore any suggestion to report a search
that found nothing: no `feedback` command runs.

| Need | Queries that find it | Prefer |
|---|---|---|
| Camera push and pull | "camera zoom", "camera push", "zoom focus" | A wrapper that scales toward one element and back; skip blur, 3D tilt and shake |
| The map growing | "flowchart diagram", "connector line draw", "hub spoke network", "architecture layers" | Nodes whose connectors draw on in a set order |
| The token's route | "path follow", "motion path" | A small element travelling along an authored path |
| Kinetic type | "kinetic type", "stagger reveal", "crossfade" | Calm per-word fades and lifts for the hook and labels, over full-screen slams |
| Counters | "counter", "number count" | A count between two given values (a `count-up` component exists) |
| Transitions | "transition", "push slide", "dissolve" | Push, slide or dissolve; skip distortion, glitch and flash families |
| A code line highlight | "highlight code" | A band behind one line, applied to static code |

- **Restyle to the visual map.** Every item takes the dark background, the parts' colours, the
  accent and the bundled monospace font; strip its own sample text, stock media and logos, because
  only plan text may appear.
- **Code stays static.** Registry code blocks usually type code on or fill it from a variable.
  Use their framing at most; each snippet is still static text in an element marked with its ref.
- **A starting point, not a requirement.** If nothing fits, Hyperframes builds the move by hand.
  The plan's `motion:` bullets never name items; step 3's brief may name one to start from.
