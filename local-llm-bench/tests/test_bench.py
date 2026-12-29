"""Tests for local-llm-bench against a local mock OpenAI-compatible server."""

from __future__ import annotations

import csv
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from local_llm_bench.cli import main

STATE = {"active": 0, "peak_active": 0}
LOCK = threading.Lock()


class MockHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # silence test output
        return

    def do_POST(self):
        length = int(self.headers.get(" Content-Length".strip()) or 0)
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        if payload["model"] == "fail":
            body = b'{"error": "boom"}'
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        tokens = min(int(payload.get("max_tokens", 4)), 4)
        if not payload.get("stream"):
            time.sleep(0.01)
            body = json.dumps({
                "choices": [{"message": {"role": "assistant", "content": "x" * tokens}}],
                "usage": {"completion_tokens": tokens},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        with LOCK:
            STATE["active"] += 1
            STATE["peak_active"] = max(STATE["peak_active"], STATE["active"])
        try:
            for index in range(tokens):
                time.sleep(0.04)
                chunk = {
                    "choices": [{"index": 0, "delta": {"content": f"t{index} "}}],
                    "usage": None,
                }
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
                self.wfile.flush()
            usage_chunk = {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": tokens}}
            self.wfile.write(f"data: {json.dumps(usage_chunk)}\n\n".encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        finally:
            with LOCK:
                STATE["active"] -= 1


@pytest.fixture()
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    with LOCK:
        STATE["active"] = 0
        STATE["peak_active"] = 0
    yield f"http://127.0.0.1:{httpd.server_address[1]}/v1"
    httpd.shutdown()
    httpd.server_close()


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_grid_rows_and_metrics(server, tmp_path):
    out = tmp_path / "out.csv"
    json_out = tmp_path / "out.json"
    exit_code = main([
        "--base-url", server, "--model", "mock", "--concurrency", "1,4",
        "--requests", "2", "--repeats", "2", "--max-tokens", "4",
        "--no-vram", "--out", str(out), "--json-out", str(json_out),
    ])
    assert exit_code == 0
    rows = read_csv(out)
    assert len(rows) == 4
    for row in rows:
        assert int(row["completed"]) == 2
        assert int(row["failed"]) == 0
        assert int(row["total_tokens"]) == 8
        assert float(row["agg_tok_s"]) > 0
        assert float(row["ttft_median_s"]) > 0
        assert float(row["ttft_max_s"]) >= float(row["ttft_median_s"])
        assert float(row["per_req_tok_s_median"]) > 0
        assert row["vram_peak_gb"] == ""
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["meta"]["model"] == "mock"
    assert len(payload["samples"]) == 4
    assert payload["samples"]["r1_c4"][0]["tokens"] == 4


def test_concurrency_actually_parallel(server, tmp_path):
    out = tmp_path / "out.csv"
    assert main([
        "--base-url", server, "--model", "mock", "--concurrency", "4",
        "--requests", "4", "--max-tokens", "4", "--no-vram", "--out", str(out),
    ]) == 0
    assert STATE["peak_active"] >= 2


def test_prompt_file_cycles(server, tmp_path):
    prompt_file = tmp_path / "prompts.txt"
    prompt_file.write_text("uno\ndue\ntre\n", encoding="utf-8")
    out = tmp_path / "out.csv"
    assert main([
        "--base-url", server, "--model", "mock", "--concurrency", "1",
        "--requests", "5", "--max-tokens", "2", "--prompt-file", str(prompt_file),
        "--no-vram", "--out", str(out),
    ]) == 0
    rows = read_csv(out)
    assert rows[0]["total_tokens"] == "10"


def test_failed_requests_reported(server, tmp_path):
    out = tmp_path / "out.csv"
    exit_code = main([
        "--base-url", server, "--model", "fail", "--concurrency", "1",
        "--requests", "1", "--max-tokens", "2", "--no-vram", "--out", str(out),
    ])
    assert exit_code == 2
    rows = read_csv(out)
    assert rows[0]["completed"] == "0"
    assert rows[0]["failed"] == "1"
    assert "HTTP 500" in rows[0]["error_sample"]


def test_warmup_not_measured(server, tmp_path):
    out = tmp_path / "out.csv"
    assert main([
        "--base-url", server, "--model", "mock", "--concurrency", "1",
        "--requests", "1", "--max-tokens", "3", "--warmup", "--no-vram", "--out", str(out),
    ]) == 0
    rows = read_csv(out)
    assert len(rows) == 1
    assert rows[0]["total_tokens"] == "3"
