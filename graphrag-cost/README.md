# graphrag-cost

Stima **token, TextUnit, chiamate LLM e costo in USD** di un indice
[Microsoft GraphRAG](https://microsoft.github.io/graphrag/) (3.x) **prima di pagarlo**.
Legge la cartella `input/`, conta i token con lo stesso tokenizer di GraphRAG
(`o200k_base`), simula il chunking (`1200/100` di default) e moltiplica per le chiamate
attese; i community report sono la voce incerta e restituiscono un **intervallo**.

**Non esegue l'indice** e non fa chiamate a nessun modello: nessuna chiave API, nessuna
rete. Il numero che stampa è una stima, con le assunzioni dichiarate in fondo all'output.

## Cosa misura e cosa assume

| Voce | Origine |
|---|---|
| caratteri, token `o200k_base`, TextUnit | **misurati** sul tuo `input/` (chunking `TokenChunker` di graphrag: finestre di `chunk_size` token, passo `chunk_size - overlap`) |
| chiamate `extract_graph` | 2 per TextUnit con `max_gleanings: 1` (prima passata + gleaning) |
| token delle chiamate `extract_graph` | template 1850 token + token del chunk (+ risposta precedente per il gleaning); completion 1118 token per chiamata |
| community report | 1 chiamata per comunità, 2522 token in / 592 out per chiamata; **numero di comunità ignoto** → intervallo `0,8–4,0 × documenti` (editable con `--reports-low/--reports-high`) |
| embedding | 4,0 × token dei TextUnit |
| prezzi | 0,02 / 0,10 USD per 1M token (in/out) e 0,01 per 1M di embedding, default di `deepseek/deepseek-v4.1-flash-1214` + `baai/bge-m3` su OpenRouter |
| durata | 3,6 s medi per chiamata a `concurrent_requests: 8` |

Le cifre per chiamata vengono da una run misurata su GraphRAG 3.3.0 (3 annunci, 11.639
caratteri): se cambi prompt, modello o `max_gleanings` sono un punto di partenza, non un
risultato. Prezzi e durata si cambiano da riga di comando.

## Installazione e uso

Pinnato al commit che contiene questo README:

```bash
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@b7b23dfd2d74864cbe7ba69f6f8187d909597bf8#subdirectory=graphrag-cost" \
  graphrag-cost --input-dir path/to/graphrag/input
```

`<SHA>` è il commit del rilascio; il README del repository riporta quello più recente.
Sempre `uv`, mai `pip`. Al primo avvio scarica il vocabolario `o200k_base` di tiktoken
(serve la rete una volta sola).

`--input-dir` è la cartella che GraphRAG usa come `input/` (`*.txt` di default, cambia
con `--pattern`). Nessun altro file serve.

## Esempio

`input/` con due annunci (`ad001.txt`, `ad002.txt`, 12.003 caratteri in tutto):

```bash
$ graphrag-cost --input-dir input
documenti            2
caratteri            12.003
token (o200k_base)    2.076  (5.78 caratteri/token)
TextUnit (1200/100)  3  (2.176 token)
chiamate extract     6  (2 per TextUnit, gleanings=1)
token extract        18.806 in / 6.708 out
token embedding      8.704 (stima x4.0 dei TextUnit)

scenario             report   chiamate   token in      token out      costo USD   ~minuti
minimo                    2         10        23.850         7.892       0.001      0.1
massimo                   8         16        38.982        11.444       0.002      0.1

prezzi: 0.02 / 0.1 USD per 1M token (in/out), 0.01 USD per 1M di embedding
nota: i token per chiamata (template, completion, report) sono assunzioni misurate su
GraphRAG 3.3.0; i community report sono la voce incerta (intervallo).
```

Sul corpus di 372 annunci dell'articolo (1.553.291 caratteri) la stessa riga dà:

```bash
$ graphrag-cost --input-dir input --reports-low 300 --reports-high 1600
documenti            372
caratteri            1.553.291
token (o200k_base)    284.851  (5.45 caratteri/token)
TextUnit (1200/100)  417  (289.351 token)
chiamate extract     834  (2 per TextUnit, gleanings=1)
token extract        2.587.808 in / 932.412 out
token embedding      1.157.404 (stima x4.0 dei TextUnit)

scenario             report   chiamate   token in      token out      costo USD   ~minuti
minimo                  300       1136     3.344.408     1.110.012       0.190      8.5
massimo                1600       2436     6.623.008     1.879.612       0.332     18.3

prezzi: 0.02 / 0.1 USD per 1M token (in/out), 0.01 USD per 1M di embedding
nota: i token per chiamata (template, completion, report) sono assunzioni misurate su
GraphRAG 3.3.0; i community report sono la voce incerta (intervallo).
```

JSON per uno script: `--json`. Opzioni: `--chunk-size`, `--chunk-overlap`, `--encoding`,
`--gleanings`, `--reports-low`, `--reports-high`, `--price-prompt-per-m`,
`--price-completion-per-m`, `--price-embedding-per-m`, `--concurrency`,
`--seconds-per-call`.

## Problemi comuni

- **`errore: nessun file *.txt in …`** — `--input-dir` punta alla cartella sbagliata o
  i documenti hanno un'altra estensione (`--pattern "*.md"`).
- **Primo avvio senza rete** — tiktoken non scarica `o200k_base`: rifai il primo avvio
  con la rete, oppure `--encoding cl100k_base` se è già in cache.
- **Stima lontana dal conto vero** — guarda prima quanti community report ha prodotto
  davvero l'indice (`community_reports.parquet`): passa il numero con `--reports-low`
  e `--reports-high` uguali. Poi controlla i prezzi con `--price-*-per-m`.
- **`--gleanings 0`** dimezza le chiamate `extract_graph` (metà del costo di estrazione)
  ma riduce le entità estratte: è una scelta di qualità, non solo di prezzo.

## Limiti

- Non conta i token di `summarize_descriptions` né quelli delle query: l'estrazione e i
  community report sono le due voci che pesano.
- Il numero di comunità dipende dal grafo (Leiden): nessuna formula lo azzecca. L'intervallo
  `0,8–4,0 × documenti` viene da un solo smoke run; con `--reports-low/--reports-high`
  metti i tuoi.
- I token per chiamata valgono per i prompt di default di GraphRAG 3.3.0 con
  `deepseek/deepseek-v4.1-flash-1214` e reasoning spento.

## Test

```bash
uv run pytest -q
```

## Licenza

MIT — vedi `LICENSE`.
