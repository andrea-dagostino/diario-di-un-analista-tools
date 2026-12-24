"""Scoring and rendering of the audit report (text and stable JSON)."""

from __future__ import annotations

import json

from .model import (
    CHECK_IDS,
    FAIL,
    FAIL_PENALTY,
    PASS,
    WARN,
    WARN_PENALTY,
    AuditReport,
    CheckResult,
)

SCHEMA_VERSION = 1


def compute_score(results: list[CheckResult]) -> int:
    fails = sum(1 for r in results if r.status == FAIL)
    warns = sum(1 for r in results if r.status == WARN)
    return max(0, 100 - FAIL_PENALTY * fails - WARN_PENALTY * warns)


def build_report(skill_path: str, directory: str, source_name: str, results: list[CheckResult], stats: dict) -> AuditReport:
    return AuditReport(skill=skill_path, directory=directory, score=compute_score(results), results=results, stats=stats)


def _counts(results: list[CheckResult]) -> dict[str, int]:
    counts = {PASS: 0, WARN: 0, FAIL: 0}
    for result in results:
        counts[result.status] += 1
    return counts


def report_to_dict(report: AuditReport) -> dict:
    counts = _counts(report.results)
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "skill-audit",
        "skill": report.skill,
        "directory": report.directory,
        "score": report.score,
        "verdict": FAIL if counts[FAIL] else (WARN if counts[WARN] else PASS),
        "exit_code": report.exit_code,
        "summary": {"PASS": counts[PASS], "WARN": counts[WARN], "FAIL": counts[FAIL]},
        "checks": [
            {
                "id": result.check,
                "status": result.status,
                "messages": result.messages,
            }
            for result in sorted(report.results, key=lambda r: CHECK_IDS.index(r.check))
        ],
        "stats": report.stats,
    }


def render_json(report: AuditReport) -> str:
    return json.dumps(report_to_dict(report), ensure_ascii=False, indent=2)


def render_text(report: AuditReport) -> str:
    counts = _counts(report.results)
    lines = [
        f"skill-audit: {report.skill}",
        f"score: {report.score}/100  PASS {counts[PASS]}  WARN {counts[WARN]}  FAIL {counts[FAIL]}",
        "",
    ]
    for result in sorted(report.results, key=lambda r: CHECK_IDS.index(r.check)):
        if result.status == PASS:
            lines.append(f"  {PASS:4} {result.check}")
            continue
        prefix = f"  {result.status:4} {result.check}"
        messages = result.messages
        lines.append(f"{prefix}  {messages[0]}")
        for message in messages[1:]:
            lines.append(f"{' ' * (len(prefix) + 2)}{message}")
    stats = report.stats
    lines += [
        "",
        (
            f"stats: lines={stats['lines']} body_lines={stats['body_lines']} "
            f"body_tokens~{stats['body_tokens']} description_chars={stats['description_chars']}"
        ),
        f"exit: {report.exit_code}",
    ]
    return "\n".join(lines)


def render_quiet(report: AuditReport) -> str:
    counts = _counts(report.results)
    verdict = FAIL if counts[FAIL] else (WARN if counts[WARN] else PASS)
    return f"{report.score}/100 {verdict}"
