"""Minimal OpenAI-compatible streaming client with TTFT measurement (stdlib only)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request


def build_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/chat/completions"


def chat_stream(
    base_url: str,
    model: str,
    prompt: str,
    max_tokens: int,
    temperature: float,
    timeout_s: float,
    api_key: str | None = None,
) -> dict:
    """Send one streaming chat request and measure TTFT and tokens.

    Returns a dict: ok, tokens, ttft_s, elapsed_s, error.
    TTFT is the time from request start to the first non-empty content delta.
    Token count is the server-reported usage when present, otherwise the number
    of non-empty content deltas (one per generated token on the tested servers).
    """
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(build_url(base_url), data=data, headers=headers, method="POST")

    start = time.perf_counter()
    first_token_at = None
    deltas = 0
    usage_tokens = None
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                body = line[len("data:"):].strip()
                if body == "[DONE]":
                    break
                try:
                    chunk = json.loads(body)
                except json.JSONDecodeError:
                    continue
                usage = chunk.get("usage")
                if isinstance(usage, dict) and usage.get("completion_tokens") is not None:
                    usage_tokens = int(usage["completion_tokens"])
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    content = delta.get("content")
                    if content:
                        if first_token_at is None:
                            first_token_at = time.perf_counter()
                        deltas += 1
        elapsed = time.perf_counter() - start
        tokens = usage_tokens if usage_tokens is not None else deltas
        if first_token_at is None:
            return {"ok": False, "tokens": tokens, "ttft_s": None, "elapsed_s": elapsed,
                    "error": "no content delta in stream"}
        return {
            "ok": True,
            "tokens": tokens,
            "ttft_s": first_token_at - start,
            "elapsed_s": elapsed,
            "error": None,
        }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:400]
        return {"ok": False, "tokens": 0, "ttft_s": None,
                "elapsed_s": time.perf_counter() - start,
                "error": f"HTTP {exc.code}: {body}"}
    except Exception as exc:  # noqa: BLE001 - recorded as a failed request
        return {"ok": False, "tokens": 0, "ttft_s": None,
                "elapsed_s": time.perf_counter() - start,
                "error": f"{type(exc).__name__}: {exc}"}


def chat_once(
    base_url: str,
    model: str,
    prompt: str,
    max_tokens: int,
    temperature: float,
    timeout_s: float,
    api_key: str | None = None,
) -> dict:
    """Send one non-streaming chat request (used for warmup)."""
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(build_url(base_url), data=data, headers=headers, method="POST")
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            body = json.loads(response.read().decode("utf-8"))
        elapsed = time.perf_counter() - start
        tokens = (body.get("usage") or {}).get("completion_tokens")
        return {"ok": True, "tokens": tokens, "elapsed_s": elapsed, "error": None}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "tokens": None, "elapsed_s": time.perf_counter() - start,
                "error": f"{type(exc).__name__}: {exc}"}
