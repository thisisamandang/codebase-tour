# Adding another agent

codebase-tour is one skill tree, `skills/codebase-tour/`, that Claude Code and Codex both read.
Supporting another agent means adding a way for that agent to find the tree. It never means a
second copy of the skill, a second `SKILL.md`, or a fork of the instructions.

## Agents supported today

| Agent | Project discovery path | Invoke (clone, copy, `npx skills add`) | Invoke (plugin) | Plugin manifest |
|---|---|---|---|---|
| Claude Code | `.claude/skills/codebase-tour` (symlink to `skills/codebase-tour`). Personal: `~/.claude/skills/` | `/codebase-tour` | `/codebase-tour:codebase-tour` (documented) | `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` |
| Codex | `.agents/skills/codebase-tour` (symlink to `skills/codebase-tour`), scanned from the working directory up to the repo root. Personal: user-level `.agents/skills/` | `$codebase-tour`, or pick it from `/skills` | `$codebase-tour:codebase-tour` (inferred from Codex source, not documented) | `.codex-plugin/plugin.json` with `"skills": "./skills/"`; Codex also reads `.claude-plugin/marketplace.json`. Optional UI text in `skills/codebase-tour/agents/openai.yaml` |
| (next agent) | `<its project skills folder>/codebase-tour` | `<its form>` | `<its namespaced form, or none>` | `<its manifest, or none>` |

The last row is the template: copy it, fill it in, and do the same for the table in the README.

## How to add an agent

1. **Find its project-level skill path.** Look in the agent's documentation for the folder it scans
   for skills inside a repo, and add a symlink to the real skill, relative so it survives a clone:

   ```
   mkdir -p <agent-folder>/skills
   ln -s ../../skills/codebase-tour <agent-folder>/skills/codebase-tour
   ```

   Add the symlink to `.gitattributes` with `-text`, as the two existing ones are, so Git never
   rewrites it. Then extend `check_symlinks` in `scripts/validate.py` (and its tests) to require
   the new link, so CI notices if it goes missing.
2. **Add its plugin manifest, if it has one.** Point it at `./skills/`. Use the same `name`,
   `version` and `license` as the others; `scripts/validate.py` compares them with `SKILL.md`, so
   add the new file to its version check as well.
3. **Document it.** Add a row to the table above and to the install and invocation tables in
   `README.md`: where the skill is discovered, how it is invoked (bare and namespaced), and the
   install command.
4. **Run the three examples in that agent.** Use `examples/tiny-api`, `examples/cli-tool` and
   `examples/web-app`, with the same gates, from a clean clone. Fix any wording that only worked
   because of how the first agents behave. Fix the wording, never fork the skill.

## Rules to keep

- Everything under `skills/codebase-tour/` stays neutral. `python3 scripts/validate.py` checks the
  following in every markdown file there, and prints a `Fix:` line for each problem:
  - no argument or path placeholders: `$ARGUMENTS`, `${ARGUMENTS}`, `$0` to `$9` (a price such as
    `$0.50` or `$10` is fine), or any `${CLAUDE_...}` variable such as `${CLAUDE_SKILL_DIR}`;
  - no `` !`command` `` shell injection;
  - no Claude Code frontmatter extensions (`allowed-tools`, `argument-hint`, `context`, `model`, and
    similar);
  - no agent tool names: `Read tool`, `Write tool`, `Edit tool`, `Agent tool`, `Task tool`,
    `shell tool`, `Bash`, `Grep`, `Glob`, `AskUserQuestion`, `apply_patch`, `subagent_type`,
    `WebFetch`, `WebSearch`, `NotebookEdit`, `TodoWrite`;
  - no composition code (`<script`, `gsap`, `timeline(`, `@keyframes`, `class="clip"`,
    `data-start=`).

  It does not catch every possible tool name. A tool name it does not know passes, so review new
  wording for neutrality yourself.
- Frontmatter is `name`, `description`, `license` and `metadata` only. The description is one line
  of at most 500 characters.
- If one step needs different instructions for one agent, add a short note naming that agent
  inside that step's reference file. Do not create a second `SKILL.md`.
- Keep the version number identical in `SKILL.md` and every manifest.
