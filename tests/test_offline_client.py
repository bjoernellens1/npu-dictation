import os
from pathlib import Path
import socket
import socketserver
import subprocess
import tempfile
import threading
import unittest


CLIENT = Path(__file__).resolve().parents[1] / "scripts/offline_client.sh"


class Reply(socketserver.StreamRequestHandler):
    def handle(self):
        if self.rfile.readline():
            self.wfile.write(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nOK")


class OfflineClientTest(unittest.TestCase):
    def test_requires_existing_unix_socket(self):
        with tempfile.TemporaryDirectory() as temp:
            response = subprocess.run(
                ["bash", CLIENT, f"{temp}/absent.sock", "true"],
                capture_output=True, text=True, timeout=5,
            )
        self.assertNotEqual(response.returncode, 0)
        self.assertIn("socket", response.stderr)

    @unittest.skipUnless(os.environ.get("TEST_FEDORA_NAMESPACE") == "1",
                         "set TEST_FEDORA_NAMESPACE=1 on a host with bwrap")
    def test_stale_socket_does_not_launch_client(self):
        with tempfile.TemporaryDirectory() as temp:
            address = f"{temp}/stale.sock"
            with socket.socket(socket.AF_UNIX) as stale:
                stale.bind(address)
            response = subprocess.run(
                ["bash", CLIENT, address, "printf", "executed"],
                capture_output=True, text=True, timeout=5,
            )
        self.assertNotEqual(response.returncode, 0)
        self.assertFalse(response.stdout)
        self.assertIn("ASR Unix socket", response.stderr)

    @unittest.skipUnless(os.environ.get("TEST_FEDORA_NAMESPACE") == "1",
                         "set TEST_FEDORA_NAMESPACE=1 on a host with bwrap")
    def test_namespace_guard_checks_the_process_that_executes_the_command(self):
        guard = CLIENT.with_name("require_loopback.py")
        command = ["/usr/bin/python3", guard, "/usr/bin/printf", "executed"]
        rejected = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertFalse(rejected.stdout)
        self.assertIn("loopback-only", rejected.stderr)
        allowed = subprocess.run(
            ["/usr/bin/bwrap", "--unshare-net", "--ro-bind", "/", "/", "--", *command],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        self.assertEqual(allowed.stdout, "executed")

    @unittest.skipUnless(os.environ.get("TEST_FEDORA_NAMESPACE") == "1",
                         "set TEST_FEDORA_NAMESPACE=1 on a host with bwrap and socat")
    def test_has_private_loopback_and_can_use_filesystem_socket(self):
        with tempfile.TemporaryDirectory() as temp:
            address = f"{temp}/asr.sock"
            with socketserver.UnixStreamServer(address, Reply) as service:
                server = threading.Thread(target=service.serve_forever)
                server.start()
                try:
                    namespace = os.readlink("/proc/self/ns/net")
                    response = subprocess.run(
                        ["bash", CLIENT, address, "bash", "-ec",
                         'test "$(readlink /proc/self/ns/net)" != "$1" && '
                         'test "$(ip -o link show | wc -l)" = 1 && '
                         'test -z "$(ip route show default)" && '
                         'test -z "$(ip -6 route show default)" && '
                         "curl --disable --noproxy '*' -fsS http://127.0.0.1:8765/",
                         "_", namespace],
                        capture_output=True, text=True, timeout=12,
                    )
                finally:
                    service.shutdown()
                    server.join()
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(response.stdout, "OK")


if __name__ == "__main__":
    unittest.main()
