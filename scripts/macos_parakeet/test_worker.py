"""Exercise the worker with a synthetic mono 16 kHz PCM16 WAV on macOS."""

import argparse
import base64
import json
import signal
import statistics
import subprocess
import time
import wave


def expect(condition, message):
    if not condition:
        raise RuntimeError(message)


def receive(process):
    line = process.stdout.readline()
    expect(line.endswith(b"\n"), "worker stopped before emitting a complete response")
    return json.loads(line)


def request(process, payload):
    process.stdin.write(payload + b"\n")
    process.stdin.flush()
    return receive(process)


def deadline(*_):
    raise TimeoutError("worker protocol smoke exceeded its time limit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker")
    parser.add_argument("model_dir")
    parser.add_argument("wav")
    parser.add_argument("--expect", required=True, help="expected phrase in the synthetic clip")
    args = parser.parse_args()
    with wave.open(args.wav, "rb") as clip:
        expect((clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) == (1, 2, 16000),
               "provide a 16 kHz mono PCM16 WAV")
        audio = base64.b64encode(clip.readframes(clip.getnframes())).decode("ascii")
    payload = json.dumps({"audio": audio}).encode()

    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(90)
    process = subprocess.Popen([args.worker, "--model-dir", args.model_dir], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE)
    try:
        expect(receive(process) == {"ready": True}, "missing startup readiness JSON")
        bad_requests = (b"{", b'{"audio":"wrong!"}', b'{"audio":"AQ=="}',
                        b'{"audio":""}', b" " * (2_560_000 + 129))
        for invalid in bad_requests:
            rejected = request(process, invalid)
            expect(set(rejected) == {"error"} and bool(rejected["error"]), "invalid request was accepted")
        warmup = request(process, payload)
        expect(set(warmup) == {"text"} and args.expect in warmup["text"], "unexpected warmup transcript")
        timings = []
        for _ in range(5):
            start = time.perf_counter()
            result = request(process, payload)
            timings.append(time.perf_counter() - start)
            expect(result == warmup, "transcript changed after resetting decoder state")
        process.stdin.close()
        expect(process.wait(timeout=5) == 0, "worker returned an error after EOF")
        expect(process.stdout.read() == b"", "extra stdout outside the protocol")
        print(f"Five warmed IPC round trips, median {statistics.median(timings) * 1000:.1f} ms "
              f"(min {min(timings) * 1000:.1f}, max {max(timings) * 1000:.1f})")
    finally:
        signal.alarm(0)
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        process.stdout.close()
        process.stdin.close()


if __name__ == "__main__":
    main()
