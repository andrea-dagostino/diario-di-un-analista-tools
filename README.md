# diario-di-un-analista-tools

Open-source tools and MCP servers from [Diario di un Analista](https://www.diariodiunanalista.it), the blog of Andrea D'Agostino.

Each tool lives in its own folder, with its own README, dependencies and tests. Every tool can be installed and run with [uv](https://docs.astral.sh/uv/) straight from this repository.

## Tools

| Folder | What it does | Article |
|---|---|---|
| [private-synthetic-data](private-synthetic-data/) | MCP server that generates labeled synthetic text from private seed examples with a local Ollama model. The seeds never leave the machine: the agent only receives aggregate counts. | Generazione di dati sintetici con Ollama (diariodiunanalista.it) |

## Quick start: private-synthetic-data

```bash
ollama pull qwen3.5:9b
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools#subdirectory=private-synthetic-data" private-synthetic-data
```

## License

MIT, see [LICENSE](LICENSE).
