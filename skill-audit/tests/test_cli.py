"""CLI tests: exit codes, stable JSON, --quiet, and the no-write promise."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "minimal-skill"


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "skill_audit.cli", *args],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent),
    )


def write_skill(tmp_path: Path, content: str, dir_name: str = "prova") -> Path:
    folder = tmp_path / dir_name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(content, encoding="utf-8")
    return folder


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(str(path.relative_to(root)).encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def test_pass_returns_zero():
    result = run_cli("check", str(FIXTURE))
    assert result.returncode == 0, result.stderr
    assert "score: 100/100" in result.stdout


def test_fail_returns_one_and_prints_bit():
    failing = "---\nname: prova\n---\n\n# Corpo\n"
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        folder = write_skill(Path(tmp), failing)
        result = run_cli("check", str(folder))
        assert result.returncode == 1
        assert "FAIL" in result.stdout


def test_missing_path_returns_two():
    result = run_cli("check", "/nonexistent/skill")
    assert result.returncode == 2
    assert "non trovato" in result.stderr


def test_folder_without_skill_returns_two():
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        result = run_cli("check", tmp)
        assert result.returncode == 2
        assert "nessun SKILL.md" in result.stderr


def test_no_arguments_is_usage_error():
    result = run_cli()
    assert result.returncode == 2


def test_file_path_is_accepted(tmp_path):
    folder = write_skill(tmp_path, FIXTURE.joinpath("SKILL.md").read_text(encoding="utf-8"), dir_name="minimal-skill")
    result = run_cli("check", str(folder / "SKILL.md"))
    assert result.returncode == 0


def test_json_is_stable_and_complete():
    first = run_cli("check", str(FIXTURE), "--json")
    second = run_cli("check", str(FIXTURE), "--json")
    assert first.returncode == 0
    assert first.stdout == second.stdout
    payload = json.loads(first.stdout)
    assert payload["schema_version"] == 1
    assert payload["tool"] == "skill-audit"
    assert payload["score"] == 100
    assert payload["verdict"] == "PASS"
    assert payload["exit_code"] == 0
    assert [c["id"] for c in payload["checks"]] == [
        "frontmatter",
        "name",
        "description",
        "body",
        "structure",
        "support",
        "invocation",
        "hygiene",
        "examples",
    ]
    for check in payload["checks"]:
        assert set(check) == {"id", "status", "messages"}
        assert check["status"] in {"PASS", "WARN", "FAIL"}
    assert set(payload["stats"]) == {
        "lines",
        "body_lines",
        "chars",
        "body_chars",
        "body_tokens",
        "description_chars",
        "description_tokens",
    }


def test_json_failure_carries_exit_code_one():
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        folder = write_skill(Path(tmp), "---\nname: prova\n---\n\n# Corpo\n")
        result = run_cli("check", str(folder), "--json")
        payload = json.loads(result.stdout)
        assert result.returncode == 1
        assert payload["exit_code"] == 1
        assert payload["verdict"] == "FAIL"
        assert payload["summary"]["FAIL"] >= 1


def test_quiet_prints_one_line():
    result = run_cli("check", str(FIXTURE), "--quiet")
    assert result.returncode == 0
    assert result.stdout.strip() == "100/100 PASS"


def test_empty_skill_fails():
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        folder = write_skill(Path(tmp), "")
        result = run_cli("check", str(folder), "--json")
        payload = json.loads(result.stdout)
        assert result.returncode == 1
        assert payload["checks"][0]["id"] == "frontmatter"
        assert payload["checks"][0]["status"] == "FAIL"


def test_broken_yaml_fails():
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        folder = write_skill(Path(tmp), "---\nname: prova\ndescription: [rotto\n---\n\n# Corpo\n")
        result = run_cli("check", str(folder), "--json")
        payload = json.loads(result.stdout)
        assert result.returncode == 1
        assert payload["checks"][0]["status"] == "FAIL"
        assert "YAML non valido" in payload["checks"][0]["messages"][0]


def test_missing_description_fails():
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        folder = write_skill(Path(tmp), "---\nname: prova\n---\n\n# Corpo\n")
        result = run_cli("check", str(folder), "--json")
        payload = json.loads(result.stdout)
        assert result.returncode == 1
        messages = " ".join(payload["checks"][0]["messages"])
        assert "description assente" in messages


def test_cli_never_modifies_files(tmp_path):
    folder = write_skill(tmp_path, FIXTURE.joinpath("SKILL.md").read_text(encoding="utf-8"), dir_name="minimal-skill")
    (folder / "references").mkdir()
    (folder / "references" / "format.md").write_text("# formato\n", encoding="utf-8")
    before = tree_digest(tmp_path)
    for extra in ([], ["--json"], ["--quiet"]):
        run_cli("check", str(folder), *extra)
    assert tree_digest(tmp_path) == before
