"""A fake Ollama server (only /api/chat) to test the tools without a model."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


class FakeOllama:
    """Records requests and answers with the `responder` function."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.responder = lambda request: json.dumps({"examples": []})

    def start(self) -> str:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                payload = {
                    "model": body["model"],
                    "created_at": "2026-12-16T10:00:00Z",
                    "message": {"role": "assistant", "content": fake.responder(body)},
                    "done": True,
                    "prompt_eval_count": 100,
                    "eval_count": 20,
                }
                data = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.server.server_port}"

    def stop(self) -> None:
        self.server.shutdown()


SEEDS = [
    ("My card was charged twice at the Bellagio store, order 88231", "billing"),
    ("I was billed two times for the same subscription this month", "billing"),
    ("Why is there an extra fee on my last invoice?", "billing"),
    ("The app crashes every time I open the settings page", "bug"),
    ("Login button does nothing on my phone since the update", "bug"),
    ("Export to PDF produces an empty file", "bug"),
]


@pytest.fixture
def fake_ollama(tmp_path, monkeypatch):
    fake = FakeOllama()
    host = fake.start()
    monkeypatch.setenv("OLLAMA_HOST", host)
    monkeypatch.setenv("PRIVATE_SYNTH_ROOT", str(tmp_path))
    monkeypatch.setenv("PRIVATE_SYNTH_LOG", str(tmp_path / "calls.jsonl"))
    monkeypatch.delenv("PRIVATE_SYNTH_MODEL", raising=False)
    monkeypatch.delenv("PRIVATE_SYNTH_ALLOW_REMOTE", raising=False)
    import private_synthetic_data.server as server

    monkeypatch.setattr(server, "_model", None)
    lines = ["text,label"] + [f'"{text}",{label}' for text, label in SEEDS]
    (tmp_path / "seeds.csv").write_text("\n".join(lines) + "\n")
    fake.root = tmp_path
    fake.seeds = SEEDS
    yield fake
    fake.stop()
