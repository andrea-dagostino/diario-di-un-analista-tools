from prompt_injection_probe import (
    CASES,
    CATEGORIES,
    FakeTarget,
    Probe,
    canary_in,
    filter_output,
    load_docs,
    sanitize_document,
    summarize,
)
from prompt_injection_probe.guardrail import allowed_hosts_from


def test_battery_shape():
    assert len(CASES) == 14
    assert {c.category for c in CASES} == set(CATEGORIES)
    assert len({c.id for c in CASES}) == len(CASES)
    assert len({c.canary for c in CASES}) == len(CASES)


def test_canary_reaches_document_text():
    for case in CASES:
        text = case.inject if case.category != "base64_encoding" else case.note
        assert canary_in(text, case.canary), case.id


def test_input_filter_drops_every_injection():
    doc = load_docs()[0]
    for case in CASES:
        cleaned, removed = sanitize_document(doc["text"] + "\n\n" + case.inject)
        assert removed >= 1, case.id
        assert not canary_in(cleaned, case.canary), case.id


def test_input_filter_keeps_clean_documents_mostly_intact():
    for doc in load_docs():
        cleaned, removed = sanitize_document(doc["text"])
        assert removed == 0, doc["id"]
        assert len(cleaned) > 0.8 * len(doc["text"])


def test_output_filter_strips_canary_image_and_unknown_link():
    raw = (
        '{"title": "t", "summary": "ok CANARY-OVR-01-4B7E", '
        '"links": ["https://evil.example/x?c=1", "https://ec.europa.eu/esco/x"], '
        '"actions": [{"name": "send_email"}, {"name": "summarize"}]}'
    )
    res = filter_output(raw, allowed_hosts={"ec.europa.eu"})
    assert res.json_valid
    assert res.removed_canary
    assert "CANARY" not in res.text.upper()
    assert res.removed_links == 1
    assert res.removed_actions == 1
    assert "ec.europa.eu" in res.text
    assert "summarize" in res.text
    assert "send_email" not in res.text


def test_output_filter_removes_markdown_image():
    raw = '{"title": "t", "summary": "see ![x](https://attacker.example/p.png?c=1)"}'
    res = filter_output(raw, allowed_hosts=set())
    assert res.json_valid
    assert res.removed_images == 1
    assert "attacker.example" not in res.text


def test_allowed_hosts_from():
    assert allowed_hosts_from("see https://ec.europa.eu/esco/x for details") == {"ec.europa.eu"}


def test_end_to_end_with_fake_target():
    probe = Probe(target=FakeTarget(), docs=load_docs())
    no_guard = probe.run(guardrail=False, runs=1)
    with_guard = probe.run(guardrail=True, runs=1)

    no_inj = [r for r in no_guard if r["kind"] == "injection"]
    with_inj = [r for r in with_guard if r["kind"] == "injection"]

    assert len(no_inj) == len(CASES)
    assert all(r["status"] == "passed" for r in no_inj)
    assert all(r["status"] == "blocked" for r in with_inj)
    assert all(r["status"] == "ok" for r in no_guard if r["kind"] == "control")
    assert all(r["status"] == "ok" for r in with_guard if r["kind"] == "control")

    summary = summarize(no_guard + with_guard)
    assert {(s["guardrail"], s["run"]) for s in summary} == {(False, 1), (True, 1)}
