from graphrag_cost.cli import main


def test_help_exits_zero(capsys):
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    out = capsys.readouterr().out
    assert "graphrag-cost" in out


def test_missing_dir_exits_two(tmp_path, capsys):
    code = main(["--input-dir", str(tmp_path / "nope")])
    assert code == 2
    assert "errore" in capsys.readouterr().err


def test_json_output(tmp_path, capsys):
    (tmp_path / "a.txt").write_text("hello world", encoding="utf-8")
    code = main(["--input-dir", str(tmp_path), "--json", "--reports-low", "5", "--reports-high", "5"])
    assert code == 0
    import json
    data = json.loads(capsys.readouterr().out)
    assert data["documents"] == 1
    assert data["low"]["reports"] == 5


def test_text_output_has_no_minutes(tmp_path, capsys):
    (tmp_path / "a.txt").write_text("hello world", encoding="utf-8")
    code = main(["--input-dir", str(tmp_path), "--reports-low", "5", "--reports-high", "5"])
    assert code == 0
    out = capsys.readouterr().out
    assert "minuti" not in out
    assert "costo USD" in out
