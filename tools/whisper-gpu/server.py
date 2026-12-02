"""Tamlil's GPU helper: runs Tamlil's own transcribe.py on an NVIDIA card for a worker elsewhere.

POST /transcribe?lang=he&prompt=...&ext=.webm with the audio file as the body, and two headers from
the worker: X-Tamlil-Code (sha256 of its transcribe.py) and X-Tamlil-Settings (beam and model names).
A job whose code differs from this copy is refused with 409, so the worker transcribes it itself.
The answer is one JSON line per step: {"progress": 0.42} as it goes, then
{"segments": [...], "lang": "he", "model": "..."} or {"error": "..."}.
GET /health answers {"ok": true, "code": "...", "busy": false}.

One job at a time on the card; others wait their turn.
"""

import json
import re
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from tamlil import config, transcribe

CARD = threading.Lock()
MAX_BYTES = 2 * 1024**3
MODEL_NAME = re.compile(r"^[\w.-]+(/[\w.-]+)?$")


def apply(settings: dict) -> None:
    """Use the worker's beam and models for this job."""
    beam, model, model_he = int(settings["beam"]), settings["model"], settings["model_he"]
    if not (1 <= beam <= 10 and MODEL_NAME.match(model) and MODEL_NAME.match(model_he)):
        raise ValueError("unexpected settings")
    config.WHISPER_BEAM, config.WHISPER_MODEL, config.WHISPER_MODEL_HE = beam, model, model_he


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"     # the answer streams until the connection closes

    def answer(self, status: int, obj: dict) -> None:
        body = (json.dumps(obj) + "\n").encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urlparse(self.path).path == "/health":
            return self.answer(200, {"ok": True, "code": transcribe.CODE, "busy": CARD.locked()})
        self.answer(404, {"error": "not found"})

    def do_POST(self):
        url = urlparse(self.path)
        if url.path != "/transcribe":
            return self.answer(404, {"error": "not found"})
        if self.headers.get("X-Tamlil-Code") != transcribe.CODE:
            return self.answer(409, {"error": "this helper runs a different transcribe.py: redeploy it"})
        try:
            settings = json.loads(self.headers.get("X-Tamlil-Settings") or "")
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.answer(400, {"error": "bad headers"})
        if not 0 < size <= MAX_BYTES:
            return self.answer(400, {"error": "no audio, or too much"})
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        ext = q.get("ext", "") if re.fullmatch(r"\.\w{1,5}", q.get("ext", "")) else ""

        with tempfile.NamedTemporaryFile(suffix=ext) as f:
            left = size
            while left:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    return
                f.write(chunk)
                left -= len(chunk)
            f.flush()

            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            last = [0.0]

            def line(obj):
                self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())
                self.wfile.flush()

            def progress(frac):
                if time.time() - last[0] >= 2:
                    last[0] = time.time()
                    line({"progress": round(frac, 3)})

            with CARD:
                started = time.time()
                try:
                    apply(settings)
                    segments, lang, model = transcribe._here(f.name, q.get("lang") or None,
                                                             q.get("prompt", ""), progress)
                    line({"segments": segments, "lang": lang, "model": model})
                    self.log_message("done %s: %d lines in %.0f s", lang, len(segments), time.time() - started)
                except (BrokenPipeError, ConnectionResetError):
                    self.log_message("the worker hung up; job dropped")
                except Exception as e:      # tell the worker, which then does it itself
                    traceback.print_exc()
                    try:
                        line({"error": f"{type(e).__name__}: {e}"})
                    except OSError:
                        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8765), Handler).serve_forever()
