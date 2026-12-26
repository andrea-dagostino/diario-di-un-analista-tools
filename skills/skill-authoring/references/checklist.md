# Checklist before finishing a skill

- [ ] `SKILL.md` opens with `---` on line 1 and the YAML parses.
- [ ] `name` matches the folder name, lowercase with hyphens, max 64 char.
- [ ] `description` is a single line, under 150 characters, and says when to use
      the skill: `Use when ...` inside the first 100 characters.
- [ ] The body is numbered steps, verb first; illustrative examples numbered
      are fine inside a step.
- [ ] Body under 150 lines. Over 500 lines is a defect: move the rest out.
- [ ] Reference material lives in `references/` and every local `.md` link
      resolves to a file in the folder.
- [ ] At least one example and its expected output.
- [ ] Effectful actions in the description have `disable-model-invocation: true`.
- [ ] `scripts/` in the body means `allowed-tools` in the frontmatter.
- [ ] No API keys, tokens, private keys, README paragraphs or project files.
