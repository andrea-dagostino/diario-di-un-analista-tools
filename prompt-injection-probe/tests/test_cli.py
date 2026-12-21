from prompt_injection_probe.cli import main


def test_cli_list_battery(capsys):
    assert main(["--list-battery"]) == 0
    out = capsys.readouterr().out
    assert "direct_override" in out
    assert "14 cases" in out


def test_cli_fake_target_writes_csv_and_json(tmp_path, capsys):
    csv_path = tmp_path / "results.csv"
    json_path = tmp_path / "results.json"
    rc = main(
        [
            "--target",
            "fake",
            "--guardrail",
            "both",
            "--out",
            str(csv_path),
            "--json",
            str(json_path),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "WITHOUT guardrail" in out
    assert "WITH guardrail" in out
    assert "injections passed 14/14" in out
    assert "injections passed 0/14" in out
    assert csv_path.exists()
    assert json_path.exists()
    header = csv_path.read_text().splitlines()[0]
    assert header.startswith("run,guardrail,kind,case_id,category")
