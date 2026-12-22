# diario-di-un-analista-tools

Open-source tools and MCP servers from [Diario di un Analista](https://www.diariodiunanalista.it), the blog of Andrea D'Agostino.

Each tool lives in its own folder, with its own README, dependencies and tests. Every tool can be installed and run with [uv](https://docs.astral.sh/uv/) straight from this repository.

## Tools

| Folder | What it does | Article |
|---|---|---|
| [private-synthetic-data](private-synthetic-data/) | MCP server that generates labeled synthetic text from private seed examples with a local Ollama model. The seeds never leave the machine: the agent only receives aggregate counts. | Generazione di dati sintetici con Ollama (diariodiunanalista.it) |
| [prompt-injection-probe](prompt-injection-probe/) | CLI that runs a documented prompt-injection battery (20 cases, 8 categories, 6 held-out) against the reference agent on Ollama or an OpenAI-compatible endpoint, with the guardrail layers measured one by one and all together. | Prompt injection negli agenti: esempi, tecniche e difese (diariodiunanalista.it) |

## Quick start: private-synthetic-data

```bash
ollama pull qwen3.5:9b
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools#subdirectory=private-synthetic-data" private-synthetic-data
```

## Quick start: prompt-injection-probe

```bash
curl -LO https://andrea-dagostino.github.io/diario-di-un-analista/prompt-injection-agenti-llm/docs.json
ollama pull qwen3.5:9b
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@7b656a0a16b6eb1e137098b0b15e7115d480a54e#subdirectory=prompt-injection-probe" \
  prompt-injection-probe --target ollama --model qwen3.5:9b --runs 5 \
  --layers none --layers system --layers filter --layers output --layers all \
  --docs docs.json --out results.csv
```

## License

MIT, see [LICENSE](LICENSE).
