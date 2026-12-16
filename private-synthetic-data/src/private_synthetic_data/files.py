"""Reading seed files and writing outputs, always inside one root folder."""

import csv
import fnmatch
import json
import os
from pathlib import Path

from private_synthetic_data.errors import SynthError

MAX_FILE_BYTES = 20_000_000
MAX_SEED_ROWS = 5_000
SECRET_PATTERNS = (".env", ".env.*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", ".netrc", "credentials*", "*secret*")


def get_root() -> Path:
    """The only folder the server may read from and write to."""
    raw = os.environ.get("PRIVATE_SYNTH_ROOT") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    return Path(raw).resolve()


def resolve_inside(path: str, root: Path) -> Path:
    """Resolve a path relative to the root and refuse anything outside it or that looks like a secret."""
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise SynthError(f"{path} is outside the allowed folder {root}.")
    if any(fnmatch.fnmatch(resolved.name.lower(), pattern) for pattern in SECRET_PATTERNS):
        raise SynthError(f"{resolved.name} looks like a secrets file: refused.")
    return resolved


def read_seeds(path: str, root: Path, text_column: str, label_column: str) -> list[tuple[str, str]]:
    """Read (text, label) pairs from a CSV or JSONL file. Rows with an empty text or label are skipped."""
    resolved = resolve_inside(path, root)
    if not resolved.is_file():
        raise SynthError(f"{path} does not exist or is not a file.")
    if resolved.stat().st_size > MAX_FILE_BYTES:
        raise SynthError(f"{path} is larger than {MAX_FILE_BYTES} bytes.")
    suffix = resolved.suffix.lower()
    rows: list[dict] = []
    with open(resolved, encoding="utf-8", newline="") as handle:
        if suffix == ".csv":
            reader = csv.DictReader(handle)
            missing = {text_column, label_column} - set(reader.fieldnames or [])
            if missing:
                raise SynthError(f"Missing columns in {path}: {sorted(missing)}. Available: {reader.fieldnames}.")
            rows = list(reader)
        elif suffix in (".jsonl", ".ndjson"):
            for number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as error:
                    raise SynthError(f"Line {number} of {path} is not valid JSON.") from error
        else:
            raise SynthError("Seed files must be .csv or .jsonl.")
    seeds = []
    for row in rows:
        text = str(row.get(text_column) or "").strip()
        label = str(row.get(label_column) or "").strip()
        if text and label:
            seeds.append((text, label))
    if not seeds:
        raise SynthError(f"No usable rows in {path} with columns {text_column!r} and {label_column!r}.")
    if len(seeds) > MAX_SEED_ROWS:
        raise SynthError(f"{path} has {len(seeds)} seed rows, the limit is {MAX_SEED_ROWS}.")
    return seeds


def write_csv(path: str, root: Path, rows: list[tuple[str, str]], overwrite: bool) -> Path:
    """Write text,label rows to a new CSV inside the root."""
    resolved = resolve_inside(path, root)
    if resolved.suffix.lower() != ".csv":
        raise SynthError("The output file must end in .csv.")
    if resolved.exists() and not overwrite:
        raise SynthError(f"{path} already exists. Pass overwrite=true or choose another name.")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with open(resolved, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["text", "label"])
        writer.writerows(rows)
    return resolved
