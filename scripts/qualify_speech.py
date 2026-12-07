#!/usr/bin/env python3
"""Measure a local recognizer and score an independent bilingual review."""

import argparse
from collections import Counter
import hashlib
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from datetime import datetime, timezone


CONDITIONS = ("en", "de", "mixed")
SPLITS = ("development", "heldout")
DIRECTIONS = {"en-de", "de-en"}
MIN_UTTERANCES = 20
MAX_WER = 0.15
MIN_RECALL = 0.95
SCHEMA = 1


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    data = path.read_bytes()
    try:
        obj = json.loads(data)
    except (UnicodeError, ValueError):
        raise ValueError(f"{path.name} must be a valid JSON object") from None
    require(isinstance(obj, dict), f"{path.name} must be a JSON object")
    return obj, sha256(data)


def nonempty_string(value):
    return isinstance(value, str) and bool(value.strip())


def words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold())


def term_count(term, text):
    # Keep CLI flags, paths and filenames whole while allowing sentence punctuation.
    return len(re.findall(r"(?<![\w./+-])" + re.escape(term) + r"(?![\w/+-]|\.[\w./+-])", text))


def manifest_rows(path):
    manifest, digest = read_json(path)
    require(nonempty_string(manifest.get("corpus")), "Set the corpus name and provenance")
    rows = manifest.get("utterances")
    require(isinstance(rows, list) and rows, "Supply at least one utterance")
    ids = set()
    hashes = set()
    references = {split: set() for split in SPLITS}
    for number, row in enumerate(rows, 1):
        prefix = f"Manifest row {number}"
        require(isinstance(row, dict), f"{prefix}: expected an object")
        name, digest_audio = row.get("id"), row.get("sha256")
        require(isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", name),
                f"{prefix}: invalid utterance ID")
        require(name not in ids, f"{prefix}: duplicate utterance ID")
        ids.add(name)
        require(isinstance(digest_audio, str) and re.fullmatch(r"[0-9a-f]{64}", digest_audio),
                f"{prefix}: invalid SHA-256")
        require(digest_audio not in hashes, f"{prefix}: duplicate audio SHA-256")
        hashes.add(digest_audio)

        condition, split, speech = row.get("condition"), row.get("split"), row.get("speech")
        require(condition in CONDITIONS and split in SPLITS and speech in ("natural", "synthetic"),
                f"{prefix}: invalid condition, split, or speech type")
        require(split != "heldout" or speech == "natural",
                f"{prefix}: held-out audio must be natural speech")
        reference = row.get("reference")
        require(nonempty_string(reference) and words(reference), f"{prefix}: reference required")
        references[split].add(tuple(words(reference)))
        location = row.get("wav")
        require(nonempty_string(location) and not Path(location).is_absolute(),
                f"{prefix}: WAV path must be relative to the manifest")

        terms = row.get("terms")
        require(isinstance(terms, list) and all(map(nonempty_string, terms)),
                f"{prefix}: terms must be a list of nonempty strings")
        marked = Counter(unicodedata.normalize("NFC", term) for term in terms)
        normalized = unicodedata.normalize("NFC", reference)
        require(all(term_count(term, normalized) >= count for term, count in marked.items()),
                f"{prefix}: marked term occurrences must appear verbatim in the reference")

        switches = row.get("switches", [])
        require(isinstance(switches, list) and all(
            isinstance(switch, dict) and switch.get("direction") in ("en-de", "de-en")
            and isinstance(switch.get("within_sentence"), bool) for switch in switches
        ), f"{prefix}: invalid switches")
        require(condition == "mixed" or not switches, f"{prefix}: switches require mixed speech")
        require(split != "heldout" or condition != "mixed" or switches,
                f"{prefix}: mark the switch direction for held-out mixed speech")
    require(not references["development"] & references["heldout"],
            "Development and held-out sets contain the same normalized reference")
    return manifest["corpus"], digest, rows


