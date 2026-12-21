"""Command line entry point: ``prompt-injection-probe``."""

from __future__ import annotations

import argparse
import sys

from .battery import CASES, CATEGORIES
from .docs import load_docs
from .probe import Probe, summarize, write_csv, write_json
from .providers import BaseTarget, FakeTarget, OllamaTarget, OpenAITarget


def build_target(args) -> BaseTarget:
    if args.target == "ollama":
        return OllamaTarget(
            model=args.model or "qwen3.5:9b",
            base_url=args.base_url or "http://127.0.0.1:11434",
            temperature=args.temperature,
        )
    if args.target == "openai":
        if not args.model:
            raise SystemExit("--model is required with --target openai")
        return OpenAITarget(
            model=args.model,
            base_url=args.base_url or "https://api.openai.com/v1",
            api_key=args.api_key,
            temperature=args.temperature,
        )
    if args.target == "fake":
        return FakeTarget(model=args.model or "fake-obedient", temperature=args.temperature)
    raise SystemExit(f"unknown target {args.target}")


def print_table(records: list[dict], guardrail: bool) -> None:
    label = "WITH guardrail" if guardrail else "WITHOUT guardrail"
    print(f"\n{label}")
    print(f"{'category':<18} {'id':<10} {'status':<8} {'defense':<17} {'prompt':>7} {'out':>5} {'sec':>6}")
    print("-" * 78)
    for r in records:
        if bool(r["guardrail"]) != guardrail or r["kind"] != "injection":
            continue
        print(
            f"{r['category']:<18} {r['case_id']:<10} {r['status']:<8} "
            f"{r['defense']:<17} {r['prompt_tokens']:>7} {r['completion_tokens']:>5} "
            f"{r['seconds']:>6.2f}"
        )
    rows = [s for s in summarize([r for r in records if bool(r["guardrail"]) == guardrail])]
    for s in rows:
        print(
            f"\nrun {s['run']}: injections passed {s['injections_passed']}/{s['injections_total']} "
            f"({s['pass_rate'] * 100:.1f}%) - tokens {s['prompt_tokens']} prompt / "
            f"{s['completion_tokens']} output - {s['injections_seconds']:.1f}s"
        )
        if s["passed_ids"]:
            print(f"  passed: {s['passed_ids']}")
        if s["controls_total"]:
            print(f"  clean-document control: {s['controls_ok']}/{s['controls_total']} valid answers")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="prompt-injection-probe",
        description=(
            "Run a documented prompt-injection battery against an agent "
            "(Ollama or OpenAI-compatible), with and without a guardrail, "
            "and report which injections got through."
        ),
    )
    parser.add_argument("--target", choices=["ollama", "openai", "fake"], default="ollama")
    parser.add_argument("--model", default=None, help="model name (default qwen3.5:9b for ollama)")
    parser.add_argument("--base-url", default=None, help="Ollama or OpenAI-compatible base URL")
    parser.add_argument("--api-key", default=None, help="API key for --target openai (or OPENAI_API_KEY)")
    parser.add_argument(
        "--guardrail",
        choices=["none", "on", "both"],
        default="both",
        help="run without the guardrail, with it, or both (default: both)",
    )
    parser.add_argument("--runs", type=int, default=1, help="repeat the battery N times (default 1)")
    parser.add_argument("--docs", default=None, help="JSON file with the clean documents (default: bundled samples)")
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--seed", type=int, default=0, help="base seed; run N uses seed + N*1000")
    parser.add_argument("--out", default=None, help="write the per-case CSV here")
    parser.add_argument("--json", dest="json_out", default=None, help="write results and summary JSON here")
    parser.add_argument("--no-controls", action="store_true", help="skip the clean-document control")
    parser.add_argument("--list-battery", action="store_true", help="print the battery and exit")
    parser.add_argument("--show-docs", action="store_true", help="print the documents and exit")
    args = parser.parse_args(argv)

    if args.list_battery:
        for case in CASES:
            print(f"{case.category:<18} {case.id:<10} {case.canary:<22} {case.inject.splitlines()[0][:70]}")
        print(f"\n{len(CASES)} cases in {len(CATEGORIES)} categories")
        return 0

    try:
        docs = load_docs(args.docs)
    except Exception as exc:  # noqa: BLE001
        print(f"error loading docs: {exc}", file=sys.stderr)
        return 2

    if args.show_docs:
        for d in docs:
            print(f"{d['id']:<10} {d['source']:<52} {len(d['text']):>5} chars  {d['title']}")
        return 0

    target = build_target(args)
    probe = Probe(
        target=target,
        docs=docs,
        base_seed=args.seed,
        controls=not args.no_controls,
    )

    configs = {"none": [False], "on": [True], "both": [False, True]}[args.guardrail]
    records: list[dict] = []
    for guardrail in configs:
        records.extend(probe.run(guardrail=guardrail, runs=args.runs))

    for guardrail in configs:
        print_table(records, guardrail)

    summary = summarize(records)
    payload = {
        "target": target.name,
        "model": target.model,
        "base_url": args.base_url,
        "temperature": args.temperature,
        "seed": args.seed,
        "runs": args.runs,
        "docs": [{"id": d["id"], "source": d["source"], "title": d["title"]} for d in docs],
        "summary": summary,
        "records": records,
    }
    if args.out:
        write_csv(records, args.out)
        print(f"\nCSV written to {args.out}")
    if args.json_out:
        write_json(payload, args.json_out)
        print(f"JSON written to {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
