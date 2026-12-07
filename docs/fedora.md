# Fedora KDE / AMD XDNA 2

## CPU speech-to-text API

Build [whisper.cpp v1.8.4](https://github.com/ggml-org/whisper.cpp/tree/v1.8.4) and obtain the multilingual `ggml-base.bin` model. Start the server on loopback. `--inference-path` makes its transcription route match the repository probe.

```bash
./build/bin/whisper-server --host 127.0.0.1 --port 18765 \
  --no-gpu --threads 8 --language auto --no-fallback --flash-attn \
  --inference-path /v1/audio/transcriptions --model models/ggml-base.bin
```

From the dictation repository, run the probe against a 16 kHz mono PCM WAV file.

```bash
python3 scripts/probe.py --base http://127.0.0.1:18765/v1 \
  --stt-model whisper-base --audio sample.wav --out results/raw/cpu-smoke.json
```

The upstream server selects the model at launch. Check its startup log for `use gpu = 0` and the CPU backend. The probe reports API success and timing.

## NPU runtime

Run `bash scripts/diagnose.sh` to check `/dev/accel/`, `amdxdna` and device permissions. Use the version-specific [FastFlowLM](https://fastflowlm.com/docs/install_lin/) or [Lemonade](https://github.com/lemonade-sdk/lemonade) instructions. The FastFlowLM portable XRT build can run from an extracted directory. On the tested Fedora 44 session, the 8 MiB hard memlock limit blocked validation. SELinux also denied execution when the portable binary in `/tmp` was launched through the system service manager.

For a foreground test, raise memlock on a child shell, validate, and run Whisper under your user account. Replace `/absolute/path/to/flm` with the extracted executable's path. `sudo` is used for the process limit change.

```bash
bash -c '
  set -e
  sudo prlimit --pid "$$" --memlock=unlimited:unlimited
  "$1" validate
  exec "$1" serve --host 127.0.0.1 --port 52625 --asr whisper-v3:turbo
' _ /absolute/path/to/flm
```

Test `/v1/audio/transcriptions` with the probe and collect accelerator evidence using the [monitoring guide](monitoring.md). Test cleanup separately with a Qwen model and the chat probe.

## Desktop dictation

Use the upstream Handy RPM or AppImage for the desktop baseline. Test global shortcuts and insertion on Wayland and XWayland.

## Qualification and packaging

Use the [held-out speech procedure](speech-qualification.md) before the [KDE desktop comparison](desktop-qualification.md). The [runtime packaging inputs](../packaging/fedora/README.md) include verified model setup and private transport components. See the [measured Fedora result](../results/2026-12-07-fedora-qualification.md) for the selection decision.
