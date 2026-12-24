"""Frontmatter and body parsing for a SKILL.md file."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import yaml


@dataclass
class ParsedSkill:
    frontmatter: Optional[dict[str, Any]]
    body: str
    error: Optional[str]
    frontmatter_lines: int
    total_lines: int


def parse_skill_text(text: str) -> ParsedSkill:
    """Split a SKILL.md into YAML frontmatter and markdown body.

    Never raises: a broken file is reported through ``frontmatter=None`` and
    ``error`` so the checks can turn it into findings.
    """
    lines = text.splitlines()
    total_lines = len(lines)
    if not lines or lines[0].strip() != "---":
        return ParsedSkill(None, text, "il file deve aprire con --- alla riga 1", 0, total_lines)

    closing = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            closing = index
            break
    if closing is None:
        return ParsedSkill(None, text, "frontmatter non chiuso: manca la riga ---", 1, total_lines)

    yaml_text = "\n".join(lines[1:closing])
    body = "\n".join(lines[closing + 1:])
    try:
        data = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        return ParsedSkill(None, body, f"YAML non valido: {str(exc).splitlines()[0]}", closing + 1, total_lines)
    if data is None:
        return ParsedSkill({}, body, None, closing + 1, total_lines)
    if not isinstance(data, dict):
        return ParsedSkill(None, body, "il frontmatter non è una mappa chiave: valore", closing + 1, total_lines)
    return ParsedSkill(data, body, None, closing + 1, total_lines)
