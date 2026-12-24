#!/usr/bin/env python3
"""Mock LLM server for giant-switchyard (Phase 1).

Endpoints:
  POST /v1/chat/completions  - OpenAI-compatible, supports stream=true (SSE)
  GET  /healthz              - liveness

Env / query knobs:
  PORT (int, default 9001)
  FIRST_TOKEN_DELAY_MS (int, default 200)
  CHUNK_DELAY_MS (int, default 50)
  FAIL_RATE  (0..1, default 0)  - return 429/500 randomly
  TIMEOUT_RATE (0..1, default 0) - sleep instead of replying
  BREAK_RATE (0..1, default 0)  - cut the stream mid-way
"""
import json
import os
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "9001"))
FIRST_TOKEN_DELAY_MS = int(os.environ.get("FIRST_TOKEN_DELAY_MS", "200"))
CHUNK_DELAY_MS = int(os.environ.get("CHUNK_DELAY_MS", "50"))
FAIL_RATE = float(os.environ.get("FAIL_RATE", "0"))
TIMEOUT_RATE = float(os.environ.get("TIMEOUT_RATE", "0"))
BREAK_RATE = float(os.environ.get("BREAK_RATE", "0"))

WORDS = "the quick brown fox jumps over lazy dog".split()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep stdout quiet
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            self._json(200, {"ok": True})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self._json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            req = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "bad json"})
            return

        # fault injection: timeout / error
        if random.random() < TIMEOUT_RATE:
            time.sleep(30)
            self._json(504, {"error": "mock timeout"})
            return
        if random.random() < FAIL_RATE:
            code = random.choice([429, 500, 503])
            self._json(code, {"error": {"message": "mock injected", "code": code}})
            return

        stream = bool(req.get("stream"))
        if not stream:
            time.sleep(FIRST_TOKEN_DELAY_MS / 1000.0)
            self._json(200, {
                "id": "chatcmpl-mock",
                "object": "chat.completion",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": " ".join(WORDS)},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 12, "completion_tokens": len(WORDS)},
            })
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        time.sleep(FIRST_TOKEN_DELAY_MS / 1000.0)
        for i, w in enumerate(WORDS):
            if random.random() < BREAK_RATE:
                break
            chunk = {
                "id": "chatcmpl-mock",
                "object": "chat.completion.chunk",
                "choices": [{"index": 0, "delta": {"content": w + " "}, "finish_reason": None}],
            }
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.flush()
            time.sleep(CHUNK_DELAY_MS / 1000.0)
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"mock llm listening on :{PORT}")
    srv.serve_forever()
