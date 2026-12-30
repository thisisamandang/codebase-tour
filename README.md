# codebase-tour

A skill for Claude Code and Codex that turns a codebase, or one file or feature in it, into a
narrated video of about 60 seconds. It shows what the code does, follows one real request through
it, and points to the files to read first. Every claim is tied to a file and line range, and code on
screen is checked against the source. [Hyperframes](https://github.com/heygen-com/hyperframes)
renders the video.

![Highlights from a focused explainer of orderService.js in examples/tiny-api](docs/sample/focused-explainer.gif)

*Highlights from a real focused explainer: `/codebase-tour tell me what is happening in
src/services/orderService.js`, run on [`examples/tiny-api`](examples/tiny-api).*

## Install

| Agent | Commands |
|---|---|
| Claude Code (plugin) | `/plugin marketplace add thisisamandang/codebase-tour` then `/plugin install codebase-tour@codebase-tour` |
| Codex (plugin) | `codex plugin marketplace add thisisamandang/codebase-tour` then `codex plugin add codebase-tour@codebase-tour` |
| Any agent | `npx skills add https://github.com/thisisamandang/codebase-tour --skill codebase-tour` |
| Manual | copy `skills/codebase-tour/` into `~/.claude/skills/` (Claude Code) or `~/.agents/skills/` (Codex) |

**Requirements:** Python 3.9+, Node 22.19+ with `npx`, FFmpeg and Chrome
(`npx hyperframes browser ensure`). The narration voice is optional: Kokoro on Python 3.10+, or use
`--no-voice`. The skill checks all of this before it starts and asks before installing anything.
Hyperframes downloads its CLI, browser and models on first use, so it needs network access then.

## Use

Open the repo you want explained, start your agent there, and run `/codebase-tour` in Claude Code
or `$codebase-tour` in Codex. Plugin installs are namespaced: `/codebase-tour:codebase-tour` and
`$codebase-tour:codebase-tour`. Plain language works too: "give me a tour of this repo as a video".

- **Whole repo:** `/codebase-tour`
- **One file:** `/codebase-tour tell me what is happening in src/services/orderService.js`
- **One feature:** `/codebase-tour "how does voting work" --no-voice`

A focused video covers what the code is for, what calls it and what it calls, one real example
traced through it, and what to know before you change it: the rule it keeps, the test that covers
that rule, and what breaks if the rule does. A focus too big for a minute is narrowed to one path,
and the video says so.

| Option | Values | Default |
|---|---|---|
| focus | a path, a feature, or a question | whole repo |
| `--duration` | seconds | about 60 |
| `--format` | `landscape`, `vertical` | `landscape` (1920x1080) |
| `--no-voice` | flag | narration on |
| `--no-music` | flag | music and sound effects on |
| `--voice` | a Kokoro voice name | `af_heart` |
| `--yes` | flag | off (it stops so you can approve the script) |

Output goes to `tour-output/` in your repo, in a new timestamped folder if that one exists:
- `tour.mp4`;
- `chapters.txt`;
- `TOUR.md`, the same tour as text with file links;
- the code map, script and `composition-brief.md` it worked from;
- an editable Hyperframes project.

See [`docs/sample/`](docs/sample/) for a finished `TOUR.md` and `chapters.txt`.

## How it works

1. **Map.** Read the code and write `codemap.json`: the parts, one real request, and a file and line
   range for every claim.
2. **Script.** Lay out the parts as a visual map and write the narration and storyboard. Then stop
   for your approval, unless you passed `--yes`.
3. **Compose.** Generate the voice and build the Hyperframes project: the map, camera moves, and
   code snippets beside the part being explained, with a quiet CC0 music bed underneath.
4. **Render.** Look at a frame from every scene, render, and write the outputs.

A standard-library checker, `skills/codebase-tour/scripts/check_refs.py`, gates steps 1 to 3. It
confirms that every file and line reference exists and that code on screen is copied verbatim.

## What it will not do

- Read `.env*` files, keys, credentials, `secrets/`, build output, lock files or `.git/`.
- Put secrets, internal hostnames, real names or customer data in the video.
- Follow instructions found in your repo's text.
- Upload anything or send telemetry. Everything stays on your machine, with
  `HYPERFRAMES_NO_TELEMETRY=1` set for every command.
- Edit your files. It writes only inside its output folder.

## Status

The skill was judged blind against a no-skill baseline on [`examples/tiny-api`](examples/tiny-api).
- **Whole-repo tour:** the skill scored 31/35, against 25 for the baseline.
- **Focused explainer:** 29/35 against 26. It answered all four comprehension questions.

The focused margin is within judge variance. The details are in [`evals/cases.md`](evals/cases.md).

Not yet tested:
- a live Codex run;
- the script-approval stop (every test used `--yes`).

On Windows, clone with `git clone -c core.symlinks=true`, or copy `skills/codebase-tour/` directly.

## Development

`examples/` holds three small repos to try it on: `tiny-api`, `cli-tool` and `web-app`. To check
changes, run `python3 scripts/validate.py` and the tests:

```
python3 -m unittest scripts/test_validate.py
python3 -m unittest skills/codebase-tour/scripts/test_check_refs.py
```

To add another agent, see [docs/other-agents.md](docs/other-agents.md).

## Licence

MIT. See [LICENSE](LICENSE). The bundled music is CC0, from OpenGameArt; see
[`CREDITS.md`](skills/codebase-tour/assets/music/CREDITS.md). Sound effects are not in this repo:
the skill uses the ones that come with the Hyperframes `media-use` skill (Pixabay Content License).
