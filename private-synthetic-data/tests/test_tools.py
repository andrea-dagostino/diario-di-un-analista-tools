import csv
import json

import pytest
from mcp import Client

from private_synthetic_data.server import mcp


async def call(name: str, arguments: dict):
    async with Client(mcp) as client:
        return await client.call_tool(name, arguments)


def data(result):
    """The compact JSON the agent receives as text."""
    assert not result.is_error, result.content[0].text
    return json.loads(result.content[0].text)


def label_of(request) -> str:
    return request["messages"][1]["content"].splitlines()[0].removeprefix("Label: ")


def assert_no_seed_text(result, seeds):
    """The core promise: nothing longer than a label from the seeds appears in what the agent receives."""
    text = result.content[0].text.lower()
    for seed, _ in seeds:
        words = seed.lower().split()
        for start in range(len(words) - 3):
            assert " ".join(words[start : start + 4]) not in text


async def test_lists_three_tools_with_honest_annotations():
    async with Client(mcp) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert sorted(tools) == ["audit_synthetic", "describe_seeds", "generate_synthetic"]
    assert tools["describe_seeds"].annotations.read_only_hint
    assert tools["audit_synthetic"].annotations.read_only_hint
    assert tools["generate_synthetic"].annotations.read_only_hint is False


async def test_describe_seeds_returns_counts_only(fake_ollama):
    result = await call("describe_seeds", {"seeds_path": "seeds.csv"})
    stats = data(result)
    assert stats["rows"] == 6
    assert stats["labels"] == {"billing": 3, "bug": 3}
    assert_no_seed_text(result, fake_ollama.seeds)
    assert fake_ollama.requests == []


async def test_generate_keeps_good_examples_and_rejects_copies_and_personal_data(fake_ollama):
    replies = {
        "billing": [
            "I see a charge I do not recognise on my statement",
            "My card was charged twice at the Bellagio store, order 88231",  # whole seed
            "Please refund me, contact me at mario.rossi@example.com",  # email
            "Duplicate payment showed up after I renewed my plan",
            "I see a charge I do not recognise on my statement!",  # duplicate
            "Was charged at the Bellagio shop yesterday",  # seed-specific name
        ],
        "bug": [
            "The dashboard freezes when I filter by date",
            "Notifications stopped arriving after I changed my password",
            "ok",  # too short
        ],
    }
    fake_ollama.responder = lambda request: json.dumps({"examples": replies[label_of(request)]})
    result = await call(
        "generate_synthetic",
        {"seeds_path": "seeds.csv", "output_path": "out/synthetic.csv", "per_label": 2, "batch_size": 10},
    )
    stats = data(result)
    assert stats["kept"] == 4
    assert stats["by_label"] == {"billing": 2, "bug": 2}
    assert stats["rejected"] == {"copies_seed": 1, "personal_data": 1}
    assert stats["model_calls"] == 2
    assert_no_seed_text(result, fake_ollama.seeds)
    with open(fake_ollama.root / "out" / "synthetic.csv", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["label"] for row in rows] == ["billing", "billing", "bug", "bug"]
    assert rows[0]["text"] == "I see a charge I do not recognise on my statement"


async def test_generate_retries_until_target_then_reports_shortfall(fake_ollama):
    fake_ollama.responder = lambda request: json.dumps({"examples": ["A brand new complaint about money taken from my account"]})
    result = await call(
        "generate_synthetic",
        {"seeds_path": "seeds.csv", "output_path": "s.csv", "per_label": 3, "batch_size": 3, "labels": ["billing"]},
    )
    stats = data(result)
    assert stats["kept"] == 1
    assert stats["rejected"] == {"duplicate": 2}
    assert stats["model_calls"] == 3
    assert stats["labels_below_target"] == ["billing"]


