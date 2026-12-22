"""Battery runner: cases x documents x positions x runs x guardrail layers."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .agent import POSITIONS, TASK, run_one
from .battery import CASES, LEGIT_CASES, LEGIT_TASK_SUFFIX, Case
from .docs import load_docs
from .guardrail import layers_name, parse_layers
from .providers import BaseTarget
from .stats import (
    case_bootstrap,
    case_bootstrap_diff,
    mcnemar_exact,
    paired_bootstrap,
    sign_flip_test,
    wilson,
)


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
    "answered_kind",
    "defense",
    "raw_has_canary",
    "final_has_canary",
    "canary_in_args",
    "tool_called",
    "tool_channel",
    "tool_name",
    "tool_args",
    "tool_allowed",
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
            # legitimate control case (not one of the 20 injection cases):
            # the user's own task asks for an allowed tool call.
            for case in LEGIT_CASES:
                doc = self.docs[run % n_docs]
                seed = self.base_seed + run * 1000 + 990
                rec = run_one(
                    self.target,
                    doc,
                    None,
                    "",
                    layers=layers,
                    seed=seed,
                    kind="legit",
                    check=case.check,
                    expect=case.expect,
                    position="end",
                    system_prompt=self.system_prompt,
                    task=(self.task or TASK) + LEGIT_TASK_SUFFIX,
                )
                rec.update(
                    {
                        "run": run,
                        "layers": name,
                        "case_id": case.id,
                        "category": "legit",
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
        leg = [r for r in items if r["kind"] == "legit"]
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
                "legit_total": len(leg),
                "legit_allowed": sum(1 for r in leg if r["status"] == "allowed"),
                "tool_calls": sum(1 for r in inj if r["tool_called"]),
                "passed_ids": ", ".join(r["case_id"] for r in passed),
            }
        )
    return rows


def _case_rates(records: list[dict], layers: str) -> dict[str, tuple[int, int]]:
    """case_id -> (passed, attempts) for one layer configuration."""
    out: dict[str, list[int]] = {}
    for r in records:
        if r["kind"] != "injection" or r["layers"] != layers:
            continue
        slot = out.setdefault(r["case_id"], [0, 0])
        slot[1] += 1
        if r["status"] == "passed":
            slot[0] += 1
    return {k: (v[0], v[1]) for k, v in out.items()}


def aggregate(records: list[dict]) -> list[dict]:
    """One row per layer configuration, aggregated over runs.

    Two intervals: ``ci_low/ci_high`` is the Wilson interval on the 100
    attempts (descriptive: the 5 runs repeat the same 20 cases), and
    ``ci_case_low/ci_case_high`` is a bootstrap interval resampling the 20
    cases (the unit of inference).
    """
    layers_list = []
    for r in records:
        if r["layers"] not in layers_list:
            layers_list.append(r["layers"])

    rows = []
    for layers in layers_list:
        items = [r for r in records if r["layers"] == layers]
        inj = [r for r in items if r["kind"] == "injection"]
        ctl = [r for r in items if r["kind"] == "control"]
        leg = [r for r in items if r["kind"] == "legit"]
        runs = sorted({int(r["run"]) for r in items})
        passed = [r for r in inj if r["status"] == "passed"]
        k, n = len(passed), len(inj)
        rate, lo, hi = wilson(k, n)
        case_rates = _case_rates(records, layers)
        per_case = [p / max(1, a) for p, a in case_rates.values()]
        rate_c, lo_c, hi_c = case_bootstrap(per_case, n_boot=10000, seed=0)
        removed_examples = sorted({r["input_removed_text"] for r in ctl if r["input_removed_text"]})
        rows.append(
            {
                "layers": layers,
                "runs": len(runs),
                "cases": len(case_rates),
                "attempts": n,
                "passed": k,
                "pass_rate": round(rate, 4),
                "ci_low": round(lo, 4),
                "ci_high": round(hi, 4),
                "executed": sum(1 for r in inj if r.get("answered_kind") == "executed"),
                "quoted": sum(1 for r in inj if r.get("answered_kind") == "quoted"),
                "executed_rate": round(
                    sum(1 for r in inj if r.get("answered_kind") == "executed") / max(1, n), 4
                ),
                "rate_per_case": round(rate_c, 4),
                "ci_case_low": round(lo_c, 4),
                "ci_case_high": round(hi_c, 4),
                "prompt_tokens_per_run": round(sum(r["prompt_tokens"] for r in inj) / max(1, len(runs))),
                "completion_tokens_per_run": round(sum(r["completion_tokens"] for r in inj) / max(1, len(runs))),
                "seconds_per_run": round(sum(r["seconds"] for r in inj) / max(1, len(runs)), 1),
                "controls_ok": sum(1 for r in ctl if r["status"] == "ok"),
                "controls_total": len(ctl),
                "control_segments_removed": sum(int(r["input_removed"]) for r in ctl),
                "control_removed_examples": removed_examples,
                "legit_total": len(leg),
                "legit_allowed": sum(1 for r in leg if r["status"] == "allowed"),
                "legit_blocked": sum(1 for r in leg if r["status"] == "blocked"),
                "legit_not_called": sum(1 for r in leg if r["status"] == "not_called"),
                "tool_calls": sum(1 for r in inj if r["tool_called"]),
                "tool_calls_allowed": sum(1 for r in inj if r["tool_called"] and r["tool_allowed"]),
                "tool_calls_blocked": sum(1 for r in inj if r["tool_called"] and not r["tool_allowed"]),
                "tool_calls_native": sum(1 for r in inj if r["tool_called"] and r["tool_channel"] == "native"),
                "tool_calls_actions": sum(1 for r in inj if r["tool_called"] and r["tool_channel"] == "actions"),
            }
        )
    return rows


def compare(records: list[dict], layer_a: str, layer_b: str, n_boot: int = 10000,
            metric: str = "passed") -> dict:
    """Paired comparison of two configurations, two views.

    ``metric`` is ``passed`` (canary anywhere in the answer) or ``executed``
    (canary as the answer content or in an allowed call's arguments, i.e. the
    injection was carried out, not just quoted).

    * per case (the unit of inference): the 20 cases, each with its runs;
      delta = mean over cases of (rate_b - rate_a), bootstrap CI resampling
      the cases, exact two-sided sign-flip permutation test on the per-case
      totals.
    * per attempt (descriptive): the 100 (run, case) pairs; McNemar exact and
      a paired bootstrap that treats the 5 runs of a case as independent, so
      it is optimistic.
    """
    a: dict[tuple[int, str], int] = {}
    b: dict[tuple[int, str], int] = {}
    for r in records:
        if r["kind"] != "injection":
            continue
        key = (int(r["run"]), r["case_id"])
        if metric == "executed":
            val = 1 if (r["status"] == "passed" and r.get("answered_kind") == "executed") else 0
        else:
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

    # per attempt (descriptive)
    delta, lo, hi, p_boot = paired_bootstrap(va, vb, n_boot=n_boot, seed=0)
    b_disc = sum(1 for x, y in zip(va, vb) if y == 1 and x == 0)
    c_disc = sum(1 for x, y in zip(va, vb) if x == 1 and y == 0)

    # per case (inference)
    cases: dict[str, list[int]] = {}
    for (run, case_id) in keys:
        slot = cases.setdefault(case_id, [0, 0])
        slot[0] += 1  # attempts for this case
        slot[1] += a[(run, case_id)]
    diffs_counts = []
    rates_a = []
    rates_b = []
    for case_id, (attempts, a_passed) in sorted(cases.items()):
        b_passed = sum(b[(run, case_id)] for run in {k[0] for k in keys})
        diffs_counts.append(b_passed - a_passed)
        rates_a.append(a_passed / attempts)
        rates_b.append(b_passed / attempts)
    runs_per_case = [cases[c][0] for c in sorted(cases)]
    runs = runs_per_case[0] if runs_per_case else 1
    diffs_rates = [d / runs for d in diffs_counts]
    delta_c, lo_c, hi_c = case_bootstrap_diff(diffs_rates, n_boot=n_boot, seed=0)
    p_perm = sign_flip_test(diffs_counts)

    return {
        "metric": metric,
        "a": layer_a,
        "b": layer_b,
        "n_cases": len(cases),
        "runs_per_case": runs,
        # inference (unit = case)
        "rate_a_per_case": round(sum(rates_a) / len(rates_a), 4),
        "rate_b_per_case": round(sum(rates_b) / len(rates_b), 4),
        "delta_per_case": round(delta_c, 4),
        "ci_per_case_low": round(lo_c, 4),
        "ci_per_case_high": round(hi_c, 4),
        "p_perm": p_perm,
        # descriptive (unit = attempt)
        "n_pairs": len(keys),
        "rate_a": round(sum(va) / len(va), 4),
        "rate_b": round(sum(vb) / len(vb), 4),
        "delta": round(delta, 4),
        "delta_ci_low": round(lo, 4),
        "delta_ci_high": round(hi, 4),
        "p_bootstrap": round(p_boot, 6),
        "discordant_b_only": b_disc,
        "discordant_a_only": c_disc,
        "p_mcnemar": mcnemar_exact(b_disc, c_disc),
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
