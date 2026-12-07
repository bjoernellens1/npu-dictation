# Speech qualification

Run FastFlowLM 1.0.14 with Whisper Large V3 Turbo and `r2t2:1.7b`, then run Handy with CPU Parakeet V3. Use identical audio, automatic language selection where available, and disable text refinement, model-specific prompts and vocabulary hints. Record the OS, device, model artifact SHA-256, runtime version, threads or device configuration, and any concurrent workload alongside the score. Keep the primary campaign separate from concurrent SceneWeave measurements.

## Freeze the corpus

Keep original recordings, transcripts, manifest and review files in a private directory outside the checkout or under ignored `results/raw/`. Record the source, license or speaker consent, utterance provenance and corpus version. Use natural human speech for held-out recordings. Review the reference and labels against the audio before running any recognizer. Record whether the speech is spontaneous, read, or re-recorded from transcripts. A public benchmark held out from this project may overlap upstream model training.

- Use at least 20 held-out utterances in each of `de`, `en` and `mixed`. Include technical names and commands in each condition. Include multiple speakers and a variety of vocabulary and phrasing. Use development recordings for tuning and the API warmup.
- Include German-to-English and English-to-German switches, including switches within a sentence in both directions. Use contiguous clips and annotate the switch direction as heard. A technical borrowing or proper name by itself provides insufficient evidence for the mixed condition.
- Freeze complete human reference text and mark each technical term or command occurrence before examining output. Record an exact surface form from the reference. Mark repeated occurrences by repeating the term in the list. Use different utterances for development and held-out.
- Store audio as 16 kHz, mono, signed PCM16 WAV. Freeze the converted WAV SHA-256. A clip should contain one complete dictated utterance.

Example manifest row in a file named `corpus.json`:

```json
{
  "corpus": "Fedora dictation corpus v1, speaker consent recorded locally",
  "utterances": [
    {
      "id": "mixed-01",
      "condition": "mixed",
      "split": "heldout",
      "speech": "natural",
      "wav": "heldout/mixed-01.wav",
      "sha256": "<64 lowercase hexadecimal digits>",
      "reference": "Öffne das Terminal and run git status.",
      "terms": ["git status"],
      "switches": [{"direction": "de-en", "within_sentence": true}]
    }
  ]
}
```

Set `split` to `development` for dev material and `speech` to `synthetic` where applicable. Mixed switch directions are `de-en` and `en-de`. Omit `switches` for single-language speech. WAV paths are relative to the manifest. The runner checks conditions, split overlap, WAV format and digests before transmitting any audio. The corpus author is responsible for the accuracy of the audio labels and independence from tuning.

## Capture each recognizer

Use a private working directory with a restrictive umask. Keep runtime configuration and hardware placement evidence with each run. Specify a new output file for each measurement.

```bash
umask 077
python3 scripts/qualify_speech.py run /private/corpus/corpus.json \
  --base http://127.0.0.1:52625/v1 --model whisper-v3:turbo \
  --backend fastflowlm-1.0.14-whisper --out /private/corpus/whisper-run.json
```

Repeat against the FastFlowLM port serving `r2t2:1.7b`. Use the same frozen manifest for the local Handy reference. A trusted local command adapter can accept a verified WAV as its final argument and emit one JSON object with `text` and nonnegative measured `seconds`. Place `--command` and its arguments last. The runner supplies a temporary WAV in a private directory, invokes the adapter without an intermediate shell, and removes the temporary file afterward.

```bash
python3 scripts/qualify_speech.py run /private/corpus/corpus.json \
  --model parakeet-tdt-0.6b-v3 --backend handy-cpu \
  --out /private/corpus/parakeet-run.json \
  --command /absolute/path/to/local-handy-adapter
```

The runner sends one unscored development warmup, then one measured request per selected utterance. `--split development` selects development clips for a smoke run. The HTTP client uses numeric loopback, disables proxies and redirects, and sends audio without a language or prompt. HTTP latency spans request through JSON response. A command adapter supplies its own measurement scope, such as Handy's internal warmed inference time. The runner also records the adapter invocation wall time, which covers process startup and app work inside the adapter. Keep scope explicit when comparing latency. Desktop stop-to-insertion latency has its own measurement.

## Review and score

A bilingual reviewer compares each mixed hypothesis with its reference and source audio. Mark `true` when substantive speech from both languages remains in the original languages. Mark `false` when either language is translated, dropped, or reduced to a name or loanword. Word substitutions are counted independently in WER. Ideally review anonymized outputs against a pre-agreed rubric. Save one private review per exact run, with all mixed IDs represented and the run digest from `sha256sum`.

```json
{
  "run_sha256": "<SHA-256 of private run JSON>",
  "reviewer": "reviewer ID",
  "decisions": {"mixed-01": true, "mixed-02": false}
}
```

```bash
python3 scripts/qualify_speech.py score /private/corpus/corpus.json \
  /private/corpus/whisper-run.json \
  --mixed-review /private/corpus/whisper-review.json
```

The aggregate report contains counts and digests. Review it before sharing; preserve the private scoring inputs locally. Each condition gets corpus WER (total Levenshtein edits divided by total reference words), with NFC normalization, Unicode case folding and punctuation excluded. Marked term recall counts exact case- and punctuation-sensitive technical expressions, capped at the marked occurrence count per utterance. Latency reports median and nearest-rank p95 for successful requests. Failed requests count as word deletions and fail the gate.

The gate requires a successful warmup, complete held-out results, WER ≤15% in all three conditions, both languages preserved in ≥95% of mixed utterances, and ≥95% marked term recall across the corpus. A development run or an unreviewed run can produce an aggregate report and exits with status 1. Invalid or mismatched inputs exit with status 2. Compare reports with the same manifest SHA-256 and keep per-backend mixed reviews bound to their own run SHA-256. The release requires NPU placement evidence in addition to passing scores. Report CPU results as a comparison arm.
