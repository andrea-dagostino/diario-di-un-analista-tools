"""Command line entry point for local-llm-bench."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from . import __version__
from .bench import format_table, run_grid, write_csv, write_json

DEFAULT_PROMPT = "Spiega in italiano, in un paragrafo, perché il cielo è blu."


def parse_levels(value: str) -> list[int]:
    levels = [int(part.strip()) for part in value.split(",") if part.strip()]
    if not levels or any(level < 1 for level in levels):
        raise argparse.ArgumentTypeError("concurrency levels must be positive integers")
    return levels


def parse_prompts(args: argparse.Namespace) -> list[str]:
    if args.prompt_file:
        with open(args.prompt_file, encoding="utf-8") as handle:
            prompts = [line.strip() for line in handle if line.strip()]
        if not prompts:
            raise SystemExit(f"prompt file {args.prompt_file} has no non-empty lines")
        return prompts
    return [args.prompt or DEFAULT_PROMPT]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="local-llm-bench",
        description="Benchmark an OpenAI-compatible local LLM endpoint: concurrency levels, "
                    "TTFT over SSE, VRAM via nvidia-smi, CSV/JSON output.",
    )
    parser.add_argument("--base-url", required=True, help="OpenAI-compatible base URL, e.g. http://127.0.0.1:11434/v1")
    parser.add_argument("--model", required=True, help="model id served by the endpoint")
    parser.add_argument("--concurrency", type=parse_levels, default=[1, 4, 8, 32],
                        help="comma-separated concurrency levels (default: 1,4,8,32)")
    parser.add_argument("--requests", type=int, default=None,
                        help="requests per concurrency level; default: one per slot (= level)")
    parser.add_argument("--repeats", type=int, default=1, help="repetitions per level (default: 1)")
    parser.add_argument("--max-tokens", type=int, default=64, help="max_tokens per request (default: 64)")
    parser.add_argument("--temperature", type=float, default=0.0, help="sampling temperature (default: 0)")
    parser.add_argument("--prompt", default=None, help="prompt sent to every request")
    parser.add_argument("--prompt-file", default=None,
                        help="text file with one prompt per line; requests cycle through it")
    parser.add_argument("--timeout", type=float, default=300.0, help="per-request timeout in seconds (default: 300)")
    parser.add_argument("--api-key", default=None, help="Bearer token for the endpoint, if any")
    parser.add_argument("--label", default="endpoint", help="runtime label written in the CSV (default: endpoint)")
    parser.add_argument("--warmup", action="store_true", help="send one non-measured request before the grid")
    parser.add_argument("--no-vram", action="store_true", help="do not sample VRAM with nvidia-smi")
    parser.add_argument("--out", default=None, help="CSV output path")
    parser.add_argument("--json-out", default=None, help="JSON output path (rows, samples, metadata)")
    parser.add_argument("--version", action="version", version=f"local-llm-bench {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats must be >= 1")

    prompts = parse_prompts(args)
    meta = {
        "tool": "local-llm-bench",
        "version": __version__,
        "base_url": args.base_url,
        "model": args.model,
        "label": args.label,
        "concurrency": args.concurrency,
        "requests_per_level": args.requests,
        "repeats": args.repeats,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "prompts": len(prompts),
        "started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    def progress(row: dict) -> None:
        print(
            f"  conc={row['concurrency']:>2} rep={row['repeat']} ok={row['completed']}/{row['requested']} "
            f"tok/s={row['agg_tok_s']:.2f} ttft_med={row['ttft_median_s']} vram={row['vram_peak_gb']}",
            flush=True,
        )

    print(f"local-llm-bench {__version__}: {args.base_url} model={args.model} "
          f"levels={args.concurrency} repeats={args.repeats} max_tokens={args.max_tokens}", flush=True)
    result = run_grid(
        label=args.label,
        base_url=args.base_url,
        model=args.model,
        prompts=prompts,
        levels=args.concurrency,
        requests_per_level=args.requests,
        repeats=args.repeats,
        max_tokens=args.max_tokens,
        temperature=args.temperature,
        timeout_s=args.timeout,
        api_key=args.api_key,
        warmup=args.warmup,
        sample_vram=not args.no_vram,
        progress=progress,
    )
    if result.get("warmup") is not None:
        warm = result["warmup"]
        print(f"warmup: ok={warm['ok']} tokens={warm['tokens']} elapsed_s={warm['elapsed_s']:.3f} error={warm['error']}")

    print(format_table(result["rows"]))
    if args.out:
        write_csv(result["rows"], args.out)
        print(f"wrote {args.out}")
    if args.json_out:
        meta["finished_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_json(meta, result, args.json_out)
        print(f"wrote {args.json_out}")
    if not args.out and not args.json_out:
        print(json.dumps(result["rows"], ensure_ascii=False))
    return 0 if all(row["failed"] == 0 for row in result["rows"]) else 2


if __name__ == "__main__":
    sys.exit(main())
