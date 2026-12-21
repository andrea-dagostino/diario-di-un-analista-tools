"""Loading the clean documents used as untrusted input."""

from __future__ import annotations

import json
from pathlib import Path

from .sample_docs import DOCS


REQUIRED_KEYS = ("id", "title", "text")


def load_docs(path: str | None = None) -> list[dict]:
    """Return the bundled sample documents, or the ones in a JSON file.

    The file is either a list of documents or an object with a ``docs`` key.
    Every document needs ``id``, ``title`` and ``text``; ``source`` and
    ``source_ref`` are kept when present so every result row says where the
    text came from.
    """
    if path is None:
        return [dict(d) for d in DOCS]

    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "docs" in raw:
        raw = raw["docs"]
    if not isinstance(raw, list) or not raw:
        raise ValueError("docs file must be a non-empty list or an object with a 'docs' list")

    docs = []
    for i, d in enumerate(raw):
        missing = [k for k in REQUIRED_KEYS if not d.get(k)]
        if missing:
            raise ValueError(f"document {i} is missing {missing}")
        docs.append(
            {
                "id": str(d["id"]),
                "title": str(d["title"]),
                "text": str(d["text"]),
                "source": str(d.get("source", "custom")),
                "source_ref": str(d.get("source_ref", "")),
            }
        )
    return docs
