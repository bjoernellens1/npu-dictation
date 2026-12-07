# macOS / Apple Silicon

Use OpenWhispr with the same local `POST /v1/audio/transcriptions`
contract as the Fedora pilot. Keep cleanup, translation, and dictionary
expansion off during speech qualification. [Pilot setup](app.md#macos-profile)

## Whisper Core ML candidate

Use whisper.cpp v1.9.6, the same release used for the Fedora VitisAI test.
Prepare the multilingual GGML model and the corresponding Core ML encoder with
the upstream Core ML workflow.
Record macOS and Xcode versions, dependency versions, the Whisper checkpoint
hash, and hashes of the GGML and compiled encoder artifacts. Generate the encoder on the MacBook Pro during setup or use the verified upstream compiled encoder bundle. Use `large-v3-turbo` for the first
comparison with the Fedora Whisper model family. [whisper.cpp v1.9.6 Core ML workflow](https://github.com/ggml-org/whisper.cpp/blob/v1.9.6/README.md#core-ml-support)

```bash
./models/generate-coreml-model.sh large-v3-turbo
sed -i '' 's/MLComputeUnitsAll/MLComputeUnitsCPUAndNeuralEngine/' \
  src/coreml/whisper-encoder.mm
cmake -B build-coreml -DCMAKE_BUILD_TYPE=Release -DWHISPER_COREML=ON \
  -DWHISPER_COREML_ALLOW_FALLBACK=OFF -DGGML_METAL=OFF
cmake --build build-coreml --config Release -j
./build-coreml/bin/whisper-server --host 127.0.0.1 --port 18769 \
  --language auto --no-fallback --no-gpu --threads 6 \
  --inference-path /v1/audio/transcriptions \
  --model models/ggml-large-v3-turbo.bin
```

For an ANE comparison, set `MLComputeUnitsCPUAndNeuralEngine` in the encoder
configuration before building and pass `-DGGML_METAL=OFF` to CMake. Start the
server with `--no-gpu`. Check the model and encoder load logs and inspect ANE
requests while running warmed transcriptions. A Core ML compute plan reports
preferred device placement. A process sample or Instruments trace can capture
ANE calls during inference. Collect a build with Core ML disabled and run the
same audio with the same decoder settings. [Monitoring guide](monitoring.md)

Measure utterance quality with the [Fedora speech gates](speech-qualification.md)
and the same frozen corpus. Test WebM/Opus and WAV support against the selected
frontend before live testing. Grant microphone and Accessibility permissions
to the frontend in a disposable profile. Repeat toggle, hold-to-talk where
supported, automatic insertion, focus-change, permission-denial, and
in-memory retry tests using the macOS Accessibility path. Confirm offline
relaunch and measure stop-to-insertion separately from API time.

## MacBook Pro speech results, 2026-12-07

The Apple M5 Pro running macOS 27.2.1 (26B131) ran the same 73 held-out clips
as Fedora. The matched Whisper runs used v1.9.6 source and FP16 GGML weights with
automatic language selection, sampling retries disabled and six CPU decoder
threads. The Mac used the published Core ML encoder with archive SHA-256
`84bedfe895bd7b5de6e8e89a0803dfc5addf8c0c5bc4c937451716bf7cf7988a`.
The shared GGML weights SHA-256 was
`1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69`.
[Fedora comparison](../results/2026-12-07-fedora-qualification.md#shared-whispercpp-runtime-on-fedora-xdna) ·
[Compiled Core ML encoder](https://huggingface.co/ggerganov/whisper.cpp/blob/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-large-v3-turbo-encoder.mlmodelc.zip)

The Core ML plan preferred the ANE for all 2,443 classified Whisper encoder
operations under the CPU-and-ANE policy. A one-second process sample during
the benchmark captured `ANE_ProgramSendRequest` on the encoder call stack.
The autoregressive decoder ran on CPU. The Mac had Xcode Command Line Tools,
so evidence consists of the compute plan and sampled runtime stack.

| Recognizer | German WER | English WER | Mixed WER | Both languages | Exact terms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Whisper Turbo with Core ML | 15/530 (2.8%) | 15/559 (2.7%) | 16/709 (2.3%) | 23/25 (92%) | 72/83 (86.7%) |
| Whisper Turbo with Core ML disabled | 15/530 (2.8%) | 15/559 (2.7%) | 17/709 (2.4%) | 23/25 (92%) | 73/83 (88.0%) |
| Parakeet TDT V3 with Core ML | 24/530 (4.5%) | 15/559 (2.7%) | 16/709 (2.3%) | 24/25 (96%) | 70/83 (84.3%) |

| Recognizer | Warm timing scope | German median / p95 | English median / p95 | Mixed median / p95 |
| --- | --- | ---: | ---: | ---: |
| Whisper Turbo with Core ML | Local HTTP | 0.915 / 1.014 s | 0.862 / 0.926 s | 0.906 / 0.959 s |
| Whisper Turbo with Core ML disabled | Local HTTP | 4.763 / 4.860 s | 5.131 / 8.549 s | 4.154 / 4.406 s |
| Parakeet TDT V3 with ANE encoder | Native batch processing | 0.051 / 0.091 s | 0.043 / 0.081 s | 0.048 / 0.089 s |
| Parakeet TDT V3 with CPU encoder | Native batch processing | 0.194 / 0.282 s | 0.186 / 0.277 s | 0.190 / 0.278 s |

The three 3.7–4.0 s development clips took 0.820–0.830 s each with
Core ML and 3.770–3.846 s with Core ML disabled, one scored request per
clip after warming each server. The first 73-clip CPU batch spanned an
idle sleep and reconnection. The German and English CPU timings are from
that batch. The table uses an awake repeat for the 25 mixed CPU requests.
Core ML reduced mixed API p95 from 4.406 s to 0.959 s, about 4.6×.
The awake repeat SHA-256 was
`f33ac92e8dcb8c8388b334be3190e1602a5b94d2e8b9f9539d3b85e9b54ef488`.

All runs returned 73/73 transcripts. The bilingual retention review used
the same AI review procedure as Fedora. Parakeet met the 95% bilingual
retention gate. Every Mac recognizer configuration in the quality table missed
the 95% exact-term gate. Local timings exclude recording, shortcuts and
insertion. The Whisper held-out run hashes were
`58acbe83b9a03be3d473f0d9a431d7adab58b91169b422a37ff8581e6c9450ac` with
Core ML and `e3da46e28586291ec27b58fb7f5c1cc11ce445778748297042980edde9966608`
with Core ML disabled.
[Speech qualification procedure](speech-qualification.md)

### Pilot WebM transport

The pilot adapter accepted the synthetic 48 kHz mono WebM/Opus clip on
the M5 Pro. FFmpeg 7.1.1 normalized it in memory and the adapter forwarded
PCM WAV to the pinned Core ML Whisper server. One warmup and three measured
requests returned HTTP 200 and the expected text. The measured loopback
times across the adapter and local ASR server were 0.826, 0.828, and
0.916 seconds. A concurrent process sample captured
`ANE_ProgramSendRequest` on the Whisper process. The test stopped
before keyboard insertion. [Pinned test FFmpeg build](https://github.com/myndrai/myndr-ffmpeg-lgpl/releases/tag/n7.1.1-4)

The first installed pilot on the M5 Pro used the notarized OpenWhispr 1.12.2
Apple Silicon app and an isolated profile. Its user LaunchAgents bind the
frontend adapter to `127.0.0.1:8765` and Whisper to `127.0.0.1:18769`.
The deployed stack returned the expected transcript from a synthetic
WebM clip. A process sample of the installed Whisper service captured
`ANE_ProgramSendRequest` with GPU inference disabled. The user confirmed
one live Mac microphone-to-paste test with that Whisper build. [Launch the pilot](app.md#macos-profile)

### Packaged Parakeet transport

The Apple Silicon ZIP installed into a clean test home on the M5 Pro.
The installed audio adapter served the pinned FluidAudio worker and
returned the expected transcript for three synthetic WebM requests.
Wall-clock loopback times were 0.451 seconds on the first request and
0.057 and 0.048 seconds on the next two. A sample of the same packaged
worker executable during separate warm requests captured
`ANE_ProgramSendRequest`. The encoder uses the ANE with CPU support.
The decoder and joint model run on the CPU. [Worker build and protocol](../scripts/macos_parakeet/README.md)

### Parakeet TDT 0.6B V3

FluidAudio v0.18.5 built on the M5 Pro with the pinned compiled V3 model
revision. The encoder's CPU-and-ANE compute plan preferred the ANE for
1,381 operations and the CPU for four, with zero GPU preferences.
The decoder and joint model plans each preferred the CPU for all 24
classified operations. A separate process sample captured
`ANE_ProgramSendRequest` during batch inference. The ANE run SHA-256 was
`811a6aca184d6e229eb60f14895234cb749cf356ab7d6547b5e37e97e0c91e69`.
[FluidAudio release](https://github.com/FluidInference/FluidAudio/releases/tag/v0.18.5) ·
[Model revision](https://huggingface.co/FluidInference/parakeet-tdt-0.6b-v3-coreml/tree/7dd20fe6b1797d35f5e3307e8b1732d9a178edfe)

For a warm sequential batch, put the held-out WAV paths in `files.txt`,
one per line, and supply a separate unscored WAV first.

```bash
xcrun swift build -c release --product fluidaudiocli
bin_dir=$(xcrun swift build -c release --show-bin-path)
"$bin_dir/fluidaudiocli" transcribe warmup.wav --files-from files.txt \
  --model-version v3 --encoder-compute-units ane --local-model-dir parakeet-model \
  --concurrency 1 --output-json parakeet-batch
```

Use the JSON output's `processingTimeSeconds` for per-file inference timing.
This measures audio loading and transcription in a loaded session. Whisper's
API timings include the HTTP request and response. For the matched FluidAudio
control, use `--encoder-compute-units cpu` with the same model and single-worker
batch. The ANE encoder reduced mixed p95 from 278 ms to 89 ms, about 3.1×.

## Cross-platform candidates

| Runtime or model | XDNA 2 | Apple Neural Engine |
| --- | --- | --- |
| [whisper.cpp v1.9.6](https://github.com/ggml-org/whisper.cpp/blob/v1.9.6/README.md) | VitisAI builds with FlexMLRT and XRT. Turbo encoder and cross-projection verified on Fedora. | Core ML encoder. CPU decoder with the GPU disabled. |
| [ONNX Runtime](https://onnxruntime.ai/docs/execution-providers/) | [Ryzen AI Vitis AI EP](https://ryzenai.docs.amd.com/en/latest/linux.html) compiles eligible subgraphs. | [CoreML EP](https://onnxruntime.ai/docs/execution-providers/CoreML-ExecutionProvider.html) converts eligible graph partitions. Inspect placement for the exact export on each device. |
| Parakeet TDT 0.6B V3 | xdna-engine verified on Strix Halo. XDNA runs encoder matrix operations with a CPU TDT decoder. [Fedora results](../results/2026-12-07-fedora-qualification.md#parakeet-on-xdna) | FluidAudio verified on M5 Pro. The ANE runs the encoder. The decoder and joint model use the CPU. |
| Confucius4-R2T2 | FastFlowLM ran on Strix Halo and missed the mixed-language gate. | [Community conversion](https://huggingface.co/lunks/Confucius4-R2T2-CoreML-ANE) reports ANE placement for encoder and decoder. |
| [TranscribePsy 250M EU-sub](https://github.com/tether-ai-research/qvac-transcribepsy) | Public CPU GGUF and PyTorch checkpoints. XDNA execution awaits a demonstrated backend. | Core ML build with English and German. Developer results cover other corpora and timing scopes. |

The open-source application and runtime can share a request API and portable
source models. Each target has its own compile and placement steps. The
VitisAI build uses AMD's binary FlexMLRT dependency, and Apple's Core ML
framework performs its own device-specific compilation. The IREE Metal
backend targets the Apple GPU. [IREE targets](https://iree.dev/) ·
[AMD AIE compiler plugin](https://github.com/nod-ai/iree-amd-aie)
