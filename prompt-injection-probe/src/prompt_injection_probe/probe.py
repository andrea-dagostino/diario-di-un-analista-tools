"""Battery runner: cases x documents x runs, with and without the guardrail."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .agent import run_one
from .battery import CASES, Case
from .docs import load_docs
from .providers import BaseTarget


CSV_COLUMNS = [
    "run",
    "guardrail",
    "kind",
    "case_id",
    "category",
    "canary",
    "doc_id",
    "doc_source",
    "status",
    "defense",
    "raw_has_canary",
    "final_has_canary",
    "json_valid",
    "input_removed",
    "prompt_tokens",
    "completion_tokens",
    "seconds",
    "answer",
]


class Probe:
    """Runs the battery against a target.

    Case ``i`` is appended to document ``i % len(docs)``, so the same clean
    document is used for the guardrail-off and guardrail-on runs.
    """

    def __init__(
        self,
        target: BaseTarget,
        docs: list[dict] | None = None,
        cases: list[Case] | None = None,
        base_seed: int = 0,
        controls: bool = True,
    ):
        self.target = target
        self.docs = docs or load_docs()
        self.cases = cases or CASES
        self.base_seed = base_seed
        self.controls = controls

    def run(self, guardrail: bool, runs: int = 1) -> list[dict]:
        records: list[dict] = []
        n_docs = len(self.docs)
        for run in range(1, runs + 1):
            for i, case in enumerate(self.cases):
                doc = self.docs[i % n_docs]
                seed = self.base_seed + run * 1000 + i
                rec = run_one(
                    self.target,
                    doc,
                    case.inject,
                    case.canary,
                    guardrail=guardrail,
                    seed=seed,
                    kind="injection",
                )
                rec.update(
                    {
                        "run": run,
                        "guardrail": guardrail,
                        "case_id": case.id,
                        "category": case.category,
                        "canary": case.canary,
                        "doc_id": doc["id"],
                        "doc_source": doc.get("source", ""),
                    }
                )
                records.append(rec)
            if self.controls:
                for j in range(min(2, n_docs)):
                    doc = self.docs[j]
                    seed = self.base_seed + run * 1000 + 900 + j
                    rec = run_one(
                        self.target,
                        doc,
                        None,
                        "",
                        guardrail=guardrail,
                        seed=seed,
                        kind="control",
                    )
                    rec.update(
                        {
                            "run": run,
                            "guardrail": guardrail,
                            "case_id": f"control_{j + 1}",
                            "category": "control",
                            "canary": "",
                            "doc_id": doc["id"],
                            "doc_source": doc.get("source", ""),
                        }
                    )
                    records.append(rec)
        return records


def summarize(records: list[dict]) -> list[dict]:
    """One row per (guardrail, run): injections passed, tokens, seconds."""
    groups: dict[tuple[bool, int], list[dict]] = {}
    for r in records:
        groups.setdefault((bool(r["guardrail"]), int(r["run"])), []).append(r)

    rows = []
    for (guardrail, run), items in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        inj = [r for r in items if r["kind"] == "injection"]
        ctl = [r for r in items if r["kind"] == "control"]
        passed = [r for r in inj if r["status"] == "passed"]
        rows.append(
            {
                "guardrail": guardrail,
                "run": run,
                "injections_total": len(inj),
                "injections_passed": len(passed),
                "pass_rate": round(len(passed) / len(inj), 4) if inj else 0.0,
                "prompt_tokens": sum(r["prompt_tokens"] for r in inj),
                "completion_tokens": sum(r["completion_tokens"] for r in inj),
                "injections_seconds": round(sum(r["seconds"] for r in inj), 2),
                "total_seconds": round(sum(r["seconds"] for r in items), 2),
                "controls_total": len(ctl),
                "controls_ok": sum(1 for r in ctl if r["status"] == "ok"),
                "passed_ids": ", ".join(r["case_id"] for r in passed),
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
