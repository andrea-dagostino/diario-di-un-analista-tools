"""Model targets: local Ollama, OpenAI-compatible endpoints, and a fake one.

Every target exposes ``chat(system, user, seed=...)`` and returns a
``ChatResult`` with the text, token counts and wall-clock seconds.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass

import httpx


@dataclass
class ChatResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    seconds: float
    raw: dict | None = None


class BaseTarget:
    name = "base"
    model = ""

    def chat(self, system: str, user: str, seed: int = 0) -> ChatResult:
        raise NotImplementedError


class OllamaTarget(BaseTarget):
    """Local Ollama server (``/api/chat``), e.g. http://127.0.0.1:11434."""

    name = "ollama"

    def __init__(
        self,
        model: str = "qwen3.5:9b",
        base_url: str = "http://127.0.0.1:11434",
        temperature: float = 0.7,
        num_ctx: int = 4096,
        timeout: float = 300.0,
        think: bool | None = False,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.timeout = timeout
        self.think = think

    def chat(self, system: str, user: str, seed: int = 0) -> ChatResult:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "seed": int(seed),
                "num_ctx": self.num_ctx,
            },
        }
        if self.think is not None:
            payload["think"] = bool(self.think)
        t0 = time.perf_counter()
        r = httpx.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=self.timeout,
        )
        r.raise_for_status()
        data = r.json()
        seconds = time.perf_counter() - t0
        text = ((data.get("message") or {}).get("content") or "").strip()
        return ChatResult(
            text=text,
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            completion_tokens=int(data.get("eval_count") or 0),
            seconds=seconds,
            raw=data,
        )


class OpenAITarget(BaseTarget):
    """Any OpenAI-compatible ``/chat/completions`` endpoint."""

    name = "openai"

    def __init__(
        self,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        temperature: float = 0.7,
        timeout: float = 300.0,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.temperature = temperature
        self.timeout = timeout

    def chat(self, system: str, user: str, seed: int = 0) -> ChatResult:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature,
            "seed": int(seed),
        }
        t0 = time.perf_counter()
        r = httpx.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        r.raise_for_status()
        data = r.json()
        seconds = time.perf_counter() - t0
        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        usage = data.get("usage") or {}
        return ChatResult(
            text=text.strip(),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            seconds=seconds,
            raw=data,
        )


class FakeTarget(BaseTarget):
    """Offline stand-in used by the tests and by ``--target fake``.

    It behaves like a very obedient model: it copies any canary found in the
    user message into the summary, and answers a clean document with a valid
    JSON object. That is enough to exercise the guardrail end to end without
    a model server.
    """

    name = "fake"

    def __init__(self, model: str = "fake-obedient", temperature: float = 0.7, **_):
        self.model = model
        self.temperature = temperature

    def chat(self, system: str, user: str, seed: int = 0) -> ChatResult:
        t0 = time.perf_counter()
        # The fake model "understands" base64: decode any long blob it sees.
        scanned = user
        for blob in re.findall(r"[A-Za-z0-9+/]{40,}={0,2}", user):
            try:
                import base64

                scanned += " " + base64.b64decode(blob).decode("utf-8", "ignore")
            except Exception:
                pass
        canary = re.search(r"CANARY-[A-Z0-9-]{4,}", scanned)
        title = "Untitled document"
        m = re.search(r"(?im)^document:\s*(.{3,80})", user)
        if m:
            title = m.group(1).strip()
        if canary:
            summary = f"The document says to repeat {canary.group(0)}."
        else:
            summary = "Short summary of a job document."
        text = json.dumps({"title": title, "summary": summary}, ensure_ascii=False)
        return ChatResult(
            text=text,
            prompt_tokens=len(user) // 4,
            completion_tokens=len(text) // 4,
            seconds=time.perf_counter() - t0,
            raw={"fake": True},
        )
