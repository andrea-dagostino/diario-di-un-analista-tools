"""Client for a local Ollama model. Remote hosts and cloud models are refused: seeds must not leave the machine."""

import json
import os
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import ollama

from private_synthetic_data.errors import SynthError

DEFAULT_MODEL = "qwen3.5:9b"
DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_NUM_CTX = 8192
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass
class Reply:
    text: str
    prompt_tokens: int
    output_tokens: int


class LocalModel:
    """A local Ollama model with a fixed context window."""

    def __init__(self) -> None:
        self.model = os.environ.get("PRIVATE_SYNTH_MODEL", DEFAULT_MODEL)
        self.host = os.environ.get("OLLAMA_HOST", DEFAULT_HOST)
        if "://" not in self.host:
            self.host = f"http://{self.host}"
        self.num_ctx = int(os.environ.get("PRIVATE_SYNTH_NUM_CTX", DEFAULT_NUM_CTX))
        self.log_path = os.environ.get("PRIVATE_SYNTH_LOG")
        allow_remote = os.environ.get("PRIVATE_SYNTH_ALLOW_REMOTE") == "1"
        hostname = urlparse(self.host).hostname or ""
        if hostname not in LOCAL_HOSTS and not allow_remote:
            raise SynthError(
                f"Ollama answers on {hostname}, which is not this computer: the seeds would leave the machine. "
                "Set PRIVATE_SYNTH_ALLOW_REMOTE=1 only if that is really what you want."
            )
        if "cloud" in self.model.lower() and not allow_remote:
            raise SynthError(
                f"{self.model} is an Ollama cloud model: the seeds would be sent to a remote server. Use a local model."
            )
        self.client = ollama.Client(host=self.host, timeout=900)

    def ask(self, tool: str, system: str, user: str, schema: dict, temperature: float, seed: int) -> Reply:
        """One request whose answer is JSON that follows the schema."""
        started = time.perf_counter()
        try:
            response = self.client.chat(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                format=schema,
                think=False,
                options={"num_ctx": self.num_ctx, "temperature": temperature, "seed": seed},
            )
        except ollama.ResponseError as error:
            if error.status_code == 404:
                raise SynthError(f"Model {self.model} is not installed. Pull it with: ollama pull {self.model}") from error
            raise SynthError(f"Ollama returned an error (status {error.status_code}).") from error
        except (ConnectionError, OSError) as error:
            raise SynthError(f"Ollama is not answering on {self.host}. Start it with: ollama serve") from error
        reply = Reply(
            text=response.message.content or "",
            prompt_tokens=response.prompt_eval_count or 0,
            output_tokens=response.eval_count or 0,
        )
        self._log(tool, reply, time.perf_counter() - started)
        return reply

    def _log(self, tool: str, reply: Reply, seconds: float) -> None:
        """If PRIVATE_SYNTH_LOG is set, append one JSON line per call (timing and tokens only, never text)."""
        if not self.log_path:
            return
        row = {
            "tool": tool,
            "model": self.model,
            "prompt_tokens": reply.prompt_tokens,
            "output_tokens": reply.output_tokens,
            "seconds": round(seconds, 2),
        }
        with open(self.log_path, "a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(row) + "\n")
