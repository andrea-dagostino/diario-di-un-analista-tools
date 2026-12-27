# private-synthetic-data

An MCP server that turns a handful of **private** labeled examples (support tickets, emails, customer notes) into a
larger labeled synthetic dataset, using a model that runs on your machine through Ollama.

Your coding agent (Claude Code, Cursor, Pi) orchestrates the job by passing file paths. The server reads the seeds,
generates with a local model, checks every example and writes a CSV. The agent only ever receives aggregate numbers:
counts per label, rejection reasons and how much the synthetic text overlaps the seeds. Seed text never enters a tool
result, so it never reaches a cloud model.

The local model writes worse text than a frontier model. The reason to use this server is not quality: it is that the
seeds never leave the machine.

## Install

```bash
ollama pull qwen3.5:9b
mkdir -p ~/private-synth
claude mcp add --env PRIVATE_SYNTH_ROOT="$HOME/private-synth" \
  --transport stdio private-synthetic-data -- \
  uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@ce528ed13f09abae3b07d7a4068f983a00491f8c#subdirectory=private-synthetic-data" private-synthetic-data
```

Copy the command as it is. Without `--env PRIVATE_SYNTH_ROOT` the server falls back to `CLAUDE_PROJECT_DIR`, the project folder the agent reads anyway; keep the folder with the private examples outside the project. The order matters: `--transport stdio` goes between `--env` and the server name, because if the name follows `--env` directly the CLI reads it as another `KEY=value` pair and rejects the command. Tested with Claude Code 2.1.355: `claude mcp get private-synthetic-data` answers `Connected` and lists `PRIVATE_SYNTH_ROOT` under environment variables.

In an `mcp.json` file (Cursor, Pi) the path must be written in full: `~` is not expanded there.

## Tools

| Tool | What it does | Returns |
|---|---|---|
| `describe_seeds` | Reads a CSV or JSONL of seeds | rows, examples per label, length, rows with personal data patterns |
| `generate_synthetic` | Generates `per_label` examples per label with the local model, using a few seeds of the same label as style references, and writes `text,label` CSV | kept and rejected counts, rejection reasons, 4-gram overlap with seeds, local tokens, seconds |
| `audit_synthetic` | Checks any synthetic file against the seeds | balance, near duplicates, personal data, seed names or codes, 8-word copies, overlap |

Every generated example is rejected if it:

- contains an email, phone number, IBAN, card number or URL;
- contains a name or code that appears in exactly one seed (likely a customer or an order ID);
- repeats 8 consecutive words of a seed, or shares more than `max_seed_overlap` (default 0.5) of its word 4-grams with the seeds;
- is a near duplicate of an example already kept;
- is too short, too long or not valid text.

## Safety limits

- Reads and writes only inside one folder: `PRIVATE_SYNTH_ROOT`, else `CLAUDE_PROJECT_DIR`, else the working directory.
- Refuses files that look like secrets (`.env`, keys, credentials).
- Refuses an Ollama host that is not this computer and Ollama cloud models, unless `PRIVATE_SYNTH_ALLOW_REMOTE=1`.
- Never overwrites an output file unless asked.

## Configuration

| Variable | Default |
|---|---|
| `PRIVATE_SYNTH_MODEL` | `qwen3.5:9b` |
| `PRIVATE_SYNTH_NUM_CTX` | `8192` |
| `PRIVATE_SYNTH_ROOT` | project folder |
| `PRIVATE_SYNTH_LOG` | unset (JSON lines with timing and token counts, never text) |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` |

## Limits

The pattern checks catch common personal data, not all of it: a street name, a postal address without a recognisable
pattern, a rare lowercase name, or a rare product mentioned in several seeds will pass. Review a sample of the CSV
yourself before sharing it. Synthetic examples help most when you have very
few real examples per label; with hundreds of real examples per label, expect little gain.

## Full guide and newsletter (Italian)

The full guide, with the measurement of how much the synthetic examples help a classifier, is on the blog: [Guida completa e newsletter](https://www.diariodiunanalista.it/posts/generazione-dati-sintetici-ollama/?ref=github-tools).

If you use this server on your own data, please [open an issue](https://github.com/andrea-dagostino/diario-di-un-analista-tools/issues) to share your use case or report a problem.

## Development

```bash
uv sync
uv run pytest
```

Tests use a fake Ollama server and run on CPU in a few seconds.
