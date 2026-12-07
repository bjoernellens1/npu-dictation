# NPU Dictation

Local, cross-platform voice dictation integration and reproducible evaluation for Apple Silicon and AMD XDNA 2. Prefer NPU execution, preserve a CPU fallback, and keep the desktop client interchangeable.

## Quick start
1. Read [macOS](docs/macos.md) or [Fedora](docs/fedora.md).
2. Run `bash scripts/diagnose.sh > diagnostics.txt` and inspect before sharing.
3. Start the selected local inference server according to its upstream documentation.
4. Run `python3 scripts/probe.py --base http://127.0.0.1:PORT/v1 --chat-model MODEL --audio sample.wav --stt-model MODEL --out results/run.json` (replace placeholders; either workload can be tested independently).
5. Follow [benchmark protocol](docs/benchmark.md) and [monitoring guide](docs/monitoring.md) and record actual device placement.

## Status
No hardware measurements yet. OpenWhispr is a candidate frontend, not a verified end-to-end NPU integration. Both endpoints, desktop insertion, and actual accelerator placement must be validated. No claim of exclusive NPU execution is made.

## Upstream projects
- https://github.com/OpenWhispr/openwhispr
- https://github.com/cjpais/Handy
- https://github.com/ROCm/FastFlowLM
- https://github.com/lemonade-sdk/lemonade
- https://github.com/ggml-org/whisper.cpp

This repository is public. Keep raw voice, credentials, personal transcripts and unreviewed logs out of git. Record upstream versions and model hashes for reproducibility.
