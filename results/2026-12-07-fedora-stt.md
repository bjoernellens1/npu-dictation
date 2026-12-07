# Fedora 44 speech-to-text, 2026-12-07

## CPU baseline

AMD Ryzen AI Max+ Pro 395 on Fedora 44 KDE, kernel `7.2.13-200.fc44.x86_64`. Built [whisper.cpp v1.8.4](https://github.com/ggml-org/whisper.cpp/tree/9386f239401074690479731c1e41683fbbeac557) with GCC 16.2.1, the GGML CPU backend, and CUDA, HIP, SYCL and Vulkan disabled. The server used `--no-gpu`, eight threads, flash attention, automatic language detection and temperature fallback disabled. Startup logs confirmed GPU use was disabled.

The server received five first requests after fresh process launches and twenty requests in the warmed process for each clip. Cold refers to process restart with the OS file cache left in place. The warm process made one untimed English request first. Measurements cover the local HTTP request through receipt of the complete response. They exclude process startup, recording, and desktop insertion. Median startup from launch to accepting a TCP connection ranged from 0.083 to 0.092 s across the three fixture groups. Background load was uncontrolled.

| Clip | Audio (s) | Cold median / p95 (s) | Warm median / p95 (s) | Warm median real-time factor | Word error rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| English | 3.680 | 0.513 / 0.558 | 0.564 / 0.628 | 0.153 | 10.0% |
| German | 3.691 | 0.541 / 0.716 | 0.585 / 0.649 | 0.158 | 112.5% |
| German to English | 3.966 | 0.526 / 0.621 | 0.554 / 0.636 | 0.140 | 66.7% |

All 75 measured requests returned nonempty transcriptions. p95 uses the nearest rank, which is the maximum of the five cold timings. Real-time factor divides request latency by clip duration. Word error rate uses case-folded Unicode words with punctuation removed. Each clip produced the same exact text in both phases. English lost the technical term “depth” and repeated “map.” German required nine word edits for an eight-word reference.

## CPU Whisper Large V3 Turbo smoke run

The same server settings and clips were used with `ggml-large-v3-turbo.bin`, in the model family used by the FastFlowLM run. For each clip, one request followed a fresh launch and two used a warmed process. An untimed English probe warmed the server. All nine measured requests returned nonempty text. This sample gives an initial CPU latency and quality comparison.

| Clip | First request (s) | Warm median (s) | Warm median real-time factor | Word error rate |
| --- | ---: | ---: | ---: | ---: |
| English | 10.640 | 10.424 | 2.833 | 0.0% |
| German | 10.322 | 9.571 | 2.593 | 25.0% |
| German to English | 10.818 | 9.669 | 2.438 | 44.4% |

Turbo transcribed the English sentence exactly and split the German compound “Tiefenkarte” into two words. Both models detected English on the mixed clip and mistranscribed its German opening. Whisper.cpp's first Turbo requests logged two encoder passes with automatic language detection enabled.

## FastFlowLM on XDNA

The portable XRT build of [FastFlowLM v1.0.14](https://github.com/ROCm/FastFlowLM/releases/tag/v1.0.14) detected `/dev/accel/accel0` with eight columns, firmware `1.1.2.65`, `amdxdna` version `0.10`, and platform `aie2p`. Initial validation stopped at the session's 8 MiB hard memlock limit. Fedora SELinux denied an attempt to start the portable binary in `/tmp` as a system service. The [foreground launch](../docs/fedora.md#npu-runtime) set both memlock limits to unlimited for the process and served the `Whisper-V3-Turbo-NPU2` model as `whisper-v3:turbo`.

Three initial probes succeeded. The warmed process then served twenty timed requests per clip. The API timing excludes counter reads, which ran immediately before and after each request. The runtime and model packaging differ from the CPU Turbo smoke test.

| Clip | Warm median / p95 (s) | Warm median real-time factor | Word error rate | Completed XDNA commands per request |
| --- | ---: | ---: | ---: | ---: |
| English | 0.983 / 1.029 | 0.267 | 0.0% | 986 |
| German | 1.067 / 1.092 | 0.289 | 25.0% | 1,150 |
| German to English | 1.001 / 1.264 | 0.252 | 44.4% | 1,027 |

All 60 measured requests returned nonempty text. The outputs match the CPU Turbo smoke test for word error rate, including the German compound split and the mistranscribed German opening in the mixed clip. The warm median was about an order of magnitude lower than the CPU Turbo smoke median on these clips.

The driver's `DRM_AMDXDNA_GET_ARRAY` hardware-context query recorded **63,260 submitted and completed commands** across the 60 requests, with zero context errors. Counts were filtered to the FastFlowLM server PID. The two-second idle windows before and after the batch recorded zero new submissions or completions. This verifies XDNA work during transcription. Percent utilization and the split of work across devices were unmeasured. FastFlowLM's accelerator `fdinfo` lacked the `drm-engine-*` busy-time field required by [amdtop](https://github.com/lhl/amdtop#npu-telemetry-requirements).

## Reproduce the input and API request

Fixture generator versions were eSpeak NG `1.52.0` and FFmpeg `8.1.3`. These fixtures are synthetic and each row measures one fixed utterance.

```bash
espeak-ng -v en-us -s 150 -w en-source.wav 'Please save the depth map and run the test again.'
espeak-ng -v de -s 150 -w de-source.wav 'Bitte speichere die Tiefenkarte und wiederhole den Test.'
espeak-ng -v de -s 150 -w mixed-de.wav 'Bitte öffne das Terminal.'
espeak-ng -v en-us -s 150 -w mixed-en.wav 'Then check the GPU memory.'
for clip in en de; do
  ffmpeg -i "$clip-source.wav" -ac 1 -ar 16000 -c:a pcm_s16le -fflags +bitexact "$clip.wav"
done
ffmpeg -i mixed-de.wav -i mixed-en.wav \
  -filter_complex '[0:a][1:a]concat=n=2:v=0:a=1[a]' -map '[a]' \
  -ac 1 -ar 16000 -c:a pcm_s16le -fflags +bitexact mixed.wav
```

| File | SHA-256 |
| --- | --- |
| `en.wav` | `d99bb98c562e0e9eef46e358d8323270a4f5b1638c2676971aa59ba2e91f9e6c` |
| `de.wav` | `1fec68ee586ea55630fb25debf303f025888ee3654d81e4ea700e1648a74c659` |
| `mixed.wav` | `01611f5984a238098e029348d6546bb196150861711d31433fbd700c380520c0` |
| `ggml-base.bin` | `60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe` |
| `ggml-large-v3-turbo.bin` | `1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69` |
| `fastflowlm_1.0.14_linux.tar.gz` | `5b72ad4292e7348d6aa7170c26527aa5a5ea87a49557dd19290fadd4fbf3291c` |
| FastFlowLM `Whisper-V3-Turbo-NPU2/model.q4nx` | `8fb97604bf5762ee26efa696cfc9eb70724110358c7b4ca628a7973bf8a16291` |

Use the model files from the [whisper.cpp model repository](https://huggingface.co/ggerganov/whisper.cpp) and the [Fedora server command](../docs/fedora.md#cpu-speech-to-text-api). The probe exercises the API and discards the response text. To score a public fixture, send the same multipart fields and retain the response locally.

```bash
curl --noproxy '*' --fail --silent --show-error \
  --form 'model=whisper-base' --form 'file=@en.wav;type=audio/wav;filename=sample.wav' \
  --output en-response.json --write-out '%{time_total}\n' \
  http://127.0.0.1:18765/v1/audio/transcriptions
```

This run covers the API and one synthetic utterance per language condition. NPU cold starts, natural-speech accuracy, cleanup, desktop integration, macOS, offline privacy, power, and concurrent GPU throughput remain unmeasured.
