from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import wave

from scripts.refine_dictation import refine


class RefinementTest(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "choices": [{"finish_reason": "stop",
                         "message": {"content": '{"text":"Use build eight."}'}}],
        }
        test = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                test.route = self.path
                test.request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(test.payload).encode())

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}/v1"

    def test_sends_stateless_edit_request_and_preserves_original(self):
        raw = "Use build seven, no, I mean build eight."
        result = refine(self.base, "qwen3.5:0.8b", raw)
        self.assertEqual(self.route, "/v1/chat/completions")
        self.assertEqual(self.request["messages"][-1], {"role": "user", "content": raw})
        self.assertFalse(self.request["think"])
        prompt = self.request["messages"][0]["content"]
        for line in prompt.splitlines():
            if line.startswith("Example: "):
                self.assertIn("text", json.loads(line.split(" -> ")[1]))
        self.assertNotIn("tools", self.request)
        self.assertEqual(result["raw"], raw)
        self.assertEqual(result["proposal"], "Use build eight.")
        self.assertEqual(result["status"], "review")

    def test_audio_preview_uses_separate_asr_and_correction_endpoints(self):
        raw = "Use build seven, no, I mean build eight."
        requests = []

        class ASRHandler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                data = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, data))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"text": raw}).encode())

        server = HTTPServer(("127.0.0.1", 0), ASRHandler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "clip.wav"
            with wave.open(str(audio), "wb") as clip:
                clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                clip.writeframes(b"\0\0" * 160)
            result = subprocess.run([
                sys.executable, "-m", "scripts.refine_dictation", "--base", self.base,
                "--asr-base", f"http://127.0.0.1:{server.server_port}/v1",
                "--asr-model", "parakeet-tdt-0.6b-v3", "--audio", str(audio),
            ], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0][0], "/v1/audio/transcriptions")
            self.assertIn(b'name="model"\r\n\r\nparakeet-tdt-0.6b-v3\r\n', requests[0][1])
            self.assertIn(audio.read_bytes(), requests[0][1])

        self.assertEqual(self.route, "/v1/chat/completions")
        self.assertEqual(self.request["messages"][-1], {"role": "user", "content": raw})
        preview = json.loads(result.stdout)
        self.assertEqual(preview["raw"], raw)
        self.assertEqual(preview["proposal"], "Use build eight.")
        self.assertEqual(preview["status"], "review")

    def test_truncation_or_tool_calls_leave_the_raw_text_available(self):
        raw = "Use build seven, no, I mean build eight."
        choice = self.payload["choices"][0]
        for reason in ("length", "tool_calls"):
            with self.subTest(reason=reason):
                choice["finish_reason"] = reason
                result = refine(self.base, "qwen3.5:0.8b", raw)
                self.assertEqual(result["raw"], raw)
                self.assertIsNone(result["proposal"])
                self.assertEqual(result["status"], "error")

    def test_unchanged_response(self):
        raw = "Do not touch the branch."
        self.payload["choices"][0]["message"]["content"] = json.dumps({"text": raw})
        self.assertEqual(refine(self.base, "qwen3.5:0.8b", raw)["status"], "unchanged")

    def test_oversized_recognition_remains_available(self):
        raw = "word " * 900
        result = refine(self.base, "qwen3.5:0.8b", raw)
        self.assertEqual(result["raw"], raw)
        self.assertIsNone(result["proposal"])
        self.assertEqual(result["status"], "error")
        self.assertFalse(hasattr(self, "request"))

    def test_nonloopback_rejected(self):
        with self.assertRaisesRegex(ValueError, "loopback"):
            refine("http://192.0.2.1/v1", "model", "Use build eight.")


if __name__ == "__main__":
    unittest.main()
