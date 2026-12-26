"""Command line entry point: graphrag-cost --input-dir <dir>."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from graphrag_cost import __version__
from graphrag_cost.estimate import EstimateConfig, estimate, read_documents


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="graphrag-cost",
        description=(
            "Stima token, TextUnit, chiamate LLM e costo in USD di un indice Microsoft GraphRAG "
            "prima di pagarlo. Legge la cartella input/ e non lancia l'indice."
        ),
    )
    parser.add_argument("--input-dir", "-i", type=Path, default=Path("input"),
                        help="cartella con i documenti (default: ./input)")
    parser.add_argument("--pattern", default="*.txt", help="glob dei documenti (default: *.txt)")
    parser.add_argument("--chunk-size", type=int, default=1200)
    parser.add_argument("--chunk-overlap", type=int, default=100)
    parser.add_argument("--encoding", default="o200k_base")
    parser.add_argument("--gleanings", type=int, default=1, help="max_gleanings di extract_graph (default: 1)")
    parser.add_argument("--summarize-per-doc", type=float, default=3.9,
                        help="chiamate summarize_descriptions per documento (default: 3.9, misurate)")
    parser.add_argument("--embedding-factor", type=float, default=6.836,
                        help="token di embedding per token nei TextUnit (default: 6.836, misurato)")
    parser.add_argument("--reports-low", type=int, default=None, help="numero minimo di community report")
    parser.add_argument("--reports-high", type=int, default=None, help="numero massimo di community report")
    parser.add_argument("--price-prompt-per-m", type=float, default=0.02, help="USD per 1M token in ingresso")
    parser.add_argument("--price-completion-per-m", type=float, default=0.10, help="USD per 1M token in uscita")
    parser.add_argument("--price-embedding-per-m", type=float, default=0.01, help="USD per 1M token di embedding")
    parser.add_argument("--concurrency", type=int, default=8, help="concurrent_requests di GraphRAG")
    parser.add_argument("--seconds-per-call", type=float, default=3.6, help="durata media di una chiamata LLM")
    parser.add_argument("--json", action="store_true", help="stampa il risultato in JSON")
    parser.add_argument("--version", action="version", version=f"graphrag-cost {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        documents = read_documents(args.input_dir, args.pattern)
    except FileNotFoundError as err:
        print(f"errore: {err}", file=sys.stderr)
        return 2
    except UnicodeDecodeError as err:
        print(f"errore: un documento non e' UTF-8 ({err.reason}); converti l'input in UTF-8", file=sys.stderr)
        return 2

    config = EstimateConfig(
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        encoding=args.encoding,
        gleanings=args.gleanings,
        summarize_per_doc=args.summarize_per_doc,
        embedding_factor=args.embedding_factor,
        reports_low=args.reports_low,
        reports_high=args.reports_high,
        price_prompt_per_m=args.price_prompt_per_m,
        price_completion_per_m=args.price_completion_per_m,
        price_embedding_per_m=args.price_embedding_per_m,
        seconds_per_call=args.seconds_per_call,
        concurrency=args.concurrency,
    )
    try:
        result = estimate(documents, config)
    except ValueError as err:
        print(f"errore: {err}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    low, high = result["low"], result["high"]
    print(f"documenti            {result['documents']}")
    print(f"caratteri            {result['chars']:,}".replace(",", "."))
    print(f"token ({config.encoding})    {result['tokens']:,}".replace(",", ".")
          + f"  ({result['chars_per_token']} caratteri/token)")
    print(f"TextUnit ({config.chunk_size}/{config.chunk_overlap})  {result['text_units']:,}".replace(",", ".")
          + f"  ({result['tokens_in_units']:,} token)".replace(",", "."))
    print(f"chiamate extract     {result['extract_calls']:,}".replace(",", ".")
          + f"  ({1 + config.gleanings} per TextUnit, gleanings={config.gleanings})")
    print(f"token extract        {result['extract_prompt_tokens']:,} in / {result['extract_completion_tokens']:,} out".replace(",", "."))
    print(f"chiamate summarize   {result['summarize_calls']:,}".replace(",", ".")
          + f"  ({config.summarize_per_doc} per documento)")
    print(f"token embedding      {result['embedding_tokens']:,} (stima x{config.embedding_factor} dei TextUnit)".replace(",", "."))
    print()
    print(f"scenario             report   chiamate   token in      token out      costo USD   ~minuti")
    print(f"minimo               {low['reports']:6d}   {low['llm_calls']:8d}   {low['prompt_tokens']:11,d}   "
          f"{low['completion_tokens']:11,d}   {low['cost_usd']:9.3f}   {low['wall_minutes']:6.1f}".replace(",", "."))
    print(f"massimo              {high['reports']:6d}   {high['llm_calls']:8d}   {high['prompt_tokens']:11,d}   "
          f"{high['completion_tokens']:11,d}   {high['cost_usd']:9.3f}   {high['wall_minutes']:6.1f}".replace(",", "."))
    print()
    print(f"prezzi: {config.price_prompt_per_m} / {config.price_completion_per_m} USD per 1M token "
          f"(in/out), {config.price_embedding_per_m} USD per 1M di embedding")
    print("nota: i token per chiamata (template, completion, report) sono assunzioni misurate su")
    print("GraphRAG 3.3.0; i community report sono la voce incerta (intervallo).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
