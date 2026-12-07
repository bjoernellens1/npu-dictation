import contextlib
from email import policy
from email.parser import BytesParser
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import shutil
import subprocess
import threading
import unittest
import wave

from scripts.coreml_audio_bridge import (
    MAX_AUDIO_SECONDS,
    MAX_UPLOAD_BYTES,
    PILOT_MODEL,
    make_server,
)


@contextlib.contextmanager
def running(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def wav_data(seconds=0.1):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x10" * int(16000 * seconds))
    return output.getvalue()


def multipart(audio=None, content_type="audio/wav", model=PILOT_MODEL):
    boundary = b"coreml-test-boundary"
    parts = [b'Content-Disposition: form-data; name="model"\r\n\r\n' + model.encode()]
    if audio is not None:
        parts.append(b'Content-Disposition: form-data; name="file"; filename="audio"\r\n'
                     + b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + audio)
    body = b"".join(b"--" + boundary + b"\r\n" + part + b"\r\n" for part in parts)
    return body + b"--" + boundary + b"--\r\n", {
        "Content-Type": "multipart/form-data; boundary=" + boundary.decode(),
    }


class CoreMLAudioBridgeTest(unittest.TestCase):
    def setUp(self):
        self.forwarded = []
        requests = self.forwarded

        class Backend(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append((self.path, self.headers["Content-Type"],
                                 self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"text":"A local transcript."}')

            def log_message(self, *_):
                pass

        backend_port = self.enterContext(running(HTTPServer(("127.0.0.1", 0), Backend)))
        self.port = self.enterContext(running(make_server(0, f"http://127.0.0.1:{backend_port}/v1")))

    def request(self, method="POST", body=None, headers=None, path="/v1/audio/transcriptions"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            reply = conn.getresponse()
            return reply.status, json.loads(reply.read())
        finally:
            conn.close()

    def test_refuses_remote_backend(self):
        with self.assertRaisesRegex(ValueError, "loopback"):
            make_server(0, "http://192.0.2.1:18769/v1")

    def test_malformed_and_oversize_uploads_do_not_call_backend(self):
        cases = [
            (b"not multipart", {"Content-Type": "audio/wav"}, 400),
            (*multipart(), 400),  # OpenWhispr's speech-only connection check
            (*multipart(wav_data(), model="some-other-model"), 400),
            (b"", {"Content-Length": str(MAX_UPLOAD_BYTES + 1)}, 413),
        ]
        for body, headers, expected in cases:
            with self.subTest(expected=expected, headers=headers):
                status, response = self.request(body=body, headers=headers)
                self.assertEqual(status, expected)
                self.assertIn("message", response["error"])
        self.assertEqual(self.forwarded, [])

    def test_missing_model_catalog_returns_404_for_connection_check(self):
        status, _ = self.request("GET", path="/v1/models")
        self.assertEqual(status, 404)
        self.assertEqual(self.forwarded, [])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required for conversion")
    def test_wav_and_webm_opus_forward_finite_pcm_wave(self):
        wav = wav_data()
        webm = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
             "-c:a", "libopus", "-f", "webm", "pipe:1"],
            check=True, input=wav, capture_output=True, timeout=10,
        ).stdout
        for original, content_type in ((wav, "audio/wav"), (webm, "audio/webm;codecs=opus")):
            with self.subTest(content_type=content_type):
                body, headers = multipart(original, content_type)
                self.assertEqual(self.request(body=body, headers=headers),
                                 (200, {"text": "A local transcript."}))
                path, delivered_type, raw = self.forwarded[-1]
                self.assertEqual(path, "/v1/audio/transcriptions")
                message = BytesParser(policy=policy.default).parsebytes(
                    b"Content-Type: " + delivered_type.encode() + b"\r\n\r\n" + raw
                )
                parts = {p.get_param("name", header="content-disposition"): p for p in message.iter_parts()}
                self.assertEqual(set(parts), {"file", "model"})
                self.assertEqual(parts["model"].get_payload(decode=True), PILOT_MODEL.encode())
                with wave.open(io.BytesIO(parts["file"].get_payload(decode=True)), "rb") as decoded:
                    self.assertEqual(decoded.getparams()[:3], (1, 2, 16000))
                    self.assertEqual(decoded.getnframes(), 1600)
                    self.assertEqual(len(decoded.readframes(1601)), 3200)
        self.assertEqual(len(self.forwarded), 2)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required for conversion")
    def test_overlong_and_invalid_audio_do_not_call_backend(self):
        for audio, expected in ((wav_data(MAX_AUDIO_SECONDS + 1), 413),
                                (b"RIFF\x00\x00\x00\x00WAVEgarbage", 422)):
            with self.subTest(expected=expected):
                body, headers = multipart(audio)
                self.assertEqual(self.request(body=body, headers=headers)[0], expected)
        self.assertEqual(self.forwarded, [])


if __name__ == "__main__":
    unittest.main()
