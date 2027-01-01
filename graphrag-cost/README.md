# graphrag-cost

Stima **token, TextUnit, chiamate LLM e costo in USD** di un indice
[Microsoft GraphRAG](https://microsoft.github.io/graphrag/) (3.x) **prima di pagarlo**.
Legge la cartella `input/`, conta i token con lo stesso tokenizer di GraphRAG
(`o200k_base`), simula il chunking (`1200/100` di default) e moltiplica per le chiamate
attese; i community report sono la voce incerta e restituiscono un **intervallo**.

**Non esegue l'indice** e non fa chiamate a nessun modello né a API: nessuna chiave.
Al primo avvio scarica il vocabolario `o200k_base` di tiktoken (serve la rete una volta
sola), poi lavora offline. Il numero che stampa è una stima, con le assunzioni dichiarate
in fondo all'output. **I default sono calibrati sulla run di 372 annunci descritta in
"Esempio": non sono validati su un secondo corpus.**

## Cosa misura e cosa assume

| Voce | Origine |
|---|---|
| caratteri, token `o200k_base`, TextUnit | **misurati** sul tuo `input/` (chunking `TokenChunker` di graphrag: finestre di `chunk_size` token, passo `chunk_size - overlap`) |
| chiamate `extract_graph` | 2 per TextUnit con `max_gleanings: 1` (prima passata + gleaning) |
| token delle chiamate `extract_graph` | template 1850 token + token del chunk (+ risposta precedente per il gleaning); completion 1118 token per chiamata |
| `summarize_descriptions` | 3,9 chiamate per documento (una per entità/relazione con più descrizioni), 903 token in / 541 out per chiamata |
| community report | 1 chiamata per comunità, 2522 token in / 592 out per chiamata; **numero di comunità ignoto** → intervallo `0,8–4,5 × documenti` (editable con `--reports-low/--reports-high`) |
| embedding | 6,836 × token dei TextUnit (misurato: 1.978.073 / 289.351; `--embedding-factor`) |
| prezzi | 0,02 / 0,10 USD per 1M token (in/out) e 0,01 per 1M di embedding, default di `deepseek/deepseek-v4.1-flash-1214` + `baai/bge-m3` su OpenRouter |
| durata | **non stimata** (rimossa in 0.2.0: chiamate/concorrenza × 3,6 s dava 19,4–29,7 min sul corpus di 372 annunci contro 41,2 min misurati; fasi seriali e durata per chiamata non stanno in una formula) |

Le cifre per chiamata vengono da run misurate su GraphRAG 3.3.0 (uno smoke su 3 annunci e
la run su 372 annunci di lavoro, 1.561 comunità, 0,441 USD): se cambi prompt, modello o
`max_gleanings` sono un punto di partenza, non un risultato. Prezzi si cambiano da riga
di comando.

## Installazione e uso

Pinnato al commit di rilascio (`71605fd`):

```bash
uvx --from "git+https://github.com/andrea-dagostino/diario-di-un-analista-tools@71605fd2ccf51ce2326a89ccd4378aba84bf9ce6#subdirectory=graphrag-cost" \
  graphrag-cost --input-dir path/to/graphrag/input
```

Il README del repository riporta il commit corrente. Sempre `uv`, mai `pip`. Al primo
avvio scarica il vocabolario `o200k_base` di tiktoken (serve la rete una volta sola).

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
chiamate summarize   8  (3.9 per documento)
token embedding      14.875 (stima x6.836 dei TextUnit)

scenario             report   chiamate   token in      token out      costo USD
minimo                    2         18        31.074        12.220       0.002
massimo                   9         25        48.728        16.364       0.003

prezzi: 0.02 / 0.1 USD per 1M token (in/out), 0.01 USD per 1M di embedding
nota: i token per chiamata (template, completion, report) sono assunzioni misurate su
GraphRAG 3.3.0; i community report sono la voce incerta (intervallo).
```

Sul corpus di 372 annunci dell'articolo (1.553.291 caratteri) la stessa riga dà:

```bash
$ graphrag-cost --input-dir input
documenti            372
caratteri            1.553.291
token (o200k_base)    284.851  (5.45 caratteri/token)
TextUnit (1200/100)  417  (289.351 token)
chiamate extract     834  (2 per TextUnit, gleanings=1)
token extract        2.587.808 in / 932.412 out
chiamate summarize   1.451  (3.9 per documento)
token embedding      1.978.003 (stima x6.836 dei TextUnit)

scenario             report   chiamate   token in      token out      costo USD
minimo                  298       2585     4.649.617     1.893.819       0.302
massimo                1674       3961     8.119.889     2.708.411       0.453

prezzi: 0.02 / 0.1 USD per 1M token (in/out), 0.01 USD per 1M di embedding
nota: i token per chiamata (template, completion, report) sono assunzioni misurate su
GraphRAG 3.3.0; i community report sono la voce incerta (intervallo).
```

Cosa è successo davvero su quel corpus: l'indice è costato **0,441 USD** (1.561 comunità,
1.978.073 token di embedding = 6,836 × i TextUnit). L'intervallo **pre-indice** di default
(0,302–0,453 USD) contiene il consuntivo, ma è la calibrazione su questa stessa run, non
una validazione fuori campione. Con `--reports-low 1561 --reports-high 1561` — **a
posteriori, con il numero di report misurato dopo l'indice** — la stima è 0,4406 USD
(−0,1%): quel numero di comunità prima di pagare non esiste, e Leiden non lo prevede.
Dagli il tuo appena l'indice è finito (`community_reports.parquet`, numero di righe).

JSON per uno script: `--json`. Opzioni: `--chunk-size`, `--chunk-overlap`, `--encoding`,
`--gleanings`, `--summarize-per-doc`, `--embedding-factor`, `--reports-low`,
`--reports-high`, `--price-prompt-per-m`, `--price-completion-per-m`,
`--price-embedding-per-m`.

## Problemi comuni

- **`errore: nessun file *.txt in …`** — `--input-dir` punta alla cartella sbagliata o
  i documenti hanno un'altra estensione (`--pattern "*.md"`).
- **`errore: un documento non e' UTF-8 …`** — un file dell'input non è UTF-8: convertilo.
- **`errore: chunk_size deve essere positivo`** / **`chunk_overlap deve stare tra 0 e
  chunk_size-1`** — valori di `--chunk-size`/`--chunk-overlap` non validi per GraphRAG.
- **Primo avvio senza rete** — tiktoken non scarica `o200k_base`: rifai il primo avvio
  con la rete, oppure `--encoding cl100k_base` se è già in cache.
- **Stima lontana dal conto vero** — guarda prima quanti community report ha prodotto
  davvero l'indice (`community_reports.parquet`): passa il numero con `--reports-low`
  e `--reports-high` uguali. Poi controlla i prezzi con `--price-*-per-m`.
- **`--gleanings 0`** dimezza le chiamate `extract_graph` (metà del costo di estrazione)
  ma riduce le entità estratte: è una scelta di qualità, non solo di prezzo.

## Limiti

- Non conta i token delle query (basic, global, local): l'estrazione, le descrizioni e i
  community report sono le voci che pesano in un indice.
- Non stima i minuti: la formula chiamate/concorrenza × 3,6 s dava 19,4–29,7 min sul
  corpus di 372 annunci contro 41,2 min misurati (le fasi di GraphRAG sono in parte
  seriali e il tempo per chiamata dipende dal prompt). Il numero è stato tolto
  dall'output in 0.2.0 invece di ricalibrarlo su una sola run.
- Il numero di comunità dipende dal grafo (Leiden): nessuna formula lo azzecca. L'intervallo
  `0,8–4,5 × documenti` viene dalla run su 372 annunci (1.561 comunità, 4,2 per documento);
  con `--reports-low/--reports-high` metti i tuoi.
- **I default sono calibrati su quella run e non sono validati su un secondo corpus**: che
  l'intervallo 0,302–0,453 contenga i 0,441 misurati è una verifica in-sample, non una
  previsione fuori campione.
- `--gleanings 0` e `--summarize-per-doc` cambiano due voci che dipendono dallo stile dei
  documenti: i default sono il punto di partenza misurato, non una legge.
- I token per chiamata valgono per i prompt di default di GraphRAG 3.3.0 con
  `deepseek/deepseek-v4.1-flash-1214` e reasoning spento.

## Test

```bash
uv run pytest -q
```

## Licenza

MIT — vedi `LICENSE`.
