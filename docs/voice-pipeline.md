# Local dictation correction before insertion

The dictation pilot leaves cleanup off. This page describes an explicit
preview experiment.

Run speech recognition first, then send the completed transcript to a small FastFlowLM model for correction. Keep the two stages on the same private workstation. FastFlowLM can serve an ASR model and a chat model from one process through `/v1/audio/transcriptions` and `/v1/chat/completions`. Keep the recognizer's raw result available during correction and apply the existing KDE shortcut, focus, and paste-permission checks to the text chosen for insertion. [FastFlowLM CLI, pinned release](https://github.com/ROCm/FastFlowLM/blob/v1.0.14/docs/docs/instructions/cli.md#-asr-automatic-speech-recognition) · [KDE qualification](desktop-qualification.md)

## Run the Fedora correction preview

Use the [pinned model setup](../packaging/fedora/README.md) to stage Whisper
Turbo and either Qwen3.5 candidate. The same FastFlowLM process can load both
at startup by taking the chat model as a positional argument and the speech
model after `--asr`. Test with a disposable recording or transcript on
loopback. The preview produces JSON containing raw and proposed text and
marks any changed proposal for review. Pipe or redirect its output only to
private local storage.

```bash
python3 -m scripts.refine_dictation --base http://127.0.0.1:52625/v1 \
  --asr-model whisper-v3:turbo --model qwen3.5:0.8b --audio /private/sample.wav
printf '%s\n' 'Open Kate, no, I mean open Firefox.' | \
  python3 -m scripts.refine_dictation --base http://127.0.0.1:52625/v1 --model qwen3.5:2b
```

To preview correction of a Parakeet transcript, give the ASR and chat
endpoints separately. The preview keeps the raw transcript and marks
changed text for review. The NPU must have enough contexts to load both
models.

```bash
python3 -m scripts.refine_dictation --audio /private/sample.wav \
  --asr-base http://127.0.0.1:18770/v1 --asr-model parakeet-tdt-0.6b-v3 \
  --base http://127.0.0.1:52625/v1 --model qwen3.5:0.8b
```

The [measured Fedora experiment](../results/2026-12-07-fedora-qualification.md#pre-insertion-llm-correction)
exercised both stages on XDNA. The correction candidates are for preview
evaluation. Apply the tests below before enabling a model for insertion.

## OpenWhispr 1.12.2 setup

1. In **Speech to Text → Dictation**, choose **Self-Hosted** and enter `http://127.0.0.1:8765/v1` and the recognizer's model tag. Use automatic language detection and batch transcription. The URL must point to the launcher’s loopback interface.
2. In **Language Model → Dictation Cleanup**, turn on **Enable text cleanup** and choose **Self-Hosted**. Use the same base URL and the correction model’s exact tag. The cleanup key can be blank when the local bridge requires no key. The regular dictation shortcut uses the cleanup route. Keep the separate voice assistant route disabled for this test. [OpenWhispr inference settings](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/components/settings/InferenceConfigEditor.tsx#L294-L309) · [Self-hosted cleanup client](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/services/ai/inferenceProviders/lan.ts#L7-L31)
3. Enable **Disable Thinking** where the selected model exposes it. Verify the pinned server’s response properties with the actual client request. OpenWhispr's LAN client sends nested `reasoning.effort` and `chat_template_kwargs.enable_thinking` when suppressing thinking. FastFlowLM 1.0.14 documents `think: false` or `reasoning_effort: "none"`, and recognizes the template flag for Qwen3.5. The client can request at least 4,096 output tokens. A cleanup-specific adapter can use a smaller verified budget and the server's canonical thinking switch. [OpenWhispr request parameters](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/services/ReasoningService.ts#L427-L464) · [OpenWhispr thinking options](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/services/ai/thinkingSuppressionDialects.ts#L102-L114) · [FastFlowLM 1.0.14 thinking controls](https://github.com/ROCm/FastFlowLM/blob/v1.0.14/docs/docs/instructions/server/reasoning_and_tools.md#-turning-thinking-on-and-off)

OpenWhispr reads `choices[0].message.content`, rejects truncation and empty text, and uses the pre-correction text when cleanup fails. Its built-in prompt handles spoken self-corrections and formatting and treats ordinary questions and instructions as dictated text. Its default duplicate-transcript check detects a particular repetition pattern. A custom prompt bypasses that check. Application debug logs can contain transcript data, so use normal log levels and private test artifacts. [OpenWhispr cleanup dispatch and validation](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/services/ReasoningService.ts#L626-L708) · [Fallback](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/helpers/audioManager.js#L3738-L3805) · [Cleanup prompts](https://github.com/OpenWhispr/openwhispr/tree/v1.12.2/src/locales)

## Correction behavior to borrow

- **Voxtype 1.3.2** validates a JSON list of bounded replacements. Each edit has `find`, `replace` and `reason` strings. `find` must identify a unique exact span in the original, `reason` must be nonempty, and resolved spans must be disjoint. The app applies the complete validated list together, or uses the original transcript on failure. Its OpenAI-compatible post-processing backend can use the same local chat route. These structural checks leave semantic fidelity to validation and evaluation. [Configuration](https://github.com/peteonrails/voxtype/blob/7e856650c75f0a04ca3218be4c3562c85c61fa69/docs/CONFIGURATION.md#L3282-L3350) · [Validator](https://github.com/peteonrails/voxtype/blob/7e856650c75f0a04ca3218be4c3562c85c61fa69/src/output/post_process.rs#L527-L609)
- **TuxTalk** gives spoken changes of mind a narrow correction path. It checks the edit and uses the original words when the result changes other material. Its examples distinguish explicit voice punctuation from literal punctuation words. [TuxTalk](https://github.com/ronb1964/TuxTalk#what-it-does)
- **Fono** gives dictation polishing its own backend setting distinct from the assistant. The polish stage accepts a locally served OpenAI-compatible endpoint. [Fono provider configuration](https://github.com/bogdanr/fono/blob/main/docs/providers.md#polish)

Keep the correction request stateless and tool-free. Permit local punctuation, transcription-error fixes supported by the text, and explicit in-utterance revisions. Preserve names, technical terms, negation, numerical values, command syntax, and language spans unless the speaker explicitly corrects the span. Keep natural-language questions and instructions as document text. Treat `[]` as a valid edit list when the raw text is already suitable. A misplaced keyboard focus or denied consent must leave selected output available to copy. In Kitty, verify text lands at the cursor with an explicit user keypress required to submit it.

## Qualification

Use the same held-out recordings and raw ASR outputs for both arms. Measure raw-transcript WER separately. Score correction against an independently written intended-text reference covering German, English and both switching directions, with and without explicit changes of mind. Count technical terms and mixed-language preservation in both arms. Include literal punctuation words, numerals and flags, quoted questions, and dictation that sounds like a request to an assistant. Check each resulting command string exactly. Record corrections that change meaning, rejections that safely use the original text, and completion failures. Preserve the existing raw speech gate while the downstream correction stage is evaluated. [Speech qualification](speech-qualification.md)

Time ASR and correction separately in the warmed process. During separate audio and text requests, sample completed XDNA commands for the serving process with idle control windows. That evidence is needed for both stages even when they share one FastFlowLM PID. Record stop-to-insertion separately in the actual launcher with correction enabled and during the existing SceneWeave workload. [Accelerator monitoring](monitoring.md) · [Desktop qualification](desktop-qualification.md)
