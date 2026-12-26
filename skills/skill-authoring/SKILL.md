---
name: skill-authoring
description: "Use when writing or reviewing a SKILL.md for Claude Code: a routing description, a short body, detail in references/."
---

# Skill authoring

Write the description first, then keep the body a procedure, then move the
reference material out.

1. Write `description` as a routing rule: what the skill does, then `Use when ...`
   with the words the user would actually say. Put the trigger in the first
   100 characters and keep the whole description under 150 characters.
2. Name the folder and the `name` key the same way: lowercase, hyphens, maximum
   64 characters.
3. Write the body as numbered steps, verb first. No essay: one line per step.
   Stay under 150 lines; over 500 is a defect.
4. Move formats, tables and long lists to `references/<name>.md` and link the
   file from the body by relative path, so the agent opens it only when needed.
5. Add an example with its expected output.
6. If the description names actions with effects (deploy, push, publish, merge),
   add `disable-model-invocation: true`. If the body calls a script shipped in a
   `scripts` subfolder, declare `allowed-tools`.
7. A user-invoked skill (with `disable-model-invocation`) does not need a
   "when" clause. Never put secrets, README text or project files in a skill.

Checklist to run before finishing: `references/checklist.md`.
