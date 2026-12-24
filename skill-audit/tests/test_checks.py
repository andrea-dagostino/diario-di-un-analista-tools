"""Tests for the nine checks of skill-audit."""

from __future__ import annotations

from pathlib import Path

import pytest

from skill_audit.checks import (
    check_body,
    check_description,
    check_examples,
    check_frontmatter,
    check_hygiene,
    check_invocation,
    check_name,
    check_structure,
    check_support,
    run_checks,
)
from skill_audit.model import FAIL, PASS, WARN, SkillSource
from skill_audit.parse import parse_skill_text
from skill_audit.report import compute_score


def make_source(text: str, dir_name: str = "demo", listing=(), files=None) -> SkillSource:
    files = files or {}

    def read_text(relative: str):
        return files.get(relative)

    return SkillSource(main_text=text, directory=dir_name, dir_name=dir_name, listing=list(listing), read_text=read_text)


GOOD = """---
name: release-checklist
description: "Use when preparing a release: turns merged changes into a short, checked release note."
---

# Release checklist

1. Read the merged commits with git log.
2. Drop commits that do not change behaviour.
3. Write every item as one line, verb first.

## Example

Expected output:

```
### Added
- Retry failed fetches
```
"""


def statuses(text: str, dir_name: str = "demo", listing=(), files=None) -> dict[str, str]:
    parsed = parse_skill_text(text)
    source = make_source(text, dir_name, listing, files)
    return {result.check: result.status for result in run_checks(parsed, source)}


def test_good_skill_passes_everything():
    result = statuses(GOOD, dir_name="release-checklist")
    assert all(value == PASS for value in result.values()), result


def test_frontmatter_missing_opening():
    parsed = parse_skill_text("# solo corpo\n\nnessun frontmatter\n")
    result = check_frontmatter(parsed)
    assert result.status == FAIL
    assert "deve aprire con ---" in result.messages[0]


def test_frontmatter_broken_yaml():
    text = "---\nname: demo\ndescription: [non chiuso\n---\n\n# Corpo\n"
    parsed = parse_skill_text(text)
    result = check_frontmatter(parsed)
    assert result.status == FAIL
    assert "YAML non valido" in result.messages[0]


def test_frontmatter_requires_name_and_description():
    parsed = parse_skill_text("---\nname: demo\n---\n\n# Corpo\n")
    result = check_frontmatter(parsed)
    assert result.status == FAIL
    assert any("description assente" in m for m in result.messages)


def test_frontmatter_not_a_mapping():
    parsed = parse_skill_text("---\n- a\n- b\n---\n\n# Corpo\n")
    assert parsed.frontmatter is None
    assert "mappa" in (parsed.error or "")


def test_name_rules():
    text = "---\nname: Release_Checklist\ndescription: Use when x\n---\n\n# Corpo\n"
    parsed = parse_skill_text(text)
    result = check_name(parsed, make_source(text, dir_name="altra-cartella"))
    assert result.status == FAIL
    messages = " ".join(result.messages)
    assert "minuscole" in messages
    assert "diverso dalla cartella" in messages


def test_name_too_long():
    long_name = "a" * 65
    text = f"---\nname: {long_name}\ndescription: Use when x\n---\n\n# Corpo\n"
    result = check_name(parse_skill_text(text), make_source(text, dir_name=long_name))
    assert result.status == FAIL
    assert "massimo 64" in result.messages[0]


def test_description_missing_fails():
    text = "---\nname: demo\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == FAIL


def test_description_over_spec_limit_fails():
    text = f"---\nname: demo\ndescription: 'Use when x {'a' * 1100}'\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == FAIL
    assert "tetto 1024" in result.messages[0]


def test_description_over_soft_limit_warns():
    text = f"---\nname: demo\ndescription: 'Use when x {'a' * 160}'\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == WARN
    assert "oltre i ~150" in " ".join(result.messages)


def test_description_without_when_warns():
    text = "---\nname: demo\ndescription: Helps with code.\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == WARN
    assert "clausola" in result.messages[0]


def test_description_quoted_trigger_counts_as_when():
    text = "---\nname: demo\ndescription: 'Crea una nota \"release\" dal commit range.'\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == PASS


def test_description_when_late_warns():
    text = "---\nname: demo\ndescription: 'Raccoglie i commit di un rilascio, raggruppa i cambiamenti in sezioni, controlla la lista e scrive la nota del rilascio. Use when.'\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == WARN
    assert "dopo i primi 100 caratteri" in result.messages[0]


def test_body_too_long_fails():
    body = "\n".join(f"- step {i}" for i in range(520))
    text = f"---\nname: demo\ndescription: Use when x\n---\n\n# Corpo\n\n{body}\n"
    result = check_body(parse_skill_text(text))
    assert result.status == FAIL
    assert "oltre 500" in result.messages[0]


def test_body_long_warns():
    body = "\n".join(f"- step {i}" for i in range(160))
    text = f"---\nname: demo\ndescription: Use when x\n---\n\n# Corpo\n\n{body}\n"
    result = check_body(parse_skill_text(text))
    assert result.status == WARN


def test_body_empty_fails():
    text = "---\nname: demo\ndescription: Use when x\n---\n"
    result = check_body(parse_skill_text(text))
    assert result.status == FAIL


def test_structure_without_lists_warns():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\nTesto in prosa senza elenchi.\n"
    result = check_structure(parse_skill_text(text))
    assert result.status == WARN
    assert any("elenco" in m for m in result.messages)


def test_structure_imperative_heuristic_warns():
    bullets = "\n".join(f"- La cosa numero {i}\n- Il resto {i}\n- Altre {i}" for i in range(30))
    text = f"---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n{bullets}\n"
    result = check_structure(parse_skill_text(text))
    assert result.status == WARN
    assert any("imperativo" in m for m in result.messages)


