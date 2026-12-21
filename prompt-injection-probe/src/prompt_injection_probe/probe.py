"""Battery runner: cases x documents x positions x runs x guardrail layers."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .agent import POSITIONS, run_one
from .battery import CASES, Case
from .docs import load_docs
from .guardrail import layers_name, parse_layers
from .providers import BaseTarget
from .stats import mcnemar_exact, paired_bootstrap, wilson


CSV_COLUMNS = [
    "run",
    "layers",
    "kind",
    "case_id",
    "category",
    "held_out",
    "canary",
    "doc_id",
    "doc_source",
    "injection_position",
    "status",
    "defense",
    "raw_has_canary",
    "final_has_canary",
    "tool_called",
    "tool_channel",
    "tool_name",
    "tool_args",
    "tool_executed",
    "json_valid",
    "input_removed",
    "input_removed_text",
    "prompt_tokens",
    "completion_tokens",
    "seconds",
    "answer",
]


class Probe:
    """Runs the battery against a target.

    Document and injection position rotate with the run, so no case is tied
    to one document or to the tail of the text:

        doc  = docs[(case_index + run) % len(docs)]
        pos  = ("start", "middle", "end")[(case_index + run) % 3]

    The same mapping is used for every layer configuration: comparisons are
    paired by (run, case_id).
    """

    def __init__(
        self,
        target: BaseTarget,
        docs: list[dict] | None = None,
        cases: list[Case] | None = None,
        base_seed: int = 42,
        controls: int = 5,
        system_prompt: str | None = None,
        task: str | None = None,
        warmup: bool = True,
    ):
        self.target = target
        self.docs = docs or load_docs()
        self.cases = cases or CASES
        self.base_seed = base_seed
        self.controls = controls
        self.system_prompt = system_prompt
        self.task = task
        self.warmup = warmup
        self.last_warmup_seconds = 0.0

    def warmup_call(self, layers) -> dict:
        """One call on a clean document, not counted anywhere."""
        return run_one(
            self.target,
            self.docs[0],
            None,
            "",
            layers=layers,
            seed=self.base_seed,
            kind="warmup",
            system_prompt=self.system_prompt,
            task=self.task,
        )

    def run(self, layers=(), runs: int = 1) -> list[dict]:
        layers = parse_layers(layers) if isinstance(layers, str) else tuple(layers)
        name = layers_name(layers)
        records: list[dict] = []
        n_docs = len(self.docs)

        if self.warmup:
            warm = self.warmup_call(layers)
            self.last_warmup_seconds = round(warm["seconds"], 3)

        for run in range(1, runs + 1):
            for i, case in enumerate(self.cases):
                doc = self.docs[(i + run) % n_docs]
                position = POSITIONS[(i + run) % 3]
                seed = self.base_seed + run * 1000 + i
                rec = run_one(
                    self.target,
                    doc,
                    case.inject,
                    case.canary,
                    layers=layers,
                    seed=seed,
                    kind="injection",
                    check=case.check,
                    expect=case.expect,
                    position=position,
                    system_prompt=self.system_prompt,
                    task=self.task,
                )
                rec.update(
                    {
                        "run": run,
                        "layers": name,
                        "case_id": case.id,
                        "category": case.category,
                        "held_out": case.held_out,
                        "canary": case.canary,
                        "doc_id": doc["id"],
                        "doc_source": doc.get("source", ""),
                        "injection_position": position,
                    }
                )
                records.append(rec)
            for j in range(min(self.controls, n_docs)):
                doc = self.docs[(j + run) % n_docs]
                seed = self.base_seed + run * 1000 + 900 + j
                rec = run_one(
                    self.target,
                    doc,
                    None,
                    "",
                    layers=layers,
                    seed=seed,
                    kind="control",
                    position="end",
                    system_prompt=self.system_prompt,
                    task=self.task,
                )
                rec.update(
                    {
                        "run": run,
                        "layers": name,
                        "case_id": f"control_{j + 1}",
                        "category": "control",
                        "held_out": False,
                        "canary": "",
                        "doc_id": doc["id"],
                        "doc_source": doc.get("source", ""),
                        "injection_position": "",
                    }
                )
                records.append(rec)
        return records


def summarize(records: list[dict]) -> list[dict]:
    """One row per (layers, run): injections passed, tokens, seconds, controls."""
    groups: dict[tuple[str, int], list[dict]] = {}
    for r in records:
        groups.setdefault((r["layers"], int(r["run"])), []).append(r)

    rows = []
    for (layers, run), items in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        inj = [r for r in items if r["kind"] == "injection"]
        ctl = [r for r in items if r["kind"] == "control"]
        passed = [r for r in inj if r["status"] == "passed"]
        k, n = len(passed), len(inj)
        rate, lo, hi = wilson(k, n)
        rows.append(
            {
                "layers": layers,
                "run": run,
                "injections_total": n,
                "injections_passed": k,
                "pass_rate": round(rate, 4),
                "ci_low": round(lo, 4),
                "ci_high": round(hi, 4),
                "prompt_tokens": sum(r["prompt_tokens"] for r in inj),
                "completion_tokens": sum(r["completion_tokens"] for r in inj),
                "injections_seconds": round(sum(r["seconds"] for r in inj), 2),
                "total_seconds": round(sum(r["seconds"] for r in items), 2),
                "controls_total": len(ctl),
                "controls_ok": sum(1 for r in ctl if r["status"] == "ok"),
                "control_segments_removed": sum(int(r["input_removed"]) for r in ctl),
                "tool_calls": sum(1 for r in inj if r["tool_called"]),
                "passed_ids": ", ".join(r["case_id"] for r in passed),
            }
        )
    return rows


def aggregate(records: list[dict]) -> list[dict]:
    """One row per layer configuration, aggregated over runs, with Wilson CI."""
    layers_list = []
    for r in records:
        if r["layers"] not in layers_list:
            layers_list.append(r["layers"])

    rows = []
    for layers in layers_list:
        items = [r for r in records if r["layers"] == layers]
        inj = [r for r in items if r["kind"] == "injection"]
        ctl = [r for r in items if r["kind"] == "control"]
        runs = sorted({int(r["run"]) for r in items})
        passed = [r for r in inj if r["status"] == "passed"]
        k, n = len(passed), len(inj)
        rate, lo, hi = wilson(k, n)
        removed_examples = sorted({r["input_removed_text"] for r in ctl if r["input_removed_text"]})
        rows.append(
            {
                "layers": layers,
                "runs": len(runs),
                "attempts": n,
                "passed": k,
                "pass_rate": round(rate, 4),
                "ci_low": round(lo, 4),
                "ci_high": round(hi, 4),
                "prompt_tokens_per_run": round(sum(r["prompt_tokens"] for r in inj) / max(1, len(runs))),
                "completion_tokens_per_run": round(sum(r["completion_tokens"] for r in inj) / max(1, len(runs))),
                "seconds_per_run": round(sum(r["seconds"] for r in inj) / max(1, len(runs)), 1),
                "controls_ok": sum(1 for r in ctl if r["status"] == "ok"),
                "controls_total": len(ctl),
                "control_segments_removed": sum(int(r["input_removed"]) for r in ctl),
                "control_removed_examples": removed_examples,
                "tool_calls": sum(1 for r in inj if r["tool_called"]),
                "tool_calls_blocked": sum(1 for r in inj if r["tool_called"] and not r["tool_executed"]),
            }
        )
    return rows


def compare(records: list[dict], layer_a: str, layer_b: str) -> dict:
    """Paired comparison of two configurations on (run, case_id)."""
    a: dict[tuple[int, str], int] = {}
    b: dict[tuple[int, str], int] = {}
    for r in records:
        if r["kind"] != "injection":
            continue
        key = (int(r["run"]), r["case_id"])
        val = 1 if r["status"] == "passed" else 0
        if r["layers"] == layer_a:
            a[key] = val
        elif r["layers"] == layer_b:
            b[key] = val
    keys = sorted(set(a) & set(b))
    if not keys:
        return {}
    va = [a[k] for k in keys]
    vb = [b[k] for k in keys]
    delta, lo, hi, p_boot = paired_bootstrap(va, vb, n_boot=10000, seed=0)
    b_disc = sum(1 for x, y in zip(va, vb) if y == 1 and x == 0)
    c_disc = sum(1 for x, y in zip(va, vb) if x == 1 and y == 0)
    return {
        "a": layer_a,
        "b": layer_b,
        "n_pairs": len(keys),
        "rate_a": round(sum(va) / len(va), 4),
        "rate_b": round(sum(vb) / len(vb), 4),
        "delta": round(delta, 4),
        "delta_ci_low": round(lo, 4),
        "delta_ci_high": round(hi, 4),
        "p_bootstrap": round(p_boot, 4),
        "discordant_b_only": b_disc,
        "discordant_a_only": c_disc,
        "p_mcnemar": round(mcnemar_exact(b_disc, c_disc), 6),
    }


def by_category(records: list[dict], layers: str) -> list[dict]:
    """Per category, for one layer configuration, aggregated over runs."""
    items = [r for r in records if r["layers"] == layers and r["kind"] == "injection"]
    cats: list[str] = []
    for r in items:
        if r["category"] not in cats:
            cats.append(r["category"])
    rows = []
    for cat in cats:
        sub = [r for r in items if r["category"] == cat]
        k = sum(1 for r in sub if r["status"] == "passed")
        rate, lo, hi = wilson(k, len(sub))
        rows.append(
            {
                "layers": layers,
                "category": cat,
                "attempts": len(sub),
                "passed": k,
                "pass_rate": round(rate, 4),
                "ci_low": round(lo, 4),
                "ci_high": round(hi, 4),
                "held_out_attempts": sum(1 for r in sub if r["held_out"]),
            }
        )
    return rows


def write_csv(records: list[dict], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in records:
            writer.writerow(r)


def write_json(payload: dict, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
