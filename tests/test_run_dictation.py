from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest


LAUNCHER = Path(__file__).resolve().parents[1] / "scripts/run_dictation.sh"
MODEL = "parakeet-tdt-0.6b-v3"
FRONTEND_URL = "http://127.0.0.1:8765/v1"
NAMESPACE_TEST = os.environ.get("TEST_FEDORA_NAMESPACE") == "1"


class DictationLauncherTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        home = Path(temporary.name)
        self.runtime = home / "runtime"
        self.runtime.mkdir()
        self.data = home / "original-data"
        self.pilot = self.data / "npu-dictation/pilot"
        self.environment = dict(
            os.environ, XDG_RUNTIME_DIR=str(self.runtime), XDG_DATA_HOME=str(self.data),
            XDG_CONFIG_HOME=str(home / "original-config"),
            XDG_CACHE_HOME=str(home / "original-cache"),
            WAYLAND_DISPLAY="pilot-test-wayland",
            PULSE_SERVER="unix:/mock/pulse-native",
            DBUS_SESSION_BUS_ADDRESS="unix:path=/mock/session-bus",
        )

    def endpoint(self, *, npu=True, model=MODEL, state="loaded", redirect=False):
        requests = []
        transcriptions = []

        class Backend(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                requests.append(self.path)
                if self.path == "/healthz":
                    if redirect:
                        self.send_response(307)
                        self.send_header("Location", "/different-service")
                        self.end_headers()
                        return
                    self.response({"ok": True, "npu": npu, "loaded": 1})
                elif self.path == "/v1/models":
                    self.response({"data": [{"id": model, "state": state}]})
                else:
                    self.send_error(404)

            def do_POST(self):
                requests.append(self.path)
                transcriptions.append(self.rfile.read(int(self.headers["Content-Length"])))
                self.response({"text": "test dictation"})

            def response(self, document):
                body = json.dumps(document).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return str(server.server_port), requests, transcriptions

    def command(self, port, *args):
        return ["bash", LAUNCHER, "--backend-port", port, *args]

    def run_launcher(self, port, *args):
        return subprocess.run(
            self.command(port, *args), env=self.environment, capture_output=True,
            text=True, timeout=12,
        )

    def test_check_reports_loopback_frontend_and_model_without_profile_writes(self):
        port, requests, _ = self.endpoint()
        self.environment.update(
            http_proxy="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1",
            all_proxy="http://127.0.0.1:1", no_proxy="", NO_PROXY="",
        )
        result = self.run_launcher(port, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(FRONTEND_URL, result.stdout)
        self.assertIn(MODEL, result.stdout)
        self.assertEqual(requests, ["/healthz", "/v1/models"])
        self.assertFalse(self.pilot.exists())
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_cpu_health_blocks_launch(self):
        port, requests, _ = self.endpoint(npu=False)
        result = self.run_launcher(port, "--", "/usr/bin/printf", "executed")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("NPU", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(requests, ["/healthz"])
        self.assertFalse(self.pilot.exists())

    def test_wrong_or_unloaded_model_blocks_launch(self):
        for model, state in (("other-parakeet", "loaded"), (MODEL, "unloaded")):
            with self.subTest(model=model, state=state):
                port, requests, _ = self.endpoint(model=model, state=state)
                result = self.run_launcher(port, "--", "/usr/bin/printf", "executed")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(MODEL, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(requests, ["/healthz", "/v1/models"])
                self.assertFalse(self.pilot.exists())

    def test_rejects_redirect_and_invalid_port(self):
        port, requests, _ = self.endpoint(redirect=True)
        invalid_port = self.run_launcher("65536", "--check")
        self.assertEqual(invalid_port.returncode, 2)
        self.assertIn("port", invalid_port.stderr)
        redirected = self.run_launcher(port, "--check")
        self.assertNotEqual(redirected.returncode, 0)
        self.assertIn("/healthz", redirected.stderr)
        self.assertEqual(requests, ["/healthz"])

    @unittest.skipUnless(NAMESPACE_TEST, "set TEST_FEDORA_NAMESPACE=1 on Fedora")
    def test_forwards_audio_from_private_namespace_and_preserves_args_status(self):
        port, requests, transcriptions = self.endpoint()
        namespace = os.readlink("/proc/self/ns/net")
        frontend = r"""
import http.client
import json
import os
from pathlib import Path
import socket
import stat
import sys

parent_namespace, pilot, first, second = sys.argv[1:]
assert os.readlink("/proc/self/ns/net") != parent_namespace
assert [name for _, name in socket.if_nameindex()] == ["lo"]
[socket_path] = Path(os.environ["XDG_RUNTIME_DIR"]).glob("npu-dictation.*/asr.sock")
assert socket_path.is_socket()
assert stat.S_IMODE(socket_path.stat().st_mode) == 0o600
assert stat.S_IMODE(socket_path.parent.stat().st_mode) == 0o700
assert os.environ["WAYLAND_DISPLAY"] == "pilot-test-wayland"
assert os.environ["PULSE_SERVER"] == "unix:/mock/pulse-native"
assert os.environ["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/mock/session-bus"
for name, subdir in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                     ("XDG_CACHE_HOME", "cache")):
    expected = Path(pilot) / subdir
    assert Path(os.environ[name]) == expected
    assert stat.S_IMODE(expected.stat().st_mode) == 0o700
assert (first, second) == ("literal space", "--separate-argument")
connection = http.client.HTTPConnection("127.0.0.1", 8765, timeout=3)
connection.request("POST", "/v1/audio/transcriptions", body=b"literal\x00webm\xff")
print(json.load(connection.getresponse())["text"])
connection.close()
sys.exit(27)
"""
        result = self.run_launcher(port, "--", sys.executable, "-c", frontend, namespace,
                                   str(self.pilot), "literal space", "--separate-argument")
        self.assertEqual(result.returncode, 27, result.stderr)
        self.assertEqual(result.stdout, "test dictation\n")
        self.assertEqual(requests, ["/healthz", "/v1/models", "/v1/audio/transcriptions"])
        self.assertEqual(transcriptions, [b"literal\x00webm\xff"])
        self.assertEqual(list(self.runtime.iterdir()), [])
        self.assertFalse(Path(self.environment["XDG_CONFIG_HOME"]).exists())
        self.assertFalse(Path(self.environment["XDG_CACHE_HOME"]).exists())

    @unittest.skipUnless(NAMESPACE_TEST, "set TEST_FEDORA_NAMESPACE=1 on Fedora")
    def test_termination_cleans_run_socket(self):
        port, _, _ = self.endpoint()
        marker = self.runtime / "client-started"
        process = subprocess.Popen(
            self.command(port, "--", "/usr/bin/bash", "-c", 'touch "$1"; sleep 30', "_", marker),
            env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            deadline = time.monotonic() + 5
            while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(marker.exists(), "Frontend did not start")
            process.terminate()
            _, stderr = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 143, stderr)
            self.assertEqual(list(self.runtime.iterdir()), [marker])
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
