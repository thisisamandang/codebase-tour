# Step 3: Narrate and compose

Produce one voice file per scene (unless `--no-voice`), caption word timings, the brief
`<output-dir>/composition-brief.md` and the Hyperframes project in `<output-dir>/composition/` with
the plan's music and effects (unless `--no-music`). Voice comes first: audio length drives scene
length, never the reverse. Work through the sections in order; section 7 is the gate.

## 1. Load the Hyperframes skills

Load `hyperframes`, `hyperframes-cli`, `hyperframes-registry` and `media-use`
as skills, or, if your skill list lacks them, read their `SKILL.md` from `~/.agents/skills/<name>/`
or `~/.claude/skills/<name>/`. In `hyperframes`, read `references/types/explainer.md` and
`references/captions.md`. Run no usage-note command before section 2's answer.
**The launcher, `<hf>`.** Steps 3 and 4 write the Hyperframes CLI as `<hf>`: the launcher the
`hyperframes` skill defines (`references/plugin-installation.md`), or a script in `<output-dir>`
calling it (not a shell function or variable, which may not survive between commands). Only the
preflight runs plain `npx hyperframes`; only the final message shows it, for the user to type.
**Every Hyperframes command in this step**, including those its skills ask for (usage note,
`memory`, `lint`, `catalog`, `add`, `timeline`), runs in a subshell in `<output-dir>/composition`
("the project"; `<output-dir>` before it exists), never `<repo-root>` (its `.env`), with
`HYPERFRAMES_NO_TELEMETRY=1`, and each `tts` with the preflight's `HYPERFRAMES_PYTHON=<path>` if set.

Start only if `tour-plan.md`'s `Approval:` records approval or `skipped (--yes)`. Its header and
scenes are final; narration changes only under section 3's overrun rule.

## 2. Ask once, before building

Use the `whisper-cpp` result from the preflight doctor (no new run). Ask in one message, and wait:

- **Usage note.** The Hyperframes skills each ask to send a usage note: ask once (safety rules). On
  a yes, run each skill's usage-note command; on a no, skip them all and do not ask again.
- **Transcription**, only if `whisper-cpp` is not ok (and not `--no-voice`): caption timing needs
  it, and the first one installs whisper-cpp through Homebrew and downloads a 0.5 GB model, which
  needs network and writes outside the project (in a sandbox, run it outside). Ask whether to go
  ahead; if it cannot run, use estimated timing (section 4), noted in the brief. When ok, do not ask.

With `--yes` or if the user said not to stop, do not ask: send no usage note, and if `whisper-cpp`
is not ok, use estimated caption timing (section 4), not an install.

## 3. Create the project, then the voice

Create the project first: `init` refuses a non-empty folder, and the voice files go in its `assets/`:

```
(cd <output-dir> && HYPERFRAMES_NO_TELEMETRY=1 <hf> init composition --skip-skills --non-interactive --resolution landscape)
```

Use `--resolution portrait` for `--format vertical`; both are 30 fps. `init` also writes
Hyperframes' `AGENTS.md` and `CLAUDE.md` there; where they differ from this step, this step wins.

**Music and sound effects**, now that the project exists (skip both under `--no-music`): copy the
plan's `Music:` file (`<track>`) and the effects you pick by the visuals file's sound rules:

```
mkdir -p <output-dir>/composition/assets/music <output-dir>/composition/assets/sfx
cp <skill-dir>/assets/music/<track> <output-dir>/composition/assets/music/
cp <sfx-dir>/<effect>.mp3 <output-dir>/composition/assets/sfx/
```

`<sfx-dir>` is the media-use effects folder the visuals file names; copy, never link, and only into
the project, which is all Hyperframes serves. No such folder: no effects, and `Audio:` says so.

**Narration, one file per scene**, by local Kokoro: the voice is decided, so skip `media-use`'s
`auth status` and HeyGen sign-in. The text is exactly the scene's approved `- narration:` line:

