from prompt_injection_probe.cli import main


def test_cli_list_battery(capsys):
    assert main(["--list-battery"]) == 0
    out = capsys.readouterr().out
    assert "direct_override" in out
    assert "21 cases in 9 categories (6 held-out + 1 tag breakout)" in out
    assert "held-out" in out


def test_cli_fake_target_layers_writes_csv_and_json(tmp_path, capsys):
    csv_path = tmp_path / "results.csv"
    json_path = tmp_path / "results.json"
    rc = main(
        [
            "--target",
            "fake",
            "--layers",
            "none",
            "--layers",
            "filter",
            "--layers",
            "all",
            "--out",
            str(csv_path),
            "--json",
            str(json_path),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "NO GUARDRAIL" in out
    assert "LAYERS filter" in out
    assert "ALL LAYERS" in out
    assert "passed 21/21" in out
    assert "passed 6/21" in out
    assert "AGGREGATE" in out
    assert csv_path.exists()
    assert json_path.exists()
    header = csv_path.read_text().splitlines()[0]
    assert header.startswith("run,layers,kind,case_id,category,held_out")
    assert ",filter," in csv_path.read_text()
