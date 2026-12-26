# skill-audit

Read-only audit of a Claude Code `SKILL.md` against the rules measured on 59 public
skills (`mattpocock/skills` and `anthropics/skills`, read via the GitHub API on
2026-12-24 at two pinned commits). It answers one question: does this skill follow
the rules for frontmatter, description, body budget, support files and hygiene?

It does **not** say whether the procedure inside works for your project. A high
score means "conforme alle regole misurate", not "funziona nel tuo lavoro".

Nothing here writes to disk, runs the skill, or touches the network: the tool
reads the files of one folder and prints a report.

## Run

Pinned to the commit that ships this README:

```bash
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@b5149a7e5cb62fe526bdc7fe5924a6747437b33d#subdirectory=skill-audit" \
  skill-audit check path/to/my-skill
```

The commit above is the SHA of the code release; the README pin is updated in a
follow-up commit, so use the SHA from the repository README if you want the very
last one. Never quote an unpinned `git+https://…` URL as the install command: a
branch can move under you.

`<path>` is a skill folder (containing `SKILL.md`) or the `SKILL.md` file itself.
Always `uv`, never `pip`.

Options:

- `--json` prints a stable JSON report (`schema_version: 1`);
- `--quiet` prints one line: `<score>/100 PASS|WARN|FAIL`.

Exit codes: `0` no FAIL, `1` at least one FAIL, `2` usage error (path missing,
folder without `SKILL.md`).

## Output

On a skill that follows the rules (`esempio-skill/release-checklist` of the
article):

```
skill-audit: .../esempio-skill/release-checklist/SKILL.md
score: 100/100  PASS 9  WARN 0  FAIL 0

  PASS frontmatter
  PASS name
  PASS description
  PASS body
  PASS structure
  PASS support
  PASS invocation
  PASS hygiene
  PASS examples

stats: lines=34 body_lines=28 body_tokens~232 description_chars=107
exit: 0
```

On a skill with a vague description, a prose body and no example (the "naive"
skill of the article's benchmark):

```
skill-audit: .../skill-authoring/SKILL.md
score: 88/100  PASS 6  WARN 3  FAIL 0

  PASS frontmatter
  PASS name
  WARN description  nessuna clausola che dica quando usarla (use when / quando / trigger fra virgolette)
  PASS body
  WARN structure  nessun elenco né passi numerati: la procedura non è scalettata
                  4 paragrafo/i di racconto (fino a 84 parole): spiega il perché invece di istruire
  PASS support
  PASS invocation
  PASS hygiene
  WARN examples  nessun esempio né blocco di output atteso: l'agente deve indovinare il formato

stats: lines=104 body_lines=99 body_tokens~1226 description_chars=40
exit: 0
```

`--json` prints:

```json
{
  "schema_version": 1,
  "tool": "skill-audit",
  "skill": "path/to/SKILL.md",
  "directory": "path/to",
  "score": 100,
  "verdict": "PASS",
  "exit_code": 0,
  "summary": {"PASS": 9, "WARN": 0, "FAIL": 0},
  "checks": [
    {"id": "frontmatter", "status": "PASS", "messages": []},
    {"id": "name", "status": "PASS", "messages": []}
  ],
  "stats": {
    "lines": 34, "body_lines": 28, "chars": 1200, "body_chars": 900,
    "body_tokens": 232, "description_chars": 107, "description_tokens": 27
  }
}
```

The order of `checks` is always the same: `frontmatter`, `name`, `description`,
`body`, `structure`, `support`, `invocation`, `hygiene`, `examples`.

## The nine checks

| # | id | PASS / WARN / FAIL |
|---|---|---|
| 1 | `frontmatter` | FAIL: file not opening with `---` on line 1, unclosed frontmatter, YAML that does not parse, `name` or `description` missing |
| 2 | `name` | FAIL: missing, not lowercase-with-hyphens, over 64 characters. WARN: different from the folder name |
| 3 | `description` | FAIL: missing, over 1024 characters (spec ceiling). WARN: over ~150 characters (median measured: 125, from the mattpocock package: 19 of 20 anthropics skills are over it, so it is a house rule, not a norm of the 59; that is the length count, not the 18 of 20 that carry a "when" clause), no "when" clause, clause after the first 100 characters. A skill with `disable-model-invocation: true` is invoked by name, so the "when" WARN is skipped |
| 4 | `body` | FAIL: empty body, over 500 lines. WARN: over 150 lines (median of the body lines: 69 in mattpocock, 126 in anthropics; the file lines median is 76). Tokens are an estimate (characters / 4) |
| 5 | `structure` | WARN: no heading, no list or numbered steps, fewer than 20% of list items starting with an imperative verb (only for bodies over 80 lines), a prose paragraph of 70 words or more |
| 6 | `support` | FAIL: a link under `references/`, `reference/`, `scripts/`, `assets/`, `templates/` or `examples/` does not exist; absolute or Windows path. WARN: a local `.md` path that is not in the folder (it may be a file of the user's project, ignore it). Placeholder paths (`<slug>`, `{lang}`) are skipped |
| 7 | `invocation` | WARN: the description names effectful actions (deploy, commit, push, publish, merge) without `disable-model-invocation`; the body uses `scripts/` without `allowed-tools` |
| 8 | `hygiene` | FAIL: API key, token or private key pattern in `SKILL.md`. WARN: a sentence repeated verbatim from a `README.md` or `CLAUDE.md` in the same folder |
| 9 | `examples` | WARN: no example (a heading starting with Example / Esempio / Expected output, or the words "expected output") and no fenced block whose text contains "output" / "risultato". The fenced-block branch is lexical: a block that merely contains `print(output)` counts, so treat this check as a hint, not a verdict (present in 2 of 39 mattpocock skills and 8 of 20 anthropics ones) |

Score: `100 - 10 × FAIL checks - 4 × WARN checks`, floored at 0. One status per
check (the worst finding wins).

### Where the rules come from

The thresholds are the measured shape of the 59 public skills, not opinions:

- description median 125 characters (mattpocock) and 322 (anthropics); one skill
  over the 1024-character ceiling;
- body median 69 lines (mattpocock) and 126 (anthropics); one skill over 500;
- 24 of 39 mattpocock skills carry `disable-model-invocation`: they are invoked
  by name, and their description has no "when" clause. That is why check 3 skips
  the "when" warning for them;
- 0 of 39 and 1 of 20 use a `references/` folder.

### Limits (read before trusting a score)

- The "when" clause, the imperative heuristic and the "essay paragraph" are
  lexical heuristics: they can be wrong on a well-written skill that uses a
  different voice. They never produce FAIL, only WARN.
- A local `.md` link that is not in the folder is a WARN, because the same
  syntax also points at files of the user's project (a `docs/agents/domain.md`
  the skill tells the agent to create); the tool cannot tell the two apart.
- Check 8 looks for secret patterns, not for a secret you named differently.
- The score does not predict how an agent will behave with your skill. The
  benchmark behind this tool (`benchmark/` in the article folder) measures a
  reference agent on 14 tasks, not your agent on your work.

## Tests

```bash
cd skill-audit
uv sync
uv run pytest -q     # 52 tests: one per check, plus failing inputs and the CLI
```

The suite covers every check, a skill empty / broken YAML / missing description,
the stable JSON schema, the exit codes, and that the CLI never modifies the
files it reads (sha256 of the tree before and after).

## Contributing

Issues and pull requests on
[diario-di-un-analista-tools](https://github.com/andrea-dagostino/diario-di-un-analista-tools).
Keep the rules data-driven: if you change a threshold, say which measurement
moved it.

## License

MIT, see [LICENSE](LICENSE).