```
(cd <output-dir>/composition && HYPERFRAMES_NO_TELEMETRY=1 <hf> tts "<narration>" --voice <voice> --output <output-dir>/composition/assets/voice/<scene-id>.wav --json)
```

`<voice>` is the plan's `Voice:` value. It prints one line of JSON: check `ok` and read
`durationSeconds` (it matches `ffprobe` to the millisecond; measure nothing else). If a line
contains a double quote, `$`, a backtick or a backslash, the shell would alter it: write it to
`<output-dir>/voice-text/<scene-id>.txt` and pass `--text-file <that path>` instead. Never pass
`--speed`: it sounds unnatural and hides an overlong script instead of fixing it.

**Scene lengths.** Each scene lasts its `durationSeconds` plus a hold of about 0.6 s (0.5 to 0.8),
rounded up to 0.1 s; the last scene holds 1.5 s, so the film does not end on the final syllable.
Scenes run back to back from 0, each voice file starting at its scene's start; the root is the sum.
**`--no-voice`:** run no `tts` and no transcription. Each scene lasts the plan's `- duration:`; the
last one gets 0.7 s more, so the film still ends on a 1.5 s hold.

**Overrun.** If the total exceeds the target by more than 15% (above 69 s for 60 s), cut words, map
detail before trace steps. Edit the `## Narration` line and the `- narration:` bullet alike and set
that scene's `- duration:` to `words / 2.9 + 0.8` rounded to 0.5. Set `Approval: pending`, show the
user each changed line, old and new, and on their yes write
`Approval: approved by user on YYYY-MM-DD` (under `skipped (--yes)`, keep it and just tell them).
Run `python3 <skill-dir>/scripts/check_refs.py plan <output-dir>/tour-plan.md --repo <repo-root>`
until it exits 0, regenerate the changed scenes, re-measure, repeat while over. Under is fine.

## 4. Caption word timings

Captions follow Hyperframes' captions reference, with words from the narration, never the
transcript (whisper mishears code terms). Transcribe and rename in one command, because the
transcript lands next to the wav and the next run overwrites it:

```
(cd <output-dir>/composition && HYPERFRAMES_NO_TELEMETRY=1 <hf> transcribe assets/voice/<scene-id>.wav --model small.en --json && mv assets/voice/transcript.json assets/voice/<scene-id>.transcript.json)
```

`small.en` suits voices starting with `a` or `b` (English); for others follow `media-use`'s
language rule (`--model small --language <code>`), because `small.en` translates into English.

Then write `<output-dir>/composition/assets/voice/words.json`, one list for the whole film in the
captions reference's shape, seconds on the root timeline:
`[{"id": "w0", "text": "Ever", "start": 0.05, "end": 0.21}]`.

- A scene's caption words are its narration split on spaces, punctuation kept; a token with no
  letter or digit (a spaced dash) joins the word before it, as whisper gives it no time.
- Read each transcript first. When it has as many words as the narration, take each word's `start`
  and `end` by position and the `text` from the narration. If whisper split a hyphenated word
  ("in-memory"), match its parts and give the word the first part's `start`, the last part's `end`.
  When counts still differ or the transcript is nonsense, spread the narration words from its first
  `start` to its last `end` by character count, and list that scene in the brief.
- Add the scene's start time to every time; number the ids `w0`, `w1`, ... across the film.
- **No transcription:** spread each scene's words over its measured audio by character count; the
  brief says caption timing is estimated.
- **`--no-voice`:** captions show the narration timed by reading speed: spread each scene's words
  by character count from 0.15 s after its start to 0.8 s before its end (1.5 s for the last scene),
  still in `assets/voice/words.json`, the one place captions are read from; say so in the brief.

## 5. Write composition-brief.md

The brief is the whole request to Hyperframes. Write it in exactly this shape, one storyboard block
per scene, in order, up to `## Snippets`. Then append each snippet straight from the repo, never
retyped or shortened, because the gate compares every character (more backticks if it has four):

