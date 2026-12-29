# diario-di-un-analista-tools

Open-source tools and MCP servers from [Diario di un Analista](https://www.diariodiunanalista.it), the blog of Andrea D'Agostino.

Each tool lives in its own folder, with its own README, dependencies and tests. Every tool can be installed and run with [uv](https://docs.astral.sh/uv/) straight from this repository.

## Tools

| Folder | What it does | Article |
|---|---|---|
| [private-synthetic-data](private-synthetic-data/) | MCP server that generates labeled synthetic text from private seed examples with a local Ollama model. The seeds never leave the machine: the agent only receives aggregate counts. | Generazione di dati sintetici con Ollama (diariodiunanalista.it) |
| [prompt-injection-probe](prompt-injection-probe/) | CLI that runs a documented prompt-injection battery (20 cases, 8 categories, 6 held-out) against the reference agent on Ollama or an OpenAI-compatible endpoint, with the guardrail layers measured one by one and all together. | Prompt injection negli agenti: esempi, tecniche e difese (diariodiunanalista.it) |
| [skill-audit](skill-audit/) | Read-only audit of a Claude Code `SKILL.md` against the rules measured on 59 public skills: frontmatter, description, body budget, support files, invocation, hygiene. | Claude Code skills: come scrivere SKILL.md efficienti (diariodiunanalista.it) |
| [graphrag-cost](graphrag-cost/) | Estimate tokens, TextUnits, LLM calls and USD cost of a Microsoft GraphRAG index from the `input/` folder before paying for it. Reads files only: it never runs the index and needs no API key. | GraphRAG in Python (diariodiunanalista.it) |
| [local-llm-bench](local-llm-bench/) | Benchmark an OpenAI-compatible local LLM endpoint under concurrency levels: tokens per second, TTFT over SSE, peak VRAM via nvidia-smi, CSV/JSON output. | Ollama vs llama.cpp vs vLLM: il confronto misurato (diariodiunanalista.it) |

## Skill: skill-authoring

A Claude Code skill (not a CLI) for writing a `SKILL.md`: a description that routes, a short numbered body, the detail in `references/checklist.md`. It is the skill of arm C of the benchmark in the article, published as it is; license MIT, same author as the rest of the repository.

| Folder | What it does | Install |
|---|---|---|
| [skills/skill-authoring](skills/skill-authoring/) | Skill for Claude Code on writing one `SKILL.md`: description with what and when, body under 150 lines, checklist in `references/`. | `npx skills add andrea-dagostino/diario-di-un-analista-tools -a claude-code -y` |

## Quick start: skill-authoring

```bash
npx skills add "andrea-dagostino/diario-di-un-analista-tools@c2f8770a046955878f5defce2f9691de6ef14d36" -a claude-code -y
```

It installs into the project you run it from: `./.claude/skills/skill-authoring/` (`SKILL.md` and `references/checklist.md`) plus a `skills-lock.json`. Without `-y` the CLI asks one question, `Installation scope` (Project or Global); `-y` takes Project. Add `-g` to install for the user (`~/.claude/skills/`) instead. The skill answers to `/skill-authoring` in Claude Code. Drop the `@…` to install from `main`; the CLI accepts a full commit SHA in place of the branch. The same folder audited by `skill-audit`: 100/100.

## Quick start: graphrag-cost

```bash
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@71605fd2ccf51ce2326a89ccd4378aba84bf9ce6#subdirectory=graphrag-cost" \
  graphrag-cost --input-dir path/to/graphrag/input
```

It reads the text files in `input/`, counts tokens with the GraphRAG tokenizer (`o200k_base`),
simulates the `1200/100` chunking and prints TextUnits, expected LLM calls and a USD cost
interval. It never runs the index and needs no API key. Pass `--reports-low/--reports-high`
with the number of community reports you actually expect.

## Quick start: private-synthetic-data

```bash
ollama pull qwen3.5:9b
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools#subdirectory=private-synthetic-data" private-synthetic-data
```

## Quick start: skill-audit

```bash
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@b5149a7e5cb62fe526bdc7fe5924a6747437b33d#subdirectory=skill-audit" \
  skill-audit check path/to/my-skill
```

## Quick start: prompt-injection-probe

```bash
curl -LO https://andrea-dagostino.github.io/diario-di-un-analista/prompt-injection-agenti-llm/docs.json
ollama pull qwen3.5:9b
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@7829c373826f204fae1a98c2533d2c980a763c90#subdirectory=prompt-injection-probe" \
  prompt-injection-probe --target ollama --model qwen3.5:9b --runs 5 \
  --layers none --layers system --layers filter --layers output --layers all \
  --docs docs.json --out results.csv
```

## Quick start: local-llm-bench

```bash
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@8c497c9cc550347885a447f2fc6dfeab0e025885#subdirectory=local-llm-bench" \
  local-llm-bench --base-url http://127.0.0.1:11434/v1 --model qwen25-7b-q4km \
  --concurrency 1,4,8,32 --requests 1 --repeats 3 --max-tokens 64 \
  --out results.csv --json-out results.json
```

## License

MIT, see [LICENSE](LICENSE).