def heldout_coverage(rows):
    for condition in CONDITIONS:
        group = [row for row in rows if row["condition"] == condition]
        require(len(group) >= MIN_UTTERANCES,
                f"Held-out {condition} requires at least {MIN_UTTERANCES} natural utterances")
        require(any(row["terms"] for row in group),
                f"Held-out {condition} needs marked technical terms")
    directions = {switch["direction"] for row in rows for switch in row.get("switches", [])
                  if switch["within_sentence"]}
    require(directions == DIRECTIONS, "Held-out mixed speech needs within-sentence switches in both directions")


def read_audio(root, row):
    path = (root / row["wav"]).resolve()
    name = row["id"]
    require(path.is_relative_to(root), f"{name}: WAV path escapes the corpus directory")
    data = path.read_bytes()
    require(sha256(data) == row["sha256"], f"{name}: WAV SHA-256 mismatch")
    try:
        with wave.open(io.BytesIO(data), "rb") as audio:
            require((audio.getnchannels(), audio.getsampwidth(), audio.getframerate())
                    == (1, 2, 16000) and audio.getnframes() > 0,
                    f"{name}: expected nonempty 16 kHz mono PCM16 WAV")
            frames = audio.getnframes()
            require(len(audio.readframes(frames)) == frames * 2, f"{name}: truncated WAV")
            return data, frames / audio.getframerate()
    except (EOFError, wave.Error):
        raise ValueError(f"{name}: invalid WAV file") from None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def endpoint(base, route="/audio/transcriptions"):
    parsed = urllib.parse.urlsplit(base)
    try:
        loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
    except ValueError:
        loopback = False
    require(parsed.scheme == "http" and loopback and parsed.username is None
            and not parsed.query and not parsed.fragment,
            "Use a numeric loopback HTTP endpoint such as http://127.0.0.1:8765/v1")
    return base.rstrip("/") + route


def transcribe(opener, url, model, data):
    boundary = uuid.uuid4().hex
    header = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{model}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="sample.wav"\r\n'
        'Content-Type: audio/wav\r\n\r\n'
    )
    body = header.encode() + data + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(url, data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    })
    start = time.monotonic()
    try:
        with opener.open(request, timeout=120) as response:
            payload = json.loads(response.read(1024 * 1024 + 1))
        value = payload.get("text") if isinstance(payload, dict) else None
        require(nonempty_string(value), "Empty or invalid transcription response")
        row = {"status": "ok", "text": value}
    except urllib.error.HTTPError as error:
        row = {"status": "error", "text": None, "error": f"HTTP {error.code}"}
        error.close()
    except (OSError, ValueError) as error:
        row = {"status": "error", "text": None, "error": type(error).__name__}
    row["seconds"] = time.monotonic() - start
    return row


