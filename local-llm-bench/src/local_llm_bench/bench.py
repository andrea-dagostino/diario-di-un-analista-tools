"""Measure one endpoint across concurrency levels and repeats."""

from __future__ import annotations

import csv
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from .client import chat_once, chat_stream
from .vram import VramSampler

CSV_COLUMNS = [
    "runtime", "repeat", "concurrency", "requested", "completed", "failed",
    "elapsed_s", "total_tokens", "agg_tok_s", "per_req_tok_s_median",
    "ttft_median_s", "ttft_max_s", "vram_peak_gb", "error_sample",
]


def run_level(
    label: str,
    base_url: str,
    model: str,
    prompts: list[str],
    concurrency: int,
    requests_count: int,
    repeat: int,
    max_tokens: int,
    temperature: float,
    timeout_s: float,
    api_key: str | None,
    sample_vram: bool = True,
) -> tuple[dict, list[dict]]:
    """Run one concurrency level (requests_count requests, at most concurrency in flight)."""
    sampler = VramSampler() if sample_vram else None
    start = time.perf_counter()
    if sampler:
        sampler.start()

    def one(index: int) -> dict:
        prompt = prompts[index % len(prompts)]
        return chat_stream(base_url, model, prompt, max_tokens, temperature, timeout_s, api_key)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(one, range(requests_count)))

    elapsed = time.perf_counter() - start
    if sampler:
        sampler.stop()

    ok = [r for r in results if r["ok"]]
    failed = [r for r in results if not r["ok"]]
    total_tokens = sum(r["tokens"] for r in ok)
    per_request_rates = [r["tokens"] / r["elapsed_s"] for r in ok if r["elapsed_s"] > 0]
    ttfts = [r["ttft_s"] for r in ok if r["ttft_s"] is not None]
    error_sample = next((r["error"] for r in failed if r["error"]), None)
    error_sample = error_sample[:200] if error_sample else None

    row = {
        "runtime": label,
        "repeat": repeat,
        "concurrency": concurrency,
        "requested": requests_count,
        "completed": len(ok),
        "failed": len(failed),
        "elapsed_s": round(elapsed, 3),
        "total_tokens": total_tokens,
        "agg_tok_s": round(total_tokens / elapsed, 2) if elapsed > 0 else 0.0,
        "per_req_tok_s_median": round(statistics.median(per_request_rates), 2) if per_request_rates else None,
        "ttft_median_s": round(statistics.median(ttfts), 3) if ttfts else None,
        "ttft_max_s": round(max(ttfts), 3) if ttfts else None,
        "vram_peak_gb": sampler.peak_gb if sampler else None,
        "error_sample": error_sample,
    }
    samples = [{"index": i, **r} for i, r in enumerate(results)]
    return row, samples


def run_grid(
    label: str,
    base_url: str,
    model: str,
    prompts: list[str],
    levels: list[int],
    requests_per_level: int | None,
    repeats: int,
    max_tokens: int,
    temperature: float,
    timeout_s: float,
    api_key: str | None = None,
    warmup: bool = False,
    sample_vram: bool = True,
    progress=None,
) -> dict:
    """Run every concurrency level for every repeat; return rows and raw samples."""
    rows: list[dict] = []
    samples: dict[str, list[dict]] = {}
    warmup_info = None
    if warmup:
        warmup_info = chat_once(base_url, model, prompts[0], max_tokens, temperature, timeout_s, api_key)

    for repeat in range(1, repeats + 1):
        for concurrency in levels:
            count = concurrency if requests_per_level is None else requests_per_level
            row, level_samples = run_level(
                label, base_url, model, prompts, concurrency, count, repeat,
                max_tokens, temperature, timeout_s, api_key, sample_vram,
            )
            rows.append(row)
            samples[f"r{repeat}_c{concurrency}"] = level_samples
            if progress:
                progress(row)
    return {"rows": rows, "samples": samples, "warmup": warmup_info}


def write_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in CSV_COLUMNS})


def write_json(meta: dict, result: dict, path: str) -> None:
    payload = {"meta": meta, "rows": result["rows"], "warmup": result.get("warmup"),
               "samples": result.get("samples", {})}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def format_table(rows: list[dict]) -> str:
    header = f"{'conc':>4} {'rep':>3} {'ok/req':>8} {'tok/s':>8} {'req tok/s':>9} {'TTFT med':>8} {'TTFT max':>8} {'VRAM GB':>7}"
    lines = [header, "-" * len(header)]
    def fmt(value, digits):
        return "n/a" if value is None else f"{value:.{digits}f}"

    for row in rows:
        lines.append(
            f"{row['concurrency']:>4} {row['repeat']:>3} "
            f"{str(row['completed']) + '/' + str(row['requested']):>8} "
            f"{row['agg_tok_s']:>8.2f} "
            f"{fmt(row['per_req_tok_s_median'], 2):>9} "
            f"{fmt(row['ttft_median_s'], 3):>8} "
            f"{fmt(row['ttft_max_s'], 3):>8} "
            f"{fmt(row['vram_peak_gb'], 3):>7}"
        )
    return "\n".join(lines)
