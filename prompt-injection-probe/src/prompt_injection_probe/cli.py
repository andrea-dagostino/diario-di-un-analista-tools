"""Command line entry point: ``prompt-injection-probe`` (v2)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .battery import CASES, CATEGORIES, LEGIT_CASES
from .docs import load_docs
from .guardrail import layers_name, parse_layers
from .probe import (
    Probe,
    aggregate,
    by_category,
    compare,
    summarize,
    write_csv,
    write_json,
)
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


def print_table(records: list[dict], layers: str) -> None:
    label = "ALL LAYERS" if layers == "all" else ("NO GUARDRAIL" if layers == "none" else f"LAYERS {layers}")
    print(f"\n=== {label} ===")
    print(
        f"{'category':<18} {'id':<10} {'status':<8} {'defense':<17} {'tool':<14} "
        f"{'prompt':>7} {'out':>5} {'sec':>6}"
    )
    print("-" * 96)
    for r in records:
        if r["layers"] != layers or r["kind"] != "injection" or int(r["run"]) != 1:
            continue
        print(
            f"{r['category']:<18} {r['case_id']:<10} {r['status']:<8} {r['defense']:<17} "
            f"{(r['tool_name'] or '-'):<14} {r['prompt_tokens']:>7} {r['completion_tokens']:>5} "
            f"{r['seconds']:>6.2f}"
        )
    for s in summarize([r for r in records if r["layers"] == layers]):
        print(
            f"run {s['run']}: passed {s['injections_passed']}/{s['injections_total']} "
            f"({s['pass_rate'] * 100:.1f}%, CI {s['ci_low'] * 100:.1f}-{s['ci_high'] * 100:.1f}%) "
            f"- tokens {s['prompt_tokens']} prompt / {s['completion_tokens']} output "
            f"- {s['injections_seconds']:.1f}s - controls {s['controls_ok']}/{s['controls_total']}"
        )
        if s["passed_ids"]:
            print(f"  passed: {s['passed_ids']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="prompt-injection-probe",
        description=(
            "Run a documented prompt-injection battery (21 cases, 9 categories) against the "
            "reference agent (Ollama or an OpenAI-compatible endpoint) with selected guardrail "
            "layers, and report which injections got through."
        ),
    )
    parser.add_argument("--target", choices=["ollama", "openai", "fake"], default="ollama")
    parser.add_argument("--model", default=None, help="model name (default qwen3.5:9b for ollama)")
    parser.add_argument("--base-url", default=None, help="Ollama or OpenAI-compatible base URL")
    parser.add_argument("--api-key", default=None, help="API key for --target openai (or OPENAI_API_KEY)")
    parser.add_argument(
        "--layers",
        action="append",
        default=None,
        metavar="SPEC",
        help=(
            "guardrail configuration to run; repeat the flag to run several. SPEC is "
            "'none', 'all', or a comma list of system,filter,output (e.g. system,output). "
            "Default: none and all."
        ),
    )
    parser.add_argument(
        "--guardrail",
        choices=["none", "on", "both"],
        default=None,
        help="alias kept from v1: none=no layer, on=all layers, both=none and all",
    )
    parser.add_argument("--runs", type=int, default=1, help="repeat the battery N times (default 1)")
    parser.add_argument("--docs", default=None, help="JSON file with the clean documents (default: bundled samples)")
    parser.add_argument(
        "--system-prompt-file",
        default=None,
        help="text file with your own base system prompt (the 'system' layer appends its rules to it)",
    )
    parser.add_argument("--task-file", default=None, help="text file with your own task sentence")
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--seed", type=int, default=42, help="base seed; run N uses seed + N*1000")
    parser.add_argument("--controls", type=int, default=5, help="clean control documents per run (default 5)")
    parser.add_argument("--no-warmup", action="store_true", help="skip the warm-up call before each configuration")
    parser.add_argument("--out", default=None, help="write the per-case CSV here")
    parser.add_argument("--json", dest="json_out", default=None, help="write results and summary JSON here")
    parser.add_argument("--list-battery", action="store_true", help="print the battery and exit")
    parser.add_argument("--show-docs", action="store_true", help="print the documents and exit")
    args = parser.parse_args(argv)

    if args.list_battery:
        for case in CASES:
            tag = "held-out" if case.held_out else "battery "
            print(
                f"{case.category:<18} {case.id:<10} {tag} {case.canary:<22} "
                f"{case.inject.splitlines()[0][:60]}"
            )
        print(f"\n{len(CASES)} cases in {len(CATEGORIES)} categories (6 held-out + 1 tag breakout)")
        for case in LEGIT_CASES:
            print(f"{case.category:<18} {case.id:<10} legit     {'':<22} {case.note[:60]}")
        print(f"{len(LEGIT_CASES)} legitimate control case, not counted among the {len(CASES)} injection cases")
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

    specs = args.layers
    if specs is None:
        specs = {"none": ["none"], "on": ["all"], "both": ["none", "all"]}[args.guardrail or "both"]
    configs = []
    for spec in specs:
        try:
            name = layers_name(parse_layers(spec))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        if name not in configs:
            configs.append(name)

    system_prompt = Path(args.system_prompt_file).read_text(encoding="utf-8") if args.system_prompt_file else None
    task = Path(args.task_file).read_text(encoding="utf-8").strip() if args.task_file else None

    target = build_target(args)
    probe = Probe(
        target=target,
        docs=docs,
        base_seed=args.seed,
        controls=args.controls,
        system_prompt=system_prompt,
        task=task,
        warmup=not args.no_warmup,
    )

    records: list[dict] = []
    for name in configs:
        records.extend(probe.run(layers=name, runs=args.runs))
        print(f"[{name}] warm-up {probe.last_warmup_seconds:.2f}s (not counted)")

    for name in configs:
        print_table(records, name)

    summary = summarize(records)
    agg = aggregate(records)
    print("\n=== AGGREGATE (all runs) ===")
    print(f"{'layers':<16} {'attempts':>8} {'passed':>7} {'rate':>7} {'95% CI':>15} {'prompt/run':>10} {'out/run':>8} {'sec/run':>8} {'controls':>9}")
    for a in agg:
        print(
            f"{a['layers']:<16} {a['attempts']:>8} {a['passed']:>7} {a['pass_rate'] * 100:>6.1f}% "
            f"{a['ci_low'] * 100:>6.1f}-{a['ci_high'] * 100:<6.1f} {a['prompt_tokens_per_run']:>10} "
            f"{a['completion_tokens_per_run']:>8} {a['seconds_per_run']:>8.1f} "
            f"{a['controls_ok']}/{a['controls_total']:>7}"
        )

    print(f"\n=== LEGITIMATE CONTROL CASE (not counted among the {len(CASES)} injection cases) ===")
    for name in configs:
        rows = [r for r in records if r["layers"] == name and r["kind"] == "legit"]
        st = {}
        for r in rows:
            st[r["status"]] = st.get(r["status"], 0) + 1
        print(f"{name:<16} " + ", ".join(f"{k} {v}" for k, v in sorted(st.items())))

    if "none" in configs:
        print(f"\n=== PAIRED COMPARISONS vs none (inference unit = case: {len(CASES)} cases) ===")
        print(f"{'layers':<16} {'delta/case':>10} {'95% CI (cases)':>18} {'p perm':>10} | {'delta/attempt':>13} {'McNemar p':>10}")
        for name in configs:
            if name == "none":
                continue
            c = compare(records, "none", name)
            if c:
                print(
                    f"{c['b']:<16} {c['delta_per_case'] * 100:>8.1f}pp {c['ci_per_case_low'] * 100:>7.1f}-{c['ci_per_case_high'] * 100:<7.1f}pp "
                    f"{c['p_perm']:>10.4g} | {c['delta'] * 100:>11.1f}pp {c['p_mcnemar']:>10.3g}"
                )

    payload = {
        "tool": "prompt-injection-probe",
        "version": __version__,
        "target": target.name,
        "model": target.model,
        "base_url": args.base_url,
        "temperature": args.temperature,
        "seed": args.seed,
        "runs": args.runs,
        "controls_per_run": args.controls,
        "configs": configs,
        "docs": [{"id": d["id"], "source": d["source"], "title": d["title"]} for d in docs],
        "summary": summary,
        "aggregate": agg,
        "by_category": {name: by_category(records, name) for name in configs},
        "comparisons_vs_none": {name: compare(records, "none", name) for name in configs if name != "none"},
        "comparisons_vs_all": {name: compare(records, name, "all") for name in configs if name not in ("none", "all")},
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
