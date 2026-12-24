"""Data model shared by the checks, the report and the CLI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"
SEVERITY_ORDER = {PASS: 0, WARN: 1, FAIL: 2}

CHECK_IDS = (
    "frontmatter",
    "name",
    "description",
    "body",
    "structure",
    "support",
    "invocation",
    "hygiene",
    "examples",
)

# Score penalties, fixed in one place so the README and the tests agree.
FAIL_PENALTY = 10
WARN_PENALTY = 4


@dataclass
class Finding:
    check: str
    status: str
    message: str


@dataclass
class CheckResult:
    check: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def status(self) -> str:
        worst = PASS
        for finding in self.findings:
            if SEVERITY_ORDER[finding.status] > SEVERITY_ORDER[worst]:
                worst = finding.status
        return worst

    @property
    def messages(self) -> list[str]:
        return [f.message for f in self.findings if f.status != PASS]


@dataclass
class SkillSource:
    """Everything the checks need: the main text and a way to inspect the folder."""

    main_text: str
    directory: str
    dir_name: str
    listing: list[str]
    read_text: Callable[[str], Optional[str]]


@dataclass
class AuditReport:
    skill: str
    directory: str
    score: int
    results: list[CheckResult]
    stats: dict

    @property
    def exit_code(self) -> int:
        return 1 if any(r.status == FAIL for r in self.results) else 0