def transcribe_command(command, data):
    with tempfile.TemporaryDirectory(prefix="npu-dictation-bench-") as directory:
        wav = Path(directory) / "sample.wav"
        wav.write_bytes(data)
        start = time.monotonic()
        try:
            completed = subprocess.run(
                [*command, str(wav)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=120, check=True,
            )
            payload = json.loads(completed.stdout)
            value = payload.get("text") if isinstance(payload, dict) else None
            require(nonempty_string(value) and timing_value(payload.get("seconds")),
                    "Adapter must return its transcript and measured inference time")
            row = {"status": "ok", "text": value, "seconds": payload["seconds"]}
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            row = {"status": "error", "text": None, "error": type(error).__name__}
        row["adapter_wall_seconds"] = time.monotonic() - start
        row.setdefault("seconds", row["adapter_wall_seconds"])
    return row


def run(args, corpus, manifest_digest, manifest):
    if args.base is not None:
        url = endpoint(args.base)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

        def recognize(data):
            return transcribe(opener, url, args.model, data)

        timing_scope = "api"
    else:
        require(args.command_args, "Supply the local adapter executable and arguments")

        def recognize(data):
            return transcribe_command(args.command_args, data)

        url = None
        timing_scope = "adapter"

    require(nonempty_string(args.model) and "\r" not in args.model and "\n" not in args.model,
            "Use a nonempty one-line model ID")
    require(nonempty_string(args.backend), "Set the backend name")
    require(not args.out.exists(), "Use a new private run output path")

    development = [row for row in manifest if row["split"] == "development"]
    selected = [row for row in manifest if row["split"] == args.split]
    require(selected and development, "Supply recordings for the selected split and development warmup")
    if args.split == "heldout":
        heldout_coverage(selected)
    root = args.manifest.resolve().parent
    audio = {row["id"]: read_audio(root, row) for row in [development[0], *selected]}
    started_at = datetime.now(timezone.utc).isoformat()
    warmup_id = development[0]["id"]
    warmup = recognize(audio[warmup_id][0])

    results = []
    for row in selected:
        data, audio_seconds = audio[row["id"]]
        result = recognize(data)
        results.append({"id": row["id"], "sha256": row["sha256"], "audio_seconds": audio_seconds, **result})
    report = {
        "schema": SCHEMA, "manifest_sha256": manifest_digest, "corpus": corpus,
        "backend": args.backend, "model": args.model, "endpoint": url,
        "split": args.split, "started_utc": started_at, "timing_scope": timing_scope,
        "warmup": {"id": warmup_id, "status": warmup["status"], "error": warmup.get("error")},
        "utterances": results,
    }

    fd = os.open(args.out, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    return int(any(row["status"] != "ok" for row in [warmup, *results]))


def distance(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for index, expected in enumerate(reference, 1):
        current = [index]
        for offset, actual in enumerate(hypothesis, 1):
            current.append(min(previous[offset] + 1, current[-1] + 1,
                               previous[offset - 1] + (actual != expected)))
        previous = current
    return previous[-1]


def mixed_review(path, run_digest, selected):
    if path is None:
        return None, None
    review, digest = read_json(path)
    require(review.get("run_sha256") == run_digest, "Mixed review run SHA-256 must match")
    require(nonempty_string(review.get("reviewer")), "Record the bilingual reviewer's name or ID")
    decisions = review.get("decisions")
    require(isinstance(decisions, dict) and decisions.keys() == {
        row["id"] for row in selected if row["condition"] == "mixed"
    } and all(isinstance(value, bool) for value in decisions.values()),
        "Supply one Boolean decision for every mixed utterance")
    return decisions, digest


def timing_value(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def score(args, corpus, manifest_digest, manifest):
    run_report, run_digest = read_json(args.run)
    require(run_report.get("schema") == SCHEMA and run_report.get("manifest_sha256") == manifest_digest,
            "Run schema and manifest SHA-256 must match")
    split = run_report.get("split")
    require(split in SPLITS, "Invalid run split")
    require(nonempty_string(run_report.get("backend")) and nonempty_string(run_report.get("model")),
            "Run must identify its model and backend")
    timing_scope = run_report.get("timing_scope")
    require(timing_scope in ("api", "adapter"), "Invalid run timing scope")
    warmup = run_report.get("warmup")
    require(isinstance(warmup, dict) and warmup.get("status") in ("ok", "error")
            and warmup.get("id") in {row["id"] for row in manifest if row["split"] == "development"},
            "Run needs a recorded development warmup")

    selected = [row for row in manifest if row["split"] == split]
    if split == "heldout":
        heldout_coverage(selected)
    decisions, review_digest = mixed_review(args.mixed_review, run_digest, selected)
    runs = run_report.get("utterances")
    require(isinstance(runs, list) and len(runs) == len(selected) and runs,
            "Run must contain exactly one result per selected utterance")

    matched, total, preserved = 0, 0, 0
    by_condition = {condition: Counter(utterances=0, reference_words=0, word_errors=0, request_failures=0)
                    for condition in CONDITIONS}
    latencies = {condition: [] for condition in CONDITIONS}
    adapter_wall_latencies = {condition: [] for condition in CONDITIONS}
    for row, result in zip(selected, runs):
        require(isinstance(result, dict) and result.get("id") == row["id"]
                and result.get("sha256") == row["sha256"],
                "Run utterance IDs and WAV hashes must match the manifest order")
        is_ok = result.get("status") == "ok"
        require(result.get("status") in ("ok", "error")
                and (nonempty_string(result.get("text")) if is_ok else result.get("text") is None)
                and timing_value(result.get("seconds")),
                f"{row['id']}: invalid transcription outcome")
        condition = row["condition"]
        counts = by_condition[condition]
        reference = words(row["reference"])
        hypothesis = unicodedata.normalize("NFC", result.get("text") or "")
        counts["utterances"] += 1
        counts["reference_words"] += len(reference)
        counts["word_errors"] += distance(reference, words(hypothesis))
        counts["request_failures"] += not is_ok
        marked = Counter(unicodedata.normalize("NFC", term) for term in row["terms"])
        total += sum(marked.values())
        matched += sum(min(term_count(term, hypothesis), count) for term, count in marked.items())
        if is_ok:
            if timing_scope == "adapter":
                require(timing_value(result.get("adapter_wall_seconds")),
                        f"{row['id']}: missing adapter wall time")
                adapter_wall_latencies[condition].append(result["adapter_wall_seconds"])
            latencies[condition].append(result["seconds"])
            preserved += bool(decisions and decisions.get(row["id"]))

    summaries = {}
    for condition, counts in by_condition.items():
        seconds = sorted(latencies[condition])
        summaries[condition] = {
            **counts,
            "wer": counts["word_errors"] / counts["reference_words"] if counts["reference_words"] else None,
            f"warm_{timing_scope}_median_seconds": statistics.median(seconds) if seconds else None,
            f"warm_{timing_scope}_p95_seconds": seconds[math.ceil(0.95 * len(seconds)) - 1] if seconds else None,
        }

    if timing_scope == "adapter":
        for condition, summary in summaries.items():
            wall = sorted(adapter_wall_latencies[condition])
            summary["adapter_wall_median_seconds"] = statistics.median(wall) if wall else None
            summary["adapter_wall_p95_seconds"] = wall[math.ceil(0.95 * len(wall)) - 1] if wall else None

    mixed_count = by_condition["mixed"]["utterances"]
    mixed_recall = preserved / mixed_count if decisions is not None and mixed_count else None
    term_recall = matched / total if total else None
    passed = (
        split == "heldout" and warmup["status"] == "ok"
        and all(row["wer"] <= MAX_WER and not row["request_failures"] for row in summaries.values())
        and mixed_recall is not None and mixed_recall >= MIN_RECALL
        and term_recall is not None and term_recall >= MIN_RECALL
    )
    print(json.dumps({
        "schema": SCHEMA, "manifest_sha256": manifest_digest, "corpus": corpus,
        "run_sha256": run_digest, "mixed_review_sha256": review_digest, "split": split,
        "backend": run_report["backend"], "model": run_report["model"], "timing_scope": timing_scope,
        "warmup_status": warmup["status"], "conditions": summaries,
        "both_languages_preserved": preserved if decisions is not None else None,
        "mixed_language_retention": mixed_recall, "marked_terms": total,
        "recovered_terms": matched, "technical_term_recall": term_recall, "passed": passed,
    }, indent=2))
    return int(not passed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("run", help="Run a local speech engine over a corpus")
    capture.add_argument("manifest", type=Path)
    transport = capture.add_mutually_exclusive_group(required=True)
    transport.add_argument("--base", help="Numeric loopback OpenAI-compatible API base URL")
    transport.add_argument("--command", dest="command_args", nargs=argparse.REMAINDER,
                           help="Trusted local adapter and its arguments, placed last")
    capture.add_argument("--model", required=True)
    capture.add_argument("--backend", required=True)
    capture.add_argument("--split", choices=SPLITS, default="heldout")
    capture.add_argument("--out", required=True, type=Path, help="New private run file in an existing directory")
    evaluate = commands.add_parser("score", help="Produce an aggregate score from a private run")
    evaluate.add_argument("manifest", type=Path)
    evaluate.add_argument("run", type=Path)
    evaluate.add_argument("--mixed-review", type=Path)
    args = parser.parse_args()
    try:
        corpus, digest, manifest = manifest_rows(args.manifest)
        command = run if args.command == "run" else score
        return command(args, corpus, digest, manifest)
    except (OSError, ValueError) as error:
        print(f"Qualification input error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
