# Fedora 44 dictation qualification, 2026-12-07

None of the tested recognizers passed both the mixed-language retention and
exact technical-term gates. Parakeet V3 on XDNA achieved the lowest mixed WER
and warm mixed API p95 of the tested NPU configurations. Release eligibility
requires local NPU inference and both quality gates.

## Held-out speech set

The frozen manifest SHA-256 was
`743e1bc1925d4ed08f596391d1afc56e2c5777fba1f45a87cf08606ce96bf2f3`.
It contains a separate, three-clip synthetic development set and 73 human-spoken
held-out recordings. The held-out split uses 24 German and 24 English official
FLEURS test recordings and 25 Perle German–English clips, with both switch
directions represented within sentences. FLEURS consists of read encyclopedic
speech. Perle's speakers recreated multilingual source transcripts in a
conversational style. The evaluation covers technical terminology and names.
Literal shell-command coverage remains open. [FLEURS](https://huggingface.co/datasets/google/fleurs) ·
[Perle dataset](https://huggingface.co/datasets/Perle-ai/ASR_Code_Switch) ·
[Perle collection method](https://arxiv.org/abs/2605.19069)

The first screen used 24 mixed clips. The reviewer omitted seven cases where
the only English content was technical loanwords and added eight clips with
structural switches before examining the model outputs. All three models then
ran on the same revised corpus. Rebuild the corpus using the
[FLEURS selection](2026-12-07-fleurs-selection.json), the
[Perle selection](2026-12-07-perle-selection.json), and the
[development fixtures](2026-12-07-fedora-stt.md#reproduce-the-input-and-api-request).
Use the selected source rows and verify their hashes. The WAV conversion
command was `ffmpeg -i INPUT -ac 1 -ar 16000 -c:a pcm_s16le -fflags +bitexact OUTPUT.wav`.
Keep audio, raw transcripts, and review files in the local results directory.

## Raw speech recognition

Fedora 44 KDE Wayland, AMD Ryzen AI Max+ Pro 395, kernel
`7.2.13-200.fc44.x86_64`. Both NPU candidates used the portable XRT build
of FastFlowLM 1.0.14 and the pinned model snapshots. The reference used the
Handy 0.10.2 batch mode with the catalog's Parakeet V3 Q8_0 and CPU compute.
All candidates used automatic language selection and completed 73/73 measured
requests. The metrics include no LLM editing. [NPU pins](../packaging/fedora/models.json) ·
[CPU reference](../scripts/parakeet_reference/README.md)

| Recognizer | German WER | English WER | Mixed WER | Mixed retained both languages | Exact marked technical terms |
| --- | ---: | ---: | ---: | ---: | ---: |
| FastFlowLM Whisper Large V3 Turbo | 21/530 (4.0%) | 16/559 (2.9%) | 42/709 (5.9%) | 21/25 (84%) | 69/83 (83.1%) |
| FastFlowLM R2T2 1.7B | 56/530 (10.6%) | 17/559 (3.0%) | 223/709 (31.5%) | 8/25 (32%) | 62/83 (74.7%) |
| Handy CPU Parakeet V3 | 25/530 (4.7%) | 15/559 (2.7%) | 12/709 (1.7%) | 23/25 (92%) | 68/83 (81.9%) |
| Gate | ≤15% | ≤15% | ≤15% | ≥95% | ≥95% |

Mixed retention uses an independent bilingual AI review of each transcript
against the source text, with a record bound to the exact run SHA-256. There
was no human audio adjudication. This counted recognizable original-language
content on both sides of the switch and excluded shared words and borrowed
terms as sole evidence. As a sensitivity check, case folding alone raised term
recall to 73/83 for Whisper, 66/83 for R2T2 and 74/83 for Handy. Each remains
below 95%.

| Recognizer | Warm timing scope | German median / p95 | English median / p95 | Mixed median / p95 |
| --- | --- | ---: | ---: | ---: |
| FastFlowLM Whisper Turbo | Local HTTP | 2.231 / 3.432 s | 1.575 / 2.201 s | 1.633 / 1.998 s |
| FastFlowLM R2T2 | Local HTTP | 2.265 / 2.872 s | 1.674 / 2.321 s | 1.909 / 2.341 s |
| Handy CPU Parakeet V3 | Warm Handy batch | 0.814 / 1.115 s | 0.826 / 1.305 s | 0.760 / 1.108 s |

The held-out clips span roughly 5.6–22.5 seconds. These timings exclude
recording, shortcuts and insertion. The CPU timing excludes process and model
load and has no HTTP hop. The workstation background load was uncontrolled.
The earlier [3.7–4.0 second development run](2026-12-07-fedora-stt.md#fastflowlm-on-xdna)
measured Whisper Turbo at 1.03–1.26 seconds p95 for the HTTP step alone.

The serving process recorded 147,871 completed XDNA commands across the Whisper
batch and 25,477 across R2T2, including one development warmup per candidate.
Submissions matched completions. Hardware-context errors and the two-second
idle-window deltas were zero. This confirms XDNA work during API transcription.
The session used the pre-existing host-loopback FastFlowLM instance.

## Release status

The Fedora desktop comparison requires a qualifying NPU speech path. The
verified upstream RPMs and Voxtype's packet exchange with a mock backend leave
KDE insertion, focus changes, permission denial, memory-only retry and
stop-to-insertion timing unqualified. The upstream source exposes gaps in focus
validation and audio retry that will need direct verification. Frontend selection, the final desktop RPM, clean install and uninstall tests,
SceneWeave desktop timing, and macOS desktop insertion remain open.
[Desktop procedure and findings](../docs/desktop-qualification.md) ·
[macOS speech results](../docs/macos.md#macbook-pro-speech-results-2026-12-07)

## Pre-insertion LLM correction

The candidate pipeline uses Whisper Turbo for recognition and Qwen3.5 for
editing, hosted by the same FastFlowLM 1.0.14 process. Both chat models use
pinned NPU2 artifacts. The [preview](../scripts/refine_dictation.py) keeps the
raw transcript and requires review of any changed text. The model receives the
transcript and fixed dictation instructions, with no tool interface.

| Correction model | Explicit self-repairs correct | Control cases preserved | ASR + correction on three short development clips |
| --- | ---: | ---: | ---: |
| Qwen3.5 0.8B | 0/5 | 4/4 | 1.81–1.97 s |
| Qwen3.5 2B | 1/5 | 1/4 | 2.52–2.72 s |

The nine text probes covered explicit corrections, a quoted repair phrase,
a negation, assistant-like literal speech, and a shell command with a flag
and path. The 2B model removed `--all-namespaces` from the shell command in
one control. These counts use the shipped preview prompt after fixing the
JSON quoting in one example. The short-clip range comes from the earlier
smoke run and sums the sequential local HTTP times for ASR and correction.
Each clip was measured once with the model warmed.
[Development probes](../examples/refinement/development.json)

The initial text-only screen applied the 0.8B model to the 73 saved Whisper
outputs, without the references in the request. It returned 73 proposals.
Mixed WER increased from 42/709 (5.9%) to 119/709 (16.8%), and exact technical
term recall fell from 69/83 to 68/83. Warm editing alone took 1.29 seconds
median and 1.73 seconds p95 on that set. The 2B model failed the command
preservation control and did not advance to the 73-clip editing comparison.
Neither correction model is enabled for automatic insertion.

The same FastFlowLM PID completed 25,240 XDNA commands during the 0.8B
text-only correction batch and 2,316 during the 2B text-only probes, with no
context errors. Before and after each run, the two-second idle controls
recorded zero completions. Together with the raw ASR counters, this verifies
NPU work for both stages. The measurements do not establish that all CPU
work is absent or that desktop insertion meets 3 seconds p95.

## XDNA-only development screen

The release requires local NPU inference. The CPU reference establishes a
quality comparison for NPU candidates. The follow-up used the original three
synthetic development clips. It evaluated changes in decoder behavior before
spending another run on natural speech.

| NPU configuration | English errors / words | German errors / words | Mixed errors / words |
| --- | ---: | ---: | ---: |
| Whisper Turbo, raw | 0/10 | 2/8 | 4/9 |
| Whisper Turbo, with glossary | 0/10 | 2/8 | 4/9 |
| R2T2, raw | 0/10 | 3/8 | 3/9 |
| R2T2, with glossary | 0/10 | 0/8 | 3/9 |
| Gemma 4 E2B Flash, audio only | 3/10 | 4/8 | 4/9 |
| Whisper Turbo followed by Gemma, original audio and draft | 0/10 | 2/8 | 4/9 |

The nine-term development glossary included expected terms, so these rows are
a check of the API and decoder response. It recovered the German technical term
for R2T2. Neither glossary recovered the German phrase in the mixed clip.
Explicit German and English language settings also failed to restore it.
Providing the audio and draft to Gemma produced the original Whisper wording.

Gemma's audio-only median API times ranged from 1.13 to 1.39 seconds across
three requests per clip. The existing FastFlowLM PID completed 4,404 XDNA
commands during the nine requests, with no context errors and no changes
during the two-second idle controls. This verifies accelerator work during
the request, with no per-operation placement breakdown. The
[Gemma artifact revision](https://huggingface.co/FastFlowLM/Gemma4-E2B-IT-NPU2/tree/b635aea7b33c1cd3eb2451ff76c72e5e65a2929e)
and [complete hashes](../packaging/fedora/models.json) are pinned. The
development results did not justify promoting these variants to release
qualification.

### Parakeet on XDNA

Built the native runner from xdna-engine `76774f6` on Fedora 44
with privately extracted XRT 2.26.89 and Strix Halo firmware 1.1.2.65.
The benchmark used MLIR-AIE `498f452a811`, IRON `ac44888ec179`, and the
public Peano wheel from `0006955eb0bd`. This is the stock compiler seed in
the upstream toolchain lock. All seven kernel artifact pairs passed the
package manifest and SHA-256 checks. The SHA-256 of the package checksum
list was `7a293218bbba1ba8784c2d6c679647ee0ac6172fb16b34d17460ceab00ee00f1`.
[Engine and toolchain pins](https://github.com/atassis/xdna-engine/blob/76774f610be1f315b28a6bce7ba084da4bde059e/toolchain.lock) ·
[Parakeet V3 ONNX weights](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/tree/8f23f0c03c8761650bdb5b40aaf3e40d2c15f1ce)

The test ran with the upstream `PARAKEET_HYBRID=1` option. XDNA ran the
encoder matrix operations. The CPU ran mel extraction, attention scores,
depthwise convolution, and TDT joint and decoder work. The server used five
hardware contexts. When the original FastFlowLM process held 12 contexts,
firmware rejected Parakeet's fifth with `EINVAL`. The user stopped FastFlowLM
for the benchmark. The Strix Halo driver declares a 16-context limit.
[Linux Strix Halo driver](https://github.com/torvalds/linux/blob/v7.2/drivers/accel/amdxdna/npu4_regs.c#L160-L173)

| Recognizer | German WER | English WER | Mixed WER | Both languages | Exact terms | Warm API p95 DE / EN / mixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Parakeet TDT V3, hybrid XDNA | 23/530 (4.34%) | 16/559 (2.86%) | 11/709 (1.55%) | 23/25 (92%) | 70/83 (84.3%) | 1.445 / 1.191 / 1.169 s |
| Whisper Turbo, VitisAI XDNA | 14/530 (2.64%) | 16/559 (2.86%) | 17/709 (2.40%) | 23/25 (92%) | 72/83 (86.7%) | 2.057 / 1.939 / 2.001 s |

Parakeet returned all 73 transcripts. Its server PID completed 41,400 XDNA
commands over the held-out batch and its warmup, with zero context errors
and zero deltas over the preceding two-second idle window. The separate
development batch completed 2,208 commands and measured 0.705–0.727 s per
request after warming. The held-out times measure local HTTP and exclude
recording, cleanup and keyboard insertion. Compiler work continued in the
background. Bilingual retention used the same reference review rubric.
Run SHA-256 was
`008d8b46bdbab3b42a4f9d03336b2e7789c6477ad29a2e197200cb159b3e7cc3`.

The separate default attention path loaded the RelPos kernels and
transcribed one short development clip in 1.111 s after warmup. The
held-out figures above apply to the hybrid runtime. AMD's published
demo uses XDNA for its encoder and the Radeon iGPU for decoding.
[AMD Parakeet demo](https://github.com/amd/RyzenAI-SW/blob/09a18d01bd14ea95bd66a4647590436f9c1ae8c3/Demos/ASR/Parakeet-TDT/README.md)

After the run, FastFlowLM was restarted in Whisper Turbo ASR mode on
loopback port 52625. The Parakeet server ran on loopback port 18770 with
model ID `parakeet-tdt-0.6b-v3`. Both endpoints transcribed the same
development WAV while resident together, with five live XDNA contexts
per PID and zero context errors.

## Shared whisper.cpp runtime on Fedora XDNA

Built [whisper.cpp v1.9.6](https://github.com/ggml-org/whisper.cpp/tree/v1.9.6)
with `WHISPER_VITISAI=ON` on Fedora 44. Used the published Linux FlexMLRT 1.8.0
bundle, portable XRT 2.25 userspace and the existing AMD driver. The Turbo GGML
file is the same FP16 checkpoint as the earlier CPU Turbo comparison.
The SHA-256 for AMD's
[encoder and cross-projection cache](https://huggingface.co/amd/whisper-large-v3-turbo-onnx-npu/blob/12ee7b646f266e00b9122541fe0a9edead6c1bf9/ggml-large-v3-turbo-encoder-vitisai.rai)
was `adf25e28c92846396b7eb61d781573780fff974b2a9bc6f21006d753c24d2c8b`.

VitisAI startup loaded the encoder and cross-projection on XDNA. The decoder
ran on CPU with six threads and GPU use disabled. The initial load under the
8 MiB hard memlock ceiling failed at a 64 MiB locked mapping. Applying
unlimited memlock to the isolated benchmark process allowed the model to
load. The serving process completed 148 XDNA commands during the warmup and
73 held-out attempts, with no context errors and zero new commands over the
preceding two-second idle control.

| Turbo path | German WER | English WER | Mixed WER | Both languages | Exact terms | Warm API p95 DE / EN / mixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| whisper.cpp VitisAI | 14/530 (2.6%) | 16/559 (2.9%) | 17/709 (2.4%) | 23/25 (92%) | 72/83 (86.7%) | 2.06 / 1.94 / 2.00 s |
| FastFlowLM XRT | 21/530 (4.0%) | 16/559 (2.9%) | 42/709 (5.9%) | 21/25 (84%) | 69/83 (83.1%) | 3.43 / 2.20 / 2.00 s |

VitisAI returned text for all 73 utterances. The independent bilingual AI
reference review is bound to the exact VitisAI run hash. It has the same
scope and human-adjudication limitation as the other runs. Three 3.7–4.0 s
development requests took 1.67–1.68 s each after warmup. These are single
requests per clip. The runtime changes encoder representation and decoding
implementation together; the improvement cannot be attributed to the
placement or the precision alone. The bilingual retention and exact-term
gates remain unmet.
