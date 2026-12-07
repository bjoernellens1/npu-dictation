# macOS Parakeet worker

Build on Apple silicon with Swift 6.2 or later. The package pins the FluidAudio v0.18.5 source revision and disables its optional features. SwiftPM can still fetch FluidAudio's checksum-pinned binary artifact during dependency resolution. To build from an existing copy of the same source, set `FLUID_AUDIO_SOURCE` to its absolute path.

```bash
swift build --disable-keychain --package-path scripts/macos_parakeet -c release --product parakeet-worker
worker_dir=$(swift build --package-path scripts/macos_parakeet -c release --show-bin-path)
"$worker_dir/parakeet-worker" --model-dir /absolute/path/to/parakeet-model
```

Use the [pinned compiled Parakeet V3 model documented for the M5 Pro](../../docs/macos.md#parakeet-tdt-06b-v3). The directory needs `Encoder.mlmodelc`, `Preprocessor.mlmodelc`, `Decoder.mlmodelc`, `JointDecisionv3.mlmodelc`, and `parakeet_vocab.json`. The worker loads those local components once. The encoder uses Core ML's CPU-and-Neural-Engine placement and the preprocessor, decoder, and joint use CPU placement.

The worker writes `{"ready":true}` followed by a newline after loading. Send one JSON object per line with an `audio` string containing base64-encoded raw 16 kHz mono little-endian PCM16, up to 60 seconds. Each request gets one `{"text":"…"}` or `{"error":"…"}` line. The decoder state starts fresh for each request and the worker exits at EOF. Audio and transcripts remain in memory during the request.

Run the protocol smoke with a synthetic mono 16 kHz PCM16 WAV and an expected phrase.

```bash
python3 scripts/macos_parakeet/test_worker.py \
  "$worker_dir/parakeet-worker" /absolute/path/to/parakeet-model synthetic.wav \
  --expect 'a phrase in the synthetic clip'
```