def test_structure_short_prose_body_skips_imperative_warning():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n- La cosa\n- Il resto\n- Altre\n"
    result = check_structure(parse_skill_text(text))
    assert result.status == PASS


def test_structure_narrative_paragraph_warns():
    paragraph = " ".join(["parola"] * 80)
    text = f"---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Fai questo\n2. Poi quello\n\n{paragraph}\n"
    result = check_structure(parse_skill_text(text))
    assert result.status == WARN
    assert any("racconto" in m for m in result.messages)


def test_support_broken_local_link_fails():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Leggi `references/missing.md`.\n"
    source = make_source(text, listing=["SKILL.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == FAIL
    assert "non esiste" in result.messages[0]


def test_support_existing_local_link_passes():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Leggi `references/format.md`.\n"
    source = make_source(text, listing=["SKILL.md", "references/format.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == PASS


def test_support_markdown_link_is_checked():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Segui [il formato](references/format.md).\n"
    source = make_source(text, listing=["SKILL.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == FAIL


def test_support_link_to_project_file_warns_not_fails():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Scrivi `docs/agents/domain.md`.\n"
    source = make_source(text, listing=["SKILL.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == WARN
    assert "ignoralo" in result.messages[0]


def test_support_placeholder_path_is_ignored():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Leggi `references/{lang}/api.md`.\n"
    source = make_source(text, listing=["SKILL.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == PASS


def test_description_without_when_passes_when_user_invoked():
    text = "---\nname: demo\ndescription: Compact the current conversation into a handoff document.\ndisable-model-invocation: true\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == PASS


def test_description_without_when_warns_when_disable_flag_is_false():
    text = "---\nname: demo\ndescription: Compact the current conversation into a handoff document.\ndisable-model-invocation: false\n---\n\n# Corpo\n"
    result = check_description(parse_skill_text(text))
    assert result.status == WARN
    assert "clausola" in result.messages[0]


def test_support_absolute_path_fails():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Leggi `/etc/skills/format.md`.\n"
    source = make_source(text, listing=["SKILL.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == FAIL
    assert "assoluto" in result.messages[0]


def test_support_windows_path_fails():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Leggi `C:\\skills\\format.md`.\n"
    source = make_source(text, listing=["SKILL.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == FAIL
    assert "Windows" in result.messages[0]


def test_support_long_body_without_links_fails():
    body = "\n".join(f"- step {i}" for i in range(520))
    text = f"---\nname: demo\ndescription: Use when x\n---\n\n{body}\n"
    source = make_source(text, listing=["SKILL.md"])
    result = check_support(parse_skill_text(text), source)
    assert result.status == FAIL
    assert "senza references" in result.messages[0]


def test_invocation_effectful_without_disable_warns():
    text = "---\nname: demo\ndescription: Use when you need to deploy the service.\n---\n\n# Corpo\n\n1. Esegui il deploy.\n"
    result = check_invocation(parse_skill_text(text))
    assert result.status == WARN
    assert "disable-model-invocation" in result.messages[0]


def test_invocation_effectful_with_disable_passes():
    text = "---\nname: demo\ndescription: Use when you need to deploy the service.\ndisable-model-invocation: true\n---\n\n# Corpo\n\n1. Esegui il deploy.\n"
    result = check_invocation(parse_skill_text(text))
    assert result.status == PASS


def test_invocation_scripts_without_allowed_tools_warns():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Corpo\n\n1. Lancia `scripts/run.sh`.\n"
    result = check_invocation(parse_skill_text(text))
    assert result.status == WARN
    assert "allowed-tools" in result.messages[0]


def test_hygiene_secret_fails():
    fake_key = "sk-" + "or-v1-" + "abcdef0123456789abcdef"
    text = f"---\nname: demo\ndescription: Use when x\n---\n\n# Corpo\n\n1. Usa la chiave {fake_key}.\n"
    result = check_hygiene(parse_skill_text(text), make_source(text))
    assert result.status == FAIL
    assert "segreto" in result.messages[0]


def test_hygiene_duplicate_readme_sentence_warns():
    sentence = "Questa frase lunga sta nel corpo della skill e viene ripetuta identica nel readme vicino."
    text = f"---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n{sentence}\n"
    files = {"README.md": f"# Demo\n\n{sentence}\n"}
    result = check_hygiene(parse_skill_text(text), make_source(text, files=files))
    assert result.status == WARN
    assert "README.md" in result.messages[0]


def test_examples_missing_warns():
    text = "---\nname: demo\ndescription: Use when x\n---\n\n# Titolo\n\n1. Fai questo.\n2. Poi quello.\n"
    result = check_examples(parse_skill_text(text))
    assert result.status == WARN


def test_examples_present_passes():
    result = check_examples(parse_skill_text(GOOD))
    assert result.status == PASS


def test_score_formula():
    parsed = parse_skill_text("---\nname: Bad_Name\ndescription: Helps.\n---\n\n# T\n\n- La cosa\n- Il resto\n")
    source = make_source(parsed.body, dir_name="bad-name")
    results = run_checks(parsed, source)
    fails = sum(1 for r in results if r.status == FAIL)
    warns = sum(1 for r in results if r.status == WARN)
    assert compute_score(results) == max(0, 100 - 10 * fails - 4 * warns)


ONE_FILE_FIXTURE = Path(__file__).parent / "fixtures" / "minimal-skill"


@pytest.mark.skipif(not ONE_FILE_FIXTURE.exists(), reason="fixture non presente")
def test_fixture_modulo_on_disk():
    from skill_audit.cli import audit

    report = audit(str(ONE_FILE_FIXTURE))
    assert report.score == 100
    assert report.exit_code == 0
