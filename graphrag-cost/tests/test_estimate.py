from graphrag_cost.estimate import EstimateConfig, estimate, read_documents, split_token_sizes


def test_split_token_sizes_short_document_is_one_chunk():
    assert split_token_sizes(700, 1200, 100) == [700]


def test_split_token_sizes_exact_chunk_is_one_chunk():
    assert split_token_sizes(1200, 1200, 100) == [1200]


def test_split_token_sizes_long_document_overlaps():
    # 1300 tokens with 1200/100: first chunk 1200, then start=1100 -> 200 tokens left
    assert split_token_sizes(1300, 1200, 100) == [1200, 200]


def test_split_three_chunks_covers_expected_windows():
    sizes = split_token_sizes(2500, 1200, 100)
    assert sizes == [1200, 1200, 300]


def test_split_zero_tokens():
    assert split_token_sizes(0, 1200, 100) == [0]


def test_estimate_counts_units_and_extract_calls(tmp_path):
    (tmp_path / "a.txt").write_text("hello world " * 10, encoding="utf-8")
    (tmp_path / "b.txt").write_text("another document", encoding="utf-8")
    docs = read_documents(tmp_path)
    cfg = EstimateConfig(gleanings=1)
    res = estimate(docs, cfg)
    assert res["documents"] == 2
    assert res["text_units"] == 2
    assert res["extract_calls"] == 4
    assert res["low"]["reports"] >= 1
    assert res["low"]["cost_usd"] <= res["high"]["cost_usd"]


def test_gleanings_zero_halves_extract_calls(tmp_path):
    (tmp_path / "a.txt").write_text("some text here", encoding="utf-8")
    docs = read_documents(tmp_path)
    one = estimate(docs, EstimateConfig(gleanings=1))
    zero = estimate(docs, EstimateConfig(gleanings=0))
    assert zero["extract_calls"] * 2 == one["extract_calls"]
    assert zero["low"]["cost_usd"] < one["low"]["cost_usd"]


def test_reports_range_is_respected(tmp_path):
    (tmp_path / "a.txt").write_text("text", encoding="utf-8")
    docs = read_documents(tmp_path)
    res = estimate(docs, EstimateConfig(reports_low=10, reports_high=20))
    assert res["low"]["reports"] == 10
    assert res["high"]["reports"] == 20
    assert res["high"]["llm_calls"] == res["extract_calls"] + res["summarize_calls"] + 20 + 2


def test_estimate_scales_linearly_in_reports(tmp_path):
    (tmp_path / "a.txt").write_text("text", encoding="utf-8")
    docs = read_documents(tmp_path)
    a = estimate(docs, EstimateConfig(reports_low=0, reports_high=0))
    b = estimate(docs, EstimateConfig(reports_low=100, reports_high=100))
    delta = b["low"]["prompt_tokens"] - a["low"]["prompt_tokens"]
    assert delta == 100 * EstimateConfig().report_prompt_tokens


def test_estimate_has_no_minutes_forecast(tmp_path):
    (tmp_path / "a.txt").write_text("text", encoding="utf-8")
    res = estimate(read_documents(tmp_path), EstimateConfig())
    assert "wall_minutes" not in res["low"]
    assert "wall_minutes" not in res["high"]