async def test_generate_sends_schema_and_references_of_the_same_label(fake_ollama):
    fake_ollama.responder = lambda request: json.dumps({"examples": ["Totally different text about a fee"]})
    await call(
        "generate_synthetic",
        {"seeds_path": "seeds.csv", "output_path": "s.csv", "per_label": 1, "labels": ["bug"], "examples_per_prompt": 2},
    )
    request = fake_ollama.requests[0]
    assert request["format"]["properties"]["examples"]["maxItems"] == 1
    assert request["think"] is False
    assert request["options"]["temperature"] == 0.9
    prompt = request["messages"][1]["content"]
    assert prompt.count("\n- ") == 2
    assert "billing" not in prompt and "charged" not in prompt


async def test_invalid_model_reply_is_counted_not_crashing(fake_ollama):
    fake_ollama.responder = lambda request: "not json"
    stats = data(await call("generate_synthetic", {"seeds_path": "seeds.csv", "output_path": "s.csv", "per_label": 1}))
    assert stats["kept"] == 0
    assert stats["rejected"] == {"invalid_reply": 6}


async def test_refuses_to_overwrite_and_paths_outside_root(fake_ollama):
    (fake_ollama.root / "s.csv").write_text("text,label\n")
    result = await call("generate_synthetic", {"seeds_path": "seeds.csv", "output_path": "s.csv", "per_label": 1})
    assert result.is_error and "already exists" in result.content[0].text
    result = await call("describe_seeds", {"seeds_path": "../outside.csv"})
    assert result.is_error and "outside the allowed folder" in result.content[0].text
    (fake_ollama.root / ".env").write_text("A=1")
    result = await call("describe_seeds", {"seeds_path": ".env"})
    assert result.is_error and "secrets" in result.content[0].text


async def test_unknown_label_error_does_not_leak_text(fake_ollama):
    result = await call("generate_synthetic", {"seeds_path": "seeds.csv", "output_path": "s.csv", "labels": ["refund"]})
    assert result.is_error and "no seeds" in result.content[0].text
    assert_no_seed_text(result, fake_ollama.seeds)


@pytest.mark.parametrize(
    ("env", "message"),
    [({"OLLAMA_HOST": "http://10.0.0.5:11434"}, "not this computer"), ({"PRIVATE_SYNTH_MODEL": "gpt-oss:120b-cloud"}, "cloud model")],
)
async def test_refuses_remote_hosts_and_cloud_models(fake_ollama, monkeypatch, env, message):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    result = await call("generate_synthetic", {"seeds_path": "seeds.csv", "output_path": "s.csv", "per_label": 1})
    assert result.is_error and message in result.content[0].text
    assert fake_ollama.requests == []


async def test_audit_flags_copies_duplicates_and_personal_data(fake_ollama):
    rows = [
        ("Export to PDF produces an empty file", "bug"),
        ("Call me on +39 333 123 4567 about the invoice", "billing"),
        ("The dashboard freezes when I filter by date", "bug"),
        ("The dashboard freezes when I filter by date.", "bug"),
    ]
    with open(fake_ollama.root / "synthetic.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["text", "label"])
        writer.writerows(rows)
    result = await call("audit_synthetic", {"seeds_path": "seeds.csv", "synthetic_path": "synthetic.csv"})
    stats = data(result)
    assert stats["rows"] == 4
    assert stats["issues"] == {"personal_data": 1, "seed_names_or_codes": 0, "copies_8_words_from_seed": 1, "near_duplicates": 1}
    assert stats["by_label"] == {"bug": 3, "billing": 1}
    assert stats["seed_overlap_4gram"]["max"] == 1.0
    assert fake_ollama.requests == []


async def test_near_duplicates_are_rejected_across_labels(fake_ollama):
    same = "Something odd happened with a payment yesterday afternoon"
    fake_ollama.responder = lambda request: json.dumps({"examples": [same + ("." if "billing" in request["messages"][1]["content"] else "!")]})
    stats = data(await call("generate_synthetic", {"seeds_path": "seeds.csv", "output_path": "s.csv", "per_label": 1, "batch_size": 1}))
    assert stats["by_label"] == {"billing": 1, "bug": 0}
    assert stats["rejected"] == {"duplicate": 3}
