# local-llm-bench

Misura un endpoint **OpenAI-compatible** (Ollama `:11434`, `llama-server`, `vllm serve` `:8000`)
sotto più livelli di concorrenza: token al secondo, **TTFT** (tempo alla prima risposta, letto dal
flusso SSE), **VRAM** di picco (`nvidia-smi`), richieste completate/fallite. Scrive CSV e JSON e
stampa la tabella. Solo libreria standard di Python: nessuna dipendenza, nessuna chiave richiesta
se l'endpoint è locale.

## Cosa misura

| Voce | Come |
|---|---|
| `ttft_median_s`, `ttft_max_s` | tempo dalla partenza della richiesta al primo delta di contenuto nel flusso SSE |
| `agg_tok_s` | token totali generati nel livello / tempo totale del livello |
| `per_req_tok_s_median` | mediana, tra le richieste, di token / tempo della singola richiesta |
| `total_tokens` | `usage.completion_tokens` del server se presente, altrimenti numero di delta di contenuto |
| `vram_peak_gb` | picco di `nvidia-smi --query-gpu=memory.used` campionato ogni 0,25 s; `n/a` senza GPU o con `--no-vram` |
| `completed` / `failed` | richieste andate a buon fine / fallite, con `error_sample` |

Semantica dei livelli: a ogni livello di concorrenza `C` partono `--requests` richieste con al
massimo `C` in volo (default: una richiesta per slot, cioè `--requests` = `C`). `--repeats N` ripete
l'intera griglia N volte (colonna `repeat`). `--warmup` manda una richiesta non misurata prima della
griglia. `--prompt-file` passa una domanda per riga (le richieste ciclano sulle domande).

## Installazione e uso

Pinnato al commit di rilascio (`a9f13c65baeee7064606e3141b36e735509ec5e0`):

```bash
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@a9f13c65baeee7064606e3141b36e735509ec5e0#subdirectory=local-llm-bench" \
  local-llm-bench --base-url http://127.0.0.1:11434/v1 --model qwen25-7b-q4km \
  --concurrency 1,4,8,32 --repeats 3 --max-tokens 64 \
  --out results.csv --json-out results.json
```

Esempio con un file di domande e 3 ripetizioni per livello:

```bash
local-llm-bench --base-url http://127.0.0.1:8000/v1 --model qwen25-7b \
  --concurrency 1,4,8,32 --requests 12 --repeats 1 --max-tokens 64 \
  --prompt-file domande.txt --warmup --out vllm.csv --json-out vllm.json
```

Opzioni principali: `--label` (nome del runtime nella colonna `runtime`, default `endpoint`),
`--max-tokens` (64), `--temperature` (0), `--timeout` (300 s), `--api-key`, `--no-vram`.
Codice d'uscita 0 se nessuna richiesta è fallita, 2 se almeno una è fallita (il CSV viene scritto
comunque).

## Output

CSV con colonne: `runtime, repeat, concurrency, requested, completed, failed, elapsed_s,
total_tokens, agg_tok_s, per_req_tok_s_median, ttft_median_s, ttft_max_s, vram_peak_gb,
error_sample`. JSON con `meta` (parametri e orari UTC), `rows`, `warmup` e `samples` (ogni richiesta
con ttft, durata e token).

## Limiti

- Misura **velocità e memoria**, non la qualità delle risposte.
- Token = `usage.completion_tokens` se il server lo manda nello stream (Ollama, vLLM, llama.cpp con
  `stream_options.include_usage`), altrimenti numero di delta SSE: con server che accorpano più
  token in un delta il conteggio di ripiego sottostima.
- La VRAM è il massimo di tutta la GPU via `nvidia-smi`: su GPU condivise da altri processi il
  picco include il loro consumo. Con più GPU visibili `vram_peak_gb` è il **massimo per GPU**, non
  la somma: per misurare una macchina a una GPU usare `CUDA_VISIBLE_DEVICES=0`.
- Solo endpoint OpenAI-compatible in streaming; funzioni native dei runtime non coperte.

## Test

```bash
PYTHONPATH=local-llm-bench/src uv run --no-project --with pytest pytest local-llm-bench/tests -q
```

Licenza MIT, 2026 Andrea D'Agostino.
