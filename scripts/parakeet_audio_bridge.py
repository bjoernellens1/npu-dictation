"""Serve the macOS Parakeet worker through a local dictation API."""

import argparse
import base64
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import time

from .coreml_audio_bridge import RequestError, make_audio_server


MODEL = "parakeet-tdt-0.6b-v3"
MAX_REPLY = 256 * 1024


class Worker:
    def __init__(self, command):
        self.command = command
        self.process = None

    def ready(self):
        return self.process is not None and self.process.poll() is None

    def start(self):
        if self.ready():
            return
        self.close()
        self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        bufsize=0)
        os.set_blocking(self.process.stdin.fileno(), False)
        os.set_blocking(self.process.stdout.fileno(), False)
        try:
            if self.receive(time.monotonic() + 90).get("ready") is not True:
                raise ValueError("Parakeet did not report a loaded model")
        except (OSError, ValueError):
            self.close()
            raise

    def receive(self, deadline):
        fd = self.process.stdout.fileno()
        line = bytearray()
        while len(line) < MAX_REPLY:
            readable, _, _ = select.select([fd], [], [], max(0, deadline - time.monotonic()))
            if not readable:
                raise TimeoutError("Parakeet response timed out")
            chunk = os.read(fd, min(8192, MAX_REPLY - len(line)))
            if not chunk:
                raise ValueError("Parakeet closed its response pipe")
            line.extend(chunk)
            if b"\n" in chunk:
                response = json.loads(line.decode("utf-8"))
                if isinstance(response, dict):
                    return response
                break
        raise ValueError("Invalid Parakeet response")

    def recognize(self, pcm):
        try:
            self.start()
            payload = json.dumps({"audio": base64.b64encode(pcm).decode("ascii")}).encode() + b"\n"
            remaining = memoryview(payload)
            fd = self.process.stdin.fileno()
            deadline = time.monotonic() + 30
            while remaining:
                _, writable, _ = select.select([], [fd], [], max(0, deadline - time.monotonic()))
                if not writable:
                    raise TimeoutError("Parakeet stopped reading audio")
                remaining = remaining[os.write(fd, remaining[:4096]):]
            response = self.receive(deadline)
        except (OSError, ValueError) as error:
            self.close()
            raise RequestError(502, "The local Parakeet worker became unavailable") from error
        if isinstance(response.get("text"), str):
            return response["text"]
        raise RequestError(422, "Parakeet could not transcribe the audio")

    def close(self):
        if self.process is None:
            return
        process, self.process = self.process, None
        process.stdin.close()
        process.stdout.close()
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    worker = Worker([str(args.worker.resolve()), "--model-dir", str(args.model_dir.resolve())])

    def stop(*_):
        raise SystemExit

    signal.signal(signal.SIGTERM, stop)
    try:
        with make_audio_server(args.port, MODEL, worker.recognize, ready=worker.ready) as server:
            worker.start()
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as error:
        parser.exit(1, f"Unable to run the local Parakeet server ({error})\n")
    finally:
        worker.close()


if __name__ == "__main__":
    main()
