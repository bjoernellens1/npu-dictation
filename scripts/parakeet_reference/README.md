# Handy CPU reference on Fedora

This adapter runs Handy's headless `--transcribe-file` mode with the catalog's
Parakeet V3 Q8_0 model. It uses the official Handy 0.10.2 x86_64 RPM and the
`transcribe-cpp` 0.4.2 engine that release ships. The release tag, exact model
revision, and SHA-256 digests are pinned in the adapter. See the [Handy
release](https://github.com/cjpais/Handy/releases/tag/v0.10.2), [Handy's model
catalog](https://github.com/cjpais/Handy/blob/v0.10.2/src-tauri/src/catalog/catalog.json)
and [Parakeet V3 model notices](https://huggingface.co/handy-computer/parakeet-tdt-0.6b-v3-gguf/tree/85ac09ea12fc4b1112fa76810059364bc6adc9de).

From the repository on Fedora 44 x86_64, run the following in a graphical
session with Python 3, `bwrap`, `curl`, `cpio`, `rpm2cpio`, GTK 3 and WebKitGTK
4.1. Handy's headless mode still initializes its GTK backend. The setup step
also fetches the pinned Fedora GTK Layer Shell RPM for local extraction.

```bash
state="${XDG_CACHE_HOME:-$HOME/.cache}/npu-dictation/handy-reference"
python3 scripts/parakeet_reference/handy_reference.py --state "$state" --prepare
python3 scripts/parakeet_reference/handy_reference.py --state "$state" --audio /path/to/clip.wav
```

Setup verifies each download before activation and reuses a digest-verified
file after a retry. The RPMs are extracted into the private state directory
without installing packages on the host. The audio must be 16 kHz mono 16-bit
PCM WAV. The transcription command runs in a private network namespace with
its own temporary configuration and logs, CPU mode, automatic language
selection, and refinement disabled. It verifies the CPU backend and selected
model in Handy's response. Its JSON output contains the raw transcript and
should be stored in a private directory when running a benchmark.

To compare that CPU baseline on the same fixtures, use the command adapter in
`scripts/qualify_speech.py`, with `--command` as the last option.

```bash
python3 scripts/qualify_speech.py run /private/manifest.json \
  --model parakeet-tdt-0.6b-v3-Q8_0 --backend handy-0.10.2-cpu \
  --out /private/handy-heldout.json --command \
  python3 scripts/parakeet_reference/handy_reference.py --state "$state" --audio
```

The adapter launches a fresh Handy process for each utterance. It drops the
first `transcribe_ms` sample after model load and reports the median of three
warm repetitions by default. `--warm-trials N` changes the number of measured
repetitions. This is Handy batch latency with the model resident and includes
its normal batch preprocessing and text handling. Process startup, model load,
microphone capture, paste, and HTTP are outside that timing. The headless
file path uses the same batch transcription manager as Handy's UI and bypasses
live recording and VAD.
