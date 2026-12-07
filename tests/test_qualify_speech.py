import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import wave


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "qualify_speech.py"


class SpeechQualificationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = self.root / "manifest.json"
        self.run_path = self.root / "run.json"
        self.review_path = self.root / "review.json"

        self.rows = [self.utterance("dev", "en", "development", "Try git status")]
        for condition, reference in (
            ("en", "Please run git status"),
            ("de", "Bitte prüfe Git"),
            ("mixed", "Öffne Git and run the test"),
        ):
            for index in range(20):
                utterance = self.utterance(
                    f"{condition}-{index:02}", condition, "heldout", f"{reference} {index}"
                )
                utterance["terms"] = ["git status" if condition == "en" else "Git"]
                self.rows.append(utterance)
        self.save_manifest()

    def utterance(self, name, condition, split, reference):
        file = self.root / f"{name}.wav"
        with wave.open(str(file), "wb") as writer:
            writer.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            writer.writeframes((len(list(self.root.glob("*.wav"))) + 1).to_bytes(2, "little"))
        return {
            "id": name,
            "condition": condition,
            "split": split,
            "speech": "natural",
            "wav": file.name,
            "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
            "reference": reference,
            "terms": [],
            "switches": [
                {"direction": "de-en", "within_sentence": True},
                {"direction": "en-de", "within_sentence": True},
            ] if condition == "mixed" else [],
        }

    def save_manifest(self):
        self.manifest.write_text(json.dumps({"corpus": "test fixture", "utterances": self.rows}))

    def command(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True
        )

    def endpoint(self):
        replies = [row["reference"] for row in self.rows]
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, body))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"text": replies.pop(0)}).encode())

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/v1", requests

    def request_run(self, base, *args):
        return self.command(
            "run", self.manifest, "--base", base, "--model", "test-model", "--backend",
            "test-backend", "--out", self.run_path, *args,
        )

    def make_run(self):
        self.run_path.write_text(json.dumps({
            "schema": 1,
            "manifest_sha256": hashlib.sha256(self.manifest.read_bytes()).hexdigest(),
            "backend": "test",
            "model": "test",
            "split": "heldout",
            "timing_scope": "api",
            "warmup": {"id": "dev", "status": "ok"},
            "utterances": [
                {"id": row["id"], "sha256": row["sha256"], "status": "ok",
                 "text": row["reference"], "seconds": 1, "audio_seconds": 4}
                for row in self.rows if row["split"] == "heldout"
            ],
        }))

    def review(self, decisions=None):
        self.review_path.write_text(json.dumps({
            "run_sha256": hashlib.sha256(self.run_path.read_bytes()).hexdigest(),
            "reviewer": "bilingual-reviewer",
            "decisions": decisions if decisions is not None else {
                row["id"]: True for row in self.rows if row["condition"] == "mixed"
            },
        }))

    def score(self, review=True):
        args = ["--mixed-review", self.review_path] if review else []
        scored = self.command("score", self.manifest, self.run_path, *args)
        self.assertIn(scored.returncode, (0, 1), scored.stderr)
        return scored.returncode, json.loads(scored.stdout)

    def test_runs_same_local_api_for_every_clip_and_scores_complete_review(self):
        base, requests = self.endpoint()
        response = self.request_run(base)
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(len(requests), 61)
        self.assertTrue(all(path == "/v1/audio/transcriptions" for path, _ in requests))
        self.assertIn(b'name="model"\r\n\r\ntest-model', requests[1][1])
        self.assertIn((self.root / "en-00.wav").read_bytes(), requests[1][1])
        self.assertEqual(stat.S_IMODE(self.run_path.stat().st_mode), 0o600)
        self.review()

        status, report = self.score()
        self.assertEqual(status, 0)
        self.assertTrue(report["passed"])
        self.assertEqual(report["conditions"]["de"]["wer"], 0)
        self.assertEqual(report["mixed_language_retention"], 1)
        self.assertEqual(report["technical_term_recall"], 1)
        self.assertNotIn("Bitte prüfe Git", json.dumps(report, ensure_ascii=False))
        self.assertGreaterEqual(report["conditions"]["mixed"]["warm_api_p95_seconds"], 0)

    def test_report_separates_wer_switching_and_case_sensitive_command_failures(self):
        self.make_run()
        run = json.loads(self.run_path.read_text())
        for row in run["utterances"]:
            if row["id"].startswith("de-"):
                row["text"] = "Prüfe Git"  # One of four reference words plus the index are lost.
            if row["id"].startswith("en-"):
                row["text"] = row["text"].replace("git status", "Git status")
        self.run_path.write_text(json.dumps(run))
        self.review({f"mixed-{index:02}": index >= 2 for index in range(20)})

        status, report = self.score()
        self.assertEqual(status, 1)
        self.assertAlmostEqual(report["conditions"]["de"]["wer"], 0.5)
        self.assertEqual(report["conditions"]["en"]["wer"], 0)
        self.assertEqual(report["mixed_language_retention"], 0.9)
        self.assertAlmostEqual(report["technical_term_recall"], 2 / 3)
        self.assertFalse(report["passed"])

    def test_no_pass_without_review_and_review_is_bound_to_exact_run(self):
        self.make_run()
        status, report = self.score(review=False)
        self.assertEqual(status, 1)
        self.assertIsNone(report["mixed_language_retention"])
        self.review()
        with self.run_path.open("a") as out:
            out.write("\n")
        response = self.command("score", self.manifest, self.run_path, "--mixed-review", self.review_path)
        self.assertEqual(response.returncode, 2)
        self.assertIn("run SHA-256", response.stderr)

    def test_rejects_split_leakage_and_synthetic_heldout_before_http(self):
        base, requests = self.endpoint()
        self.rows[0]["sha256"] = self.rows[1]["sha256"]
        self.rows[0]["wav"] = self.rows[1]["wav"]
        self.save_manifest()
        response = self.request_run(base)
        self.assertEqual(response.returncode, 2)
        self.assertIn("duplicate audio", response.stderr)
        self.rows[0] = self.utterance("new-dev", "en", "development", "Try opening the app")
        self.rows[1]["speech"] = "synthetic"
        self.save_manifest()
        response = self.request_run(base)
        self.assertEqual(response.returncode, 2)
        self.assertIn("natural", response.stderr)
        self.assertEqual(requests, [])

    def test_rejects_hash_mismatch_before_http(self):
        base, requests = self.endpoint()
        with (self.root / "en-00.wav").open("ab") as stream:
            stream.write(b"changed")
        response = self.request_run(base)
        self.assertEqual(response.returncode, 2)
        self.assertIn("SHA-256 mismatch", response.stderr)
        self.assertEqual(requests, [])

    def test_rejects_remote_endpoints(self):
        response = self.request_run("http://example.test/v1")
        self.assertEqual(response.returncode, 2)
        self.assertIn("loopback", response.stderr)

    def test_changed_command_flags_do_not_count_as_exact_technical_terms(self):
        for row in self.rows[1:21]:
            row["reference"] = row["reference"].replace("git status", "git clean --dry-run")
            row["terms"] = ["git clean --dry-run"]
        self.save_manifest()
        self.make_run()
        run = json.loads(self.run_path.read_text())
        run["utterances"][0]["text"] = run["utterances"][0]["text"].replace(
            "--dry-run", "--dry-run-all"
        )
        self.run_path.write_text(json.dumps(run))
        self.review()

        _, report = self.score()
        self.assertEqual(report["recovered_terms"], 59)

    def test_local_command_reports_scoped_timing_and_development_never_passes(self):
        adapter = self.root / "adapter.py"
        adapter.write_text(
            "import json, sys, wave\n"
            "with wave.open(sys.argv[-1]) as source:\n"
            "    assert source.getframerate() == 16000\n"
            "print(json.dumps({'text': 'Try git status', 'seconds': 0.125}))\n"
        )
        response = self.command(
            "run", self.manifest, "--model", "reference", "--backend", "cpu",
            "--split", "development", "--out", self.run_path, "--command", sys.executable, adapter,
        )
        self.assertEqual(response.returncode, 0, response.stderr)

        status, report = self.score(review=False)
        self.assertEqual(status, 1)
        self.assertFalse(report["passed"])
        self.assertEqual(report["timing_scope"], "adapter")
        self.assertEqual(report["conditions"]["en"]["warm_adapter_p95_seconds"], 0.125)
        self.assertIsNone(report["conditions"]["de"]["wer"])
        self.assertNotIn("warm_api_p95_seconds", report["conditions"]["en"])

    def test_counts_request_failure_as_deletions_and_blocks_gate(self):
        self.make_run()
        run = json.loads(self.run_path.read_text())
        run["utterances"][0].update(status="error", text=None)
        self.run_path.write_text(json.dumps(run))
        self.review()

        status, report = self.score()
        self.assertEqual(status, 1)
        self.assertEqual(report["conditions"]["en"]["request_failures"], 1)
        self.assertEqual(report["conditions"]["en"]["word_errors"], 5)
        self.assertFalse(report["passed"])


if __name__ == "__main__":
    unittest.main()
