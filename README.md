# NPU Dictation

Local voice dictation for AMD XDNA2 and Apple Silicon. OpenWhispr provides
recording, shortcuts and insertion. Both pilots use Parakeet V3 with an
accelerated encoder and CPU decoding.

## Run the pilot

Install the Fedora 44 KDE RPM with the qualified XDNA runtime, or build
and install the Apple Silicon `.pkg`. Both profiles use a local
transcription endpoint with cleanup disabled.
[Installation](docs/pilot-release.md) · [Fedora packaging](packaging/fedora/README.md) ·
[Mac packaging](packaging/macos/README.md)

## Status

Fedora Parakeet reached 1.55% mixed German–English word error rate and
1.17 seconds warm API p95 on the held-out corpus. One physical Fedora
dictation passed through microphone capture and paste. The Mac Parakeet
package transcribed WebM locally on the M5 Pro, and a process sample
confirmed Apple Neural Engine activity. The live Mac paste check used
the earlier Whisper pilot. The [release verification](docs/pilot-release.md#verification)
tracks the remaining pilot checks.
[Fedora results](results/2026-12-07-fedora-qualification.md) ·
[Mac results](docs/macos.md#packaged-parakeet-transport)

## Development

Use `scripts/diagnose.sh` and `scripts/probe.py` during backend setup.
Keep qualification and the optional LLM correction preview outside the
normal launcher. [Benchmark protocol](docs/benchmark.md) ·
[Device monitoring](docs/monitoring.md) · [Correction preview](docs/voice-pipeline.md)

## Upstream projects
- https://github.com/OpenWhispr/openwhispr
- https://github.com/cjpais/Handy
- https://github.com/ROCm/FastFlowLM
- https://github.com/lemonade-sdk/lemonade
- https://github.com/ggml-org/whisper.cpp

This repository is public. Keep raw voice, credentials, personal transcripts and unreviewed logs out of git. Record upstream versions and model hashes for reproducibility.
