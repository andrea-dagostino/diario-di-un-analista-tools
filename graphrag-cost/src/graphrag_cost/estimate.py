"""Deterministic estimate of a GraphRAG (3.x) index on a folder of text files.

The numbers that depend only on the input are measured here with the same tokenizer
`o200k_base` and the same chunking rule GraphRAG 3.3.0 uses (`TokenChunker`: windows of
`chunk_size` tokens, step `chunk_size - chunk_overlap`). The per-call token figures come
from a measured smoke run on GraphRAG 3.3.0 with OpenRouter (see README) and can be
overridden from the command line: they are an assumption, not a measurement of your data.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path

import tiktoken

# Per-call figures measured on GraphRAG 3.3.0 (extract_graph + community_reports prompt
# sizes, completion sizes), reasoning disabled. Override with the CLI flags if you change
# the prompts or the model.
DEFAULT_TEMPLATE_TOKENS = 1850
DEFAULT_EXTRACT_COMPLETION = 1118
DEFAULT_REPORT_PROMPT = 2522
DEFAULT_REPORT_COMPLETION = 592
# summarize_descriptions: one call per entity/relationship with more than one description.
# Measured on the 372-ad corpus: 1460 calls (3.9 per document), 903 prompt / 541 completion each.
DEFAULT_SUMMARIZE_PER_DOC = 3.9
DEFAULT_SUMMARIZE_PROMPT = 903
DEFAULT_SUMMARIZE_COMPLETION = 541
# Embedding tokens measured on the 372-ad run: 1,978,073 tokens / 289,351 tokens in the
# TextUnits = 6.836 (entity descriptions, community reports and text units are all embedded).
DEFAULT_EMBEDDING_FACTOR = 6.836
# Heuristic for the community reports: 0.8-4.5 per document (the 372-ad run produced 1561
# communities on 372 documents, 4.2 per document).
DEFAULT_REPORTS_PER_DOC = (0.8, 4.5)
# Measured average seconds per call with concurrency 8 (3.6 s) on the same smoke run.
DEFAULT_SECONDS_PER_CALL = 3.6


@dataclass
class EstimateConfig:
    chunk_size: int = 1200
    chunk_overlap: int = 100
    encoding: str = "o200k_base"
    gleanings: int = 1
    template_tokens: int = DEFAULT_TEMPLATE_TOKENS
    extract_completion_tokens: int = DEFAULT_EXTRACT_COMPLETION
    report_prompt_tokens: int = DEFAULT_REPORT_PROMPT
    report_completion_tokens: int = DEFAULT_REPORT_COMPLETION
    summarize_per_doc: float = DEFAULT_SUMMARIZE_PER_DOC
    summarize_prompt_tokens: int = DEFAULT_SUMMARIZE_PROMPT
    summarize_completion_tokens: int = DEFAULT_SUMMARIZE_COMPLETION
    embedding_factor: float = DEFAULT_EMBEDDING_FACTOR
    reports_low: int | None = None
    reports_high: int | None = None
    reports_per_doc_low: float = DEFAULT_REPORTS_PER_DOC[0]
    reports_per_doc_high: float = DEFAULT_REPORTS_PER_DOC[1]
    price_prompt_per_m: float = 0.02
    price_completion_per_m: float = 0.10
    price_embedding_per_m: float = 0.01
    seconds_per_call: float = DEFAULT_SECONDS_PER_CALL
    concurrency: int = 8
    fields: list[str] = field(default_factory=list)


def read_documents(input_dir: Path, pattern: str = "*.txt") -> list[str]:
    """Read the text files of a GraphRAG `input/` folder, sorted by name."""
    paths = sorted(p for p in input_dir.glob(pattern) if p.is_file())
    if not paths:
        raise FileNotFoundError(f"nessun file {pattern} in {input_dir}")
    return [p.read_text(encoding="utf-8") for p in paths]


def split_token_sizes(tokens: int, chunk_size: int, overlap: int) -> list[int]:
    """Token counts of the chunks TokenChunker would produce for a document of `tokens` tokens."""
    if chunk_size <= 0:
        raise ValueError("chunk_size deve essere positivo")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("chunk_overlap deve stare tra 0 e chunk_size-1")
    if tokens == 0:
        return [0]
    sizes: list[int] = []
    start = 0
    while start < tokens:
        end = min(start + chunk_size, tokens)
        sizes.append(end - start)
        if end == tokens:
            break
        start += chunk_size - overlap
    return sizes


def estimate(documents: list[str], config: EstimateConfig) -> dict:
    """Return the full estimate for the given documents and configuration."""
    encoding = tiktoken.get_encoding(config.encoding)
    token_counts = [len(encoding.encode(text)) for text in documents]
    units: list[int] = []
    for n in token_counts:
        units.extend(split_token_sizes(n, config.chunk_size, config.chunk_overlap))

    n_units = len(units)
    tokens_in_units = sum(units)
    calls_per_unit = 1 + config.gleanings
    extract_calls = n_units * calls_per_unit

    # First call: template + chunk. Gleaning call: template + chunk + previous answer.
    extract_prompt_tokens = 0
    for size in units:
        base = config.template_tokens + size
        extract_prompt_tokens += base
        extract_prompt_tokens += config.gleanings * (base + config.extract_completion_tokens)
    extract_completion_tokens = extract_calls * config.extract_completion_tokens

    low = config.reports_low if config.reports_low is not None else round(len(documents) * config.reports_per_doc_low)
    high = config.reports_high if config.reports_high is not None else round(len(documents) * config.reports_per_doc_high)
    if low > high:
        low, high = high, low
    embedding_tokens = round(tokens_in_units * config.embedding_factor)
    summarize_calls = round(len(documents) * config.summarize_per_doc)

    def arm(reports: int) -> dict:
        prompt = (extract_prompt_tokens
                  + summarize_calls * config.summarize_prompt_tokens
                  + reports * config.report_prompt_tokens)
        completion = (extract_completion_tokens
                      + summarize_calls * config.summarize_completion_tokens
                      + reports * config.report_completion_tokens)
        cost = (
            prompt * config.price_prompt_per_m / 1e6
            + completion * config.price_completion_per_m / 1e6
            + embedding_tokens * config.price_embedding_per_m / 1e6
        )
        calls = extract_calls + summarize_calls + reports + 2  # +2: connectivity preflight
        return {
            "reports": reports,
            "llm_calls": calls,
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "cost_usd": round(cost, 4),
            "wall_minutes": round(calls / config.concurrency * config.seconds_per_call / 60, 1),
        }

    return {
        "documents": len(documents),
        "chars": sum(len(t) for t in documents),
        "tokens": sum(token_counts),
        "chars_per_token": round(sum(len(t) for t in documents) / max(1, sum(token_counts)), 2),
        "text_units": n_units,
        "tokens_in_units": tokens_in_units,
        "extract_calls": extract_calls,
        "extract_prompt_tokens": extract_prompt_tokens,
        "extract_completion_tokens": extract_completion_tokens,
        "summarize_calls": summarize_calls,
        "embedding_tokens": embedding_tokens,
        "low": arm(low),
        "high": arm(high),
        "config": asdict(config),
    }
