"""Command line interface: skill-audit check <path> [--json] [--quiet]."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

from . import __version__
from .checks import estimate_tokens, run_checks
from .model import AuditReport, SkillSource
from .parse import parse_skill_text
from .report import build_report, render_json, render_quiet, render_text

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2


class UsageError(Exception):
    pass


def _build_source(root: Path) -> SkillSource:
    """Read the skill folder into a SkillSource (listing plus read-only reader)."""
    skill_file = root / "SKILL.md"
    text = skill_file.read_text(encoding="utf-8", errors="replace")
    listing: list[str] = []
    for current, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            relative = (Path(current) / name).relative_to(root).as_posix()
            listing.append(relative)

    def read_text(relative: str) -> Optional[str]:
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            return None
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8", errors="replace")
        return None

    return SkillSource(
        main_text=text,
        directory=str(root),
        dir_name=root.name,
        listing=listing,
        read_text=read_text,
    )


def resolve_target(target: str) -> Path:
    path = Path(target)
    if not path.exists():
        raise UsageError(f"percorso non trovato: {target}")
    if path.is_dir():
        if not (path / "SKILL.md").is_file():
            raise UsageError(f"nessun SKILL.md nella cartella: {target}")
        return path
    if path.is_file():
        if path.name != "SKILL.md":
            raise UsageError(f"atteso un file SKILL.md o una cartella, ricevuto: {target}")
        return path.parent
    raise UsageError(f"percorso non valido: {target}")


def audit(target: str) -> AuditReport:
    root = resolve_target(target)
    source = _build_source(root)
    parsed = parse_skill_text(source.main_text)
    results = run_checks(parsed, source)
    description = str((parsed.frontmatter or {}).get("description") or "")
    stats = {
        "lines": parsed.total_lines,
        "body_lines": len(parsed.body.strip().splitlines()) if parsed.body.strip() else 0,
        "chars": len(source.main_text),
        "body_chars": len(parsed.body),
        "body_tokens": estimate_tokens(parsed.body),
        "description_chars": len(" ".join(description.split())),
        "description_tokens": estimate_tokens(description),
    }
    skill_path = str((root / "SKILL.md"))
    return build_report(skill_path, str(root), source.dir_name, results, stats)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skill-audit",
        description="Audit a Claude Code SKILL.md against the rules measured on 59 public skills. Read-only.",
    )
    parser.add_argument("--version", action="version", version=f"skill-audit {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)
    check = subparsers.add_parser("check", help="audit one skill folder or SKILL.md")
    check.add_argument("path", help="skill folder or path to its SKILL.md")
    check.add_argument("--json", action="store_true", help="print the report as stable JSON")
    check.add_argument("--quiet", action="store_true", help="print only the score and the verdict")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            report = audit(args.path)
            if args.json:
                print(render_json(report))
            elif args.quiet:
                print(render_quiet(report))
            else:
                print(render_text(report))
            return report.exit_code
    except UsageError as exc:
        print(f"skill-audit: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except BrokenPipeError:
        return EXIT_OK
    except OSError as exc:
        print(f"skill-audit: errore di lettura: {exc}", file=sys.stderr)
        return EXIT_USAGE
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
