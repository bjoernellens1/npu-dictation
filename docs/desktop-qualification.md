# Fedora KDE Wayland desktop qualification

Run this comparison after a FastFlowLM model passes the held-out speech gate. Give both clients the same qualified model and loopback bridge at `http://127.0.0.1:8765/v1`, or substitute the actual bridge address in both configurations. Use a disposable Fedora 44 x86_64 KDE Wayland session and the package's private-network launch configuration. Use the same nonconflicting shortcut for both clients, for example `Ctrl+Alt+J`, and run one client at a time.

## Candidate artifacts

Both upstream RPMs were downloaded and their SHA-256 digests matched the GitHub release asset metadata. For a test extraction, verify the digest first and extract to a scratch directory with `rpm2cpio` and `cpio`. Keep the upstream notices with the selected payload. OpenWhispr's RPM post-install changes `/dev/uinput` access, adds the installer to the `input` group, and can enable a ydotool service. Use the verified payload with the bundle's own installation hooks so that the KDE portal is the approval path. [OpenWhispr 1.12.2 release](https://github.com/OpenWhispr/openwhispr/releases/tag/v1.12.2) · [OpenWhispr RPM scriptlet](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/resources/linux/after-install.sh) · [Voxtype 1.3.2 release](https://github.com/peteonrails/voxtype/releases/tag/v1.3.2)

| Candidate RPM | SHA-256 | Pinned source commit |
| --- | --- | --- |
| `OpenWhispr-1.12.2-linux-x86_64.rpm` | `c76bbd49843113258a0e9ca8d7f1583e8756ffcc5b261af5a2ed5733cf53373f` | `84dd025d4c0b3974e63f8687421fc4a28e24c0d9` |
| `voxtype-1.3.2-1.x86_64.rpm` | `05f5c0969f42864bcaacc0fb56293ce2ec61b113be10fe98fa1bccf8753e2c08` | `7e856650c75f0a04ca3218be4c3562c85c61fa69` |

## OpenWhispr 1.12.2

- Under **Speech to Text → Dictation**, choose **Self-Hosted**. Set **Server URL** to `http://127.0.0.1:8765/v1`, set **Model** to the qualified identifier, and use automatic language detection and batch transcription. The recorded file is normally WebM/Opus. The bridge must accept that and return JSON with a `text` field. [Custom ASR protocol](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/examples/custom-asr-shim/README.md)
- Turn off **Language Model → Dictation Cleanup**, translation, voice assistant, and custom dictionary or snippet expansion for the comparison. Enable **Automatic pasting** and **Keep transcription in clipboard**. Disable usage analytics, model list updates and syncing. Disable disk audio retention for the inference failure test.
- Set the dictation shortcut to the chosen key combination in toggle mode. Verify the app is using KDE KGlobalAccel. Repeat the shortcut checks in hold-to-talk mode, where the KDE implementation listens for press and release for dictation. Restore toggle mode for the timed comparison. [KDE shortcut implementation](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/helpers/kdeShortcut.js#L187-L224)
- The Linux paste helper can request KDE RemoteDesktop permission. Test both a fresh grant and denial and record the actual output driver. The verified RPM helper advertises `portal-keysym-v1`, `portal-cancel-v1`, and `portal-approval-v1`.

## Voxtype 1.3.2

Copy [the comparison profile](../examples/desktop/voxtype-kde.toml) to the disposable user's `~/.config/voxtype/config.toml` and set the qualified model identifier and bridge address. It uses the remote Whisper engine as a batch HTTP transport for the selected recognizer. Voxtype sends a mono 16 kHz WAV to `/v1/audio/transcriptions`. Batch dictation requests `response_format=json`. [Remote transcriber](https://github.com/peteonrails/voxtype/blob/v1.3.2/src/transcribe/remote.rs)

Run the daemon via the isolated launch configuration. In KDE **System Settings → Shortcuts**, add a command shortcut to `voxtype record toggle`. The test uses KDE's keyboard shortcut settings and leaves the built-in evdev capture disabled. Test toggle only for this candidate because KDE's custom command shortcut has no key-release binding. The profile enables desktop recording and processing notifications for feedback. [KDE shortcut instructions](https://github.com/peteonrails/voxtype/blob/v1.3.2/README.md#kde-plasma-kwin)

The profile uses `wl-copy` and the XDG RemoteDesktop portal through `eitype`. Install the helper separately in the test profile with `cargo install --locked --version 0.2.2 --root /path/to/test-prefix eitype` (Fedora build dependency `libxkbcommon-devel`). Include its `bin` directory in the isolated launcher's `PATH` and leave `LIBEI_SOCKET` unset. Confirm a fresh consent prompt. The terminal-aware paste setting uses `Ctrl+V` for graphical editors and `Ctrl+Shift+V` for Kitty. The profile leaves the transcript on the clipboard after a failed paste. If the clipboard write also fails, Voxtype keeps an undelivered transcript in its private local state directory. Use non-sensitive test audio and discard the test profile afterward. [eitype 0.2.2](https://docs.rs/crate/eitype/0.2.2) · [Voxtype output configuration](https://github.com/peteonrails/voxtype/blob/v1.3.2/docs/CONFIGURATION.md#output)

## Test procedure

1. Record OS, kernel, Plasma, KWin, portal and target app versions, package and model digests, model identifier, driver, keyboard layout, session type, test condition and UTC time. Use separate application profiles for the two candidates and a fresh portal consent state for each denial test. Confirm session bus and PipeWire access inside the launcher's loopback-only network namespace. The normal host network must be unavailable to the frontend.
2. Open an unsaved Kate document, a Firefox textarea in a local test page, and a Kitty window running a disposable input program such as `python3 -c 'input("Dictation test> ")'`. Warm the backend with throwaway development speech. With paste consent granted, run ten consecutive 3–5 second dictations in each app. Include German diacritics, mixed speech and technical words. Press the shortcut while the target has focus, check the recording indication on start and stop, and verify exact insertion once into the intended field. A duplicate, wrong-window input, paste with no visible text, extra Enter or missed toggle counts as a failure. Compare inserted text with the recognizer's response for transport and insertion checks. Use the separate held-out score for speech accuracy.
3. Measure stop-to-insertion from the initiating key event (release for hold-to-talk) to first visible complete insertion. Use timestamps from the same clock, for example frame indices from a consented recording of only the test display synchronized to the stop event. Count failed attempts in the reliability denominator and record their timeouts. Report the nearest-rank p95 for successful warmed attempts per app and pooled. The target is ≤3 seconds, alongside ten consecutive successful insertions in each app. Repeat under an existing SceneWeave workload and report those timings and reliability separately, with the workload identified. Do not mix API timing with desktop timing.
4. Delay a successful transcription response in the isolated test bridge. Start in one field, switch to another window before stopping, then repeat with the switch after stopping while inference is pending. Repeat for two different fields in the same window and with a focus switch during the portal prompt. For each, the transcript must remain available to copy and the unintended field must receive zero keystrokes or text. Check the UI and changed fields, because a helper's exit status only proves that it dispatched events.
5. With a fresh portal state, deny paste permission. Verify the result is still available to copy, neither target receives synthetic keys, and no alternate injection driver runs. Restart the frontend and repeat to check that stored consent and denial are handled correctly. This test must use the same device, session bus and helper permissions shipped by the candidate bundle.
6. Force the isolated test bridge to return an inference error for a valid recording. Confirm an actionable error is visible and no transcript is inserted. Restore normal inference and retry the exact retained recording without opening the microphone again. Check that the recording remained in memory and was never written to a recording or history file.
7. Repeat the passing profile from a clean install through explicit setup, interrupted setup and retry, offline relaunch, and uninstall. During successful packaged dictations, compare completed XDNA commands for the serving process before and after the request, with idle control intervals. [Accelerator monitoring](monitoring.md)

Keep raw voice, text, logs and screen captures in private local storage. Publish the outcome counts, timing distributions, stage, scope and exact blockers. Select OpenWhispr if it passes. Select Voxtype if OpenWhispr fails and Voxtype passes. If both fail, record which gates fail before selecting a patch target.

## Current evidence and suspected blockers

The Fedora host has a Wayland KDE session, Plasma and KWin `6.7.5`, desktop portal `1.22.1`, the KDE portal backend, and Kate, Firefox and Kitty. `wl-copy` and `kdotool` are installed. Browser/editor insertion, focus and denial behavior require a disposable session and a qualifying backend. The extracted Voxtype executable reports `1.3.2` and the OpenWhispr helper exposes the portal capabilities listed above. In a separate loopback-only Bubblewrap namespace, Voxtype’s file transcription command used this profile to send one multipart `json` request containing a 16 kHz mono PCM WAV and the expected model to a test server. It printed the returned text. This exercised the transport without contacting FastFlowLM. `eitype` 0.2.2 also built and reported its version.

- OpenWhispr's plain dictation calls `safePaste` without a captured target. Its selection-edit flow has a separate validated-target path. The clipboard helper can fall through after portal denial to ydotool or its bundled uinput injection. The host test account has write access to `/dev/uinput`. Exercise focus and denial before allowing this candidate to insert automatically. [Dictation result handler](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/hooks/useAudioRecording.js#L1000-L1120) · [Linux paste fallback](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/helpers/clipboard.js#L2050-L2150)
- Voxtype's paste path looks at current focus to choose the terminal-specific keybinding after the transcription has returned. It does not check the window that had focus at recording start. Treat the delayed focus test as a selection gate. [Voxtype paste implementation](https://github.com/peteonrails/voxtype/blob/v1.3.2/src/output/paste.rs#L771-L825)
- Both pinned candidates' normal failure recovery uses local disk retention. OpenWhispr clears its last audio blob after handing failure to history and also clears it when retention is disabled. Voxtype's failed-recording notification offers a retry from a saved WAV, or drops it when disk saving is disabled. The memory-only retry contract remains open. [OpenWhispr recording failure handler](https://github.com/OpenWhispr/openwhispr/blob/v1.12.2/src/helpers/audioManager.js#L5043-L5108) · [Voxtype failed recording handler](https://github.com/peteonrails/voxtype/blob/v1.3.2/src/daemon.rs#L3579-L3623)

### Direct OpenWhispr transport to FastFlowLM

The Fedora FastFlowLM 1.0.14 server accepted OpenWhispr's self-hosted
request format at `http://127.0.0.1:52625/v1` with model
`whisper-v3:turbo`. A synthetic development clip was encoded as
48 kHz mono WebM/Opus and submitted as multipart `audio.webm` with
automatic language selection. The server returned HTTP 200 and the
expected transcript in 0.945 seconds. The process recorded 986
submissions and 986 completions during the test, with zero context
errors and zero command deltas over a preceding two-second idle window.
The request went directly to FastFlowLM, with cleanup disabled.
[OpenWhispr self-hosted protocol](https://github.com/OpenWhispr/openwhispr/blob/main/examples/custom-asr-shim/README.md)

The pinned OpenWhispr RPM also completed one live synthetic dictation in
an isolated Fedora KDE session. The registered `Ctrl+Alt+J` shortcut
started and stopped capture. KDE reused its approved Remote Desktop
permission and the focused disposable editor recorded exactly one paste
of the expected transcript with the app's trailing separator space.
The test used FastFlowLM Whisper Turbo over the self-hosted API, automatic
language, and cleanup disabled. A byte relay crossed the test namespace
without changing the request or response. The FastFlowLM PID completed
1,355 XDNA commands with zero errors and an unchanged two-second idle
baseline. OpenWhispr logged 4.072 s for transcription processing and
0.504 s for paste in that single first-run sample. Focus changes,
permission denial and retry retention remain open.

### Live Parakeet dictation

The pinned OpenWhispr app sent WebM/Opus directly to Parakeet V3. In a
fresh isolated KDE session, the registered `Ctrl+Alt+J` shortcut
started and stopped one synthetic recording. KDE requested Remote
Desktop permission and the focused disposable editor recorded exactly
one paste of the expected transcript after approval. OpenWhispr logged
0.862 s of transcription processing and 1.971 s of paste processing,
including the consent step. This was one first-run sample. The Parakeet
PID recorded 552 submissions and 552 completions with zero errors
through the test. Its counters stayed flat during the preceding
two-second idle sample. [Pilot setup](app.md#fedora-kde)

On 2026-12-07, the installed pilot also completed a physical-microphone
dictation in the host KDE session. The app opened the USB microphone,
logged a successful paste, and the user confirmed the result. Earlier
attempts opened the built-in digital microphone and returned an empty
transcript. This was a single live microphone and insertion check.