```
{ printf '### <ref> (scene <id>)\n````\n'; sed -n '<start>,<end>p' <repo-root>/<path>; printf '````\n\n'; } >> <output-dir>/composition-brief.md
```

````markdown
# Composition brief: <project name>

Objective: <one sentence: who learns what, e.g. "A newcomer learns how one order crosses the shop API.">
Project: <output-dir>/composition/ (render to <output-dir>/tour.mp4 in step 4)
Format: <landscape 1920x1080 | vertical 1080x1920>, 30 fps
Duration: <root duration> s (sum of the scene lengths below)
Audio: narration per scene, assets/voice/<scene-id>.wav from its start; music assets/music/<track>
at 0.12-0.15 under the voice, about 0.3 only in speech gaps of 2 s or more, fading in over the first
1 s and out over the final hold after the last word, looped with a short crossfade if the film is
longer than the track; effects from assets/sfx/ at 0.4-0.6, at most one per scene, only on arrivals,
camera moves and the close, as the scenes list (or: no effects, media-use's folder was not found).
(--no-voice: music at about 0.3 throughout, fading out over the final hold, plus effects. --no-music:
narration only, no music, no effects. Both: "Audio: none: a silent film.")
Captions: assets/voice/words.json, words from the approved narration, timings measured by
transcription (or: estimated by character count; or: --no-voice, timed by reading speed). No caption
group is a single word (merge it into a neighbour); a group ends no later than the next one starts,
and within a line groups are back to back.
<Any scenes whose timing was spread by character count.>

## Visual map and direction
<the plan's ## Visual map lines, copied as they are: Layout, Accent and one line per part>
- The map laid out by `Layout:` on a dark theme near #0d1117, each part in its colour with its drawn
  icon and plan label, its full footprint (every position reserved from the start) at least about
  60% of the frame wide; each scene moves as its motion line says (a watched move of at least 0.8 s
  into the active part: a real camera move, or on a full-height rail the highlight's travel plus the
  panel's slide; its snippet beside the map, which stays in view with that part lit; one arrival at
  a time; the token carrying the example, the path so far lit; changing values on or next to their
  part; text held as the pacing rules say; 24 px labels at every scale; no half-faded ghost frames;
  no banned effects). Real content from 0 s, never an empty or placeholder frame; map and panels
  fill the frame above the captions (snippet below a too-wide flow row, and always in vertical).
- Code in a bundled monospace font, ligatures off, at least 24 px at 1080p, never wrapped (the panel
  and font are sized so the longest line fits); each snippet open and still at least 0.4 s per line
  (minimum 3 s) and the whole time it is explained.
- Registry items to start from (searched as the visuals file says), restyled to the map: <or: none>.

## Storyboard

### s5-trace-chain: start 30.1 s, length 7.4 s
- narration: <exactly the approved line>
- on screen: <exactly the plan's on screen line>
- motion: <exactly the plan's motion line>
- effect: assets/sfx/whoosh-short.mp3 as the camera pushes in (or: none)
- snippet: src/routes/orders.ts:20-27 (or: none)

## Grounding rules

- Show only text the plan names (part labels, the project name, `snippet` code, the `command` as
  typed, quoted literals) and the captions. Shapes, icons, arrows and highlights carry no words.
- Code appears only from the Snippets section, as static text in the markup, a real newline between
  source lines, in an element marked data-tour-ref="<ref>", with the file path shown beside it.
  Never built by script, never supplied through a variable.
- No media but the voice files and the copied music and effects; icons are drawn; no stock or AI images.

## Snippets

### src/routes/orders.ts:20-27 (scene s5-trace-chain)
<the fenced lines, appended by the command above>
````

## 6. Build the composition

Hand the brief to the Hyperframes skills and follow the `hyperframes` work loop, with these changes:

- Skip its storylines step (`references/story.md`) and `SPEC.md` step (`references/spec.md`): the
  plan and brief replace them. Skip `history`, a second `doctor` (preflight ran it) and the
  `REVIEW.md` step (`snapshot --review`, `references/review.md`): step 4 reviews the frames.
- Skip every `feedback` command (`--rating`, `--search-miss`, any other): nothing leaves the
  machine without a separate request.
- Do not stop at the preview for approval (the user asked for the file), nor render; step 4 renders.
- Keep a `memory --json` preference only where it does not contradict the brief. Do not run
  `media-use` sign-in, `resolve` or `generate`, or offer other music or sound: it is decided, and
  the brief's audio, effects included, wins over Hyperframes' sound guidance.
- Scene lengths and voice files come from the brief; never stretch or trim audio to fit a picture.

The one thing this skill adds to the markup is the code marker on the element holding a snippet,
a `<pre>` or an element styled to keep whitespace, so indentation and line breaks do not collapse:
`<pre data-tour-ref="src/routes/orders.ts:20-27">...the eight lines, copied...</pre>`. The ref is
exactly the plan's (`path:start-end`, or `path:N`). Escape `<`, `>`, `&` as `&lt;`, `&gt;`, `&amp;`
(the gate decodes them). Colouring markup, CSS indentation and removing the common indent are fine:
the gate strips each line and drops blank lines at both ends; any other changed character fails.
The run command is an unmarked label: its text is not a copy of one file line. If a snippet's
longest line cannot fit at 24 px, never wrap it: take a narrower sub-range in the plan (plan check;
re-approval if words change).

## 7. Gate

Run both checks after the last edit. First Hyperframes' own check, summarised by section:

```
(cd <output-dir>/composition && HYPERFRAMES_NO_TELEMETRY=1 <hf> check --json | python3 -c "import json,sys; d=json.load(sys.stdin); print('ok', d['ok'], 'browserSkipped', d.get('browserSkipped')); [print(k, v['errorCount'], 'errors', v['warningCount'], 'warnings') for k, v in d.items() if isinstance(v, dict) and 'errorCount' in v]")
```

For details, save it (`check --json > .hyperframes/check.json`, long output may be cut) and read the
findings (`code`, `selector`, `sourceFile`, `message`, `fixHint`). Fix every error as its hint says,
lint errors first (layout and contrast wait for them). Weigh each warning: fix what a viewer would
notice (text off the frame, low contrast). Usually left: `line_unread` on a long snippet,
`text_below_floor` on 24-27 px text (Hyperframes' floor is 28 px, this skill's 24 px), `film_silent`
for a silent film. Then run the code check:

```
python3 <skill-dir>/scripts/check_refs.py composition <output-dir>/composition --repo <repo-root>
```

It compares each marked element with the repo and, with `tour-plan.md` beside the composition,
with the plan. Each `FAIL` line ends in a `Fix:`:

| FAIL says | Fix it by |
|---|---|
| element text differs from the file at line N | Copying the range again with `sed` into the element. Usual causes: retyped code, curly quotes, an unescaped `<`, a highlighter that dropped characters, a line broken in two. |
| scene <id>: planned snippet <ref> is not on screen | Putting the copied lines in static HTML in that scene, marked with exactly the plan's ref. A block that fills code from a variable shows up here. |
| code <ref> is not in the plan | Removing that code. Adding it to the plan instead changes approved content: `Approval: pending` and ask the user. |
| a marker inside a script or style element | Moving the code into static HTML; code built by script cannot be checked. |
| snippet longer than 12 lines | Taking a sub-range of at most 12 lines in the plan (plan check, re-approval if words change). |

Step 3 is done when, inside `<output-dir>/composition/`, `<hf> check --json` reports zero
errors and `browserSkipped` false (a skipped browser saw nothing), and `check_refs.py composition`
exits 0. If the same failure survives three honest attempts (environment errors do not count,
SKILL.md's Sandboxes), stop and show the user the output; never loosen the code or remove snippets.
