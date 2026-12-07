# NPU Dictation pilot

[Install pilot 0.1.0](pilot-release.md) on Fedora or Apple Silicon.

OpenWhispr handles recording, the shortcut, and keyboard insertion. On
Fedora, Parakeet V3 accepts the app's WebM/Opus upload directly. The pilot
launcher checks the running NPU model and gives the frontend a private
loopback connection. The Mac profile uses the Parakeet V3 Core ML
build with an in-memory audio adapter for WebM.

## Fedora KDE

Use the pinned OpenWhispr 1.12.2 x86_64 RPM and the staged Parakeet
XDNA runtime. The pilot needs Python 3, Bubblewrap, socat, and
`setsid` from Fedora's util-linux package. The
user-local installation also uses `rpm2cpio` and `cpio`.

```bash
bash scripts/run_dictation.sh --check
bash scripts/install_pilot.sh /path/to/OpenWhispr-1.12.2-linux-x86_64.rpm
```

Open **NPU Dictation Pilot** from the app menu. The installer verifies
the upstream RPM and extracts its desktop payload. The launcher
connects to the already-running Parakeet backend at
`127.0.0.1:18770`. Model staging and the XRT memory limit belong to
backend setup. [Fedora hardware results](../results/2026-12-07-fedora-qualification.md#parakeet-on-xdna)

The installer prepares the pilot's separate OpenWhispr profile with the
following **Self-Hosted** settings. An existing pilot profile keeps its
settings.

| Setting | Value |
| --- | --- |
| Server URL | `http://127.0.0.1:8765/v1` |
| Model | `parakeet-tdt-0.6b-v3` |
| Language | Automatic |
| Shortcut | `Ctrl+Alt+J`, toggle mode |
| Dictation cleanup | Off |

Use a disposable editor for the first paste. Grant microphone access
and approve KDE's keyboard permission when prompted. Close another OpenWhispr instance before
launching because the two profiles share its KDE shortcut component.
The profile keeps its config, data, and cache under
`${XDG_DATA_HOME:-$HOME/.local/share}/npu-dictation/pilot`.

If the app reports **No text transcribed** after you speak, check
**Settings → General → Microphone**. Select the input you are speaking
into by name, especially after changing KDE’s default input while the
pilot is running. Then retry in a scratch editor.

The isolated KDE test exercised the real shortcut, fresh portal consent,
and one paste from Parakeet. The installed pilot also passed a live
microphone and paste check in the host KDE session. Wider insertion,
focus-change, denial and in-memory retry acceptance remain open. On the
held-out corpus, Parakeet retained both languages in 23/25 utterances and
recovered 70/83 exact technical terms. This is a pilot while those release
gates are open.
[Desktop test](desktop-qualification.md#live-parakeet-dictation)

## macOS profile

Open the native Apple Silicon `.pkg` in Installer and choose your home
folder. If you have the ZIP, extract it and run `Install.command`. Open
**Finder → Home → Applications → NPU Dictation Pilot**. The launcher
starts the local Parakeet V3 service on demand, then opens the signed
OpenWhispr 1.12.2 app with its own profile. The Self-Hosted endpoint is
`http://127.0.0.1:8765/v1` and the model is `parakeet-tdt-0.6b-v3`.
Quit the earlier Whisper pilot before launching the new profile.

Press **Control+Option+J** to start and stop dictation. macOS may ask
for Microphone access to record and Accessibility access to paste.
Grant these under **System Settings → Privacy & Security** if needed.

### Manual Parakeet setup

Build the [FluidAudio worker](../scripts/macos_parakeet/README.md) and
prepare the pinned Parakeet Core ML model. Run the bridge with Python 3
and FFmpeg available.

```bash
python3 -m scripts.parakeet_audio_bridge \
  --worker /path/to/parakeet-worker --model-dir /path/to/parakeet-model
```

The adapter passes audio through memory and accepts up to 60 seconds
per clip. The Parakeet package returned the expected transcript from
WebM on the M5 Pro. [Mac pilot transport test](macos.md#packaged-parakeet-transport)

## What belongs in the app

| Keep in the pilot | Keep in development and qualification |
| --- | --- |
| One OpenWhispr payload and pilot profile | Voxtype and Handy reference clients |
| One active NPU recognizer and its verified runtime and weights | Other recognizers, alternate kernel builds and compiler caches |
| The private Fedora launch bridge or the Mac audio adapter | Raw audio, traces, and held-out benchmark outputs |
| Local shortcut and insertion permission | LLM correction experiments |

The stopped VitisAI Parakeet SDK experiment and the temporary kernel build
tree can be removed once the retained bundle and provenance are verified.
The active Fedora pilot needs the staged Parakeet runner, encoder weights,
XRT libraries, kernel package and launch configuration. FastFlowLM's
separate temporary tree still serves port 52625 and should be retained for
that service. Keep the report and frozen evaluation records with development
data, outside the installed app.

For correction research, use the separate-endpoint preview to keep the raw
Parakeet text and inspect the proposal. The existing correction trials
changed some meanings and command flags, and concurrent models can consume
the Strix Halo context budget. [Correction preview](voice-pipeline.md#run-the-fedora-correction-preview)
