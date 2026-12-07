# NPU Dictation Pilot 0.1.0

Both builds use OpenWhispr 1.12.2 with local Parakeet TDT 0.6B V3.
The encoder runs on AMD XDNA2 on Fedora and Apple Neural Engine on
macOS. Decoding uses the CPU. Cleanup is disabled in both profiles.

The repository contains source, model pins and packaging recipes. Use the
[Fedora build instructions](../packaging/fedora/README.md#build-the-pilot-rpm)
or the [Mac build instructions](../packaging/macos/README.md#build-the-zip-from-source)
if you need to create the installer locally.

## Fedora 44 KDE on Strix Halo

Install the pilot RPM with `sudo dnf install ./npu-dictation-pilot-0.1.0-1.fc44.x86_64.rpm`.
It supplies the **NPU Dictation Pilot** menu entry and uses a separate
OpenWhispr profile. It expects Parakeet
to be serving on `127.0.0.1:18770`. The running pilot on the tested host
can keep its current backend.

For a fresh staging of the tested backend, install FFmpeg, extract the
private XDNA runtime archive as your regular user, then start the server
from an account session with the configured locked-memory limit.
The fresh runtime check used a 32 GiB memlock limit on Fedora kernel
`7.2.13-200.fc44`, the in-tree `amdxdna` driver and the same Strix Halo
device. This native executable and its XCLBINs are built for that host
configuration. The runtime archive includes the staged AMD plugin for
the user's local use.

```bash
tar --zstd -xf npu-dictation-xdna-runtime-0.1.0.tar.zst
./npu-dictation-xdna-runtime-0.1.0/serve-parakeet --check
./npu-dictation-xdna-runtime-0.1.0/serve-parakeet
```

With the service running, open **NPU Dictation Pilot** and use
**Ctrl+Alt+J** to start and stop. If KDE's default input has changed,
select the recording device by name under **Settings → General → Microphone**.

## Apple Silicon Mac

Open the arm64 `.pkg` in Installer and choose your home folder. A ZIP
with `Install.command` is also available. The pilot uses Python 3 from
Apple Command Line Tools and installs in the user's home directory.
Open **NPU Dictation Pilot** from your home **Applications** folder.
The launcher starts the bundled Core ML Parakeet service on demand.
In a text editor, press **Control+Option+J** to start and stop.
Allow OpenWhispr under **System Settings → Privacy & Security → Microphone**
and **Accessibility** if prompted.

## Check the local endpoint

With the pilot running, check that its loopback endpoint lists
`parakeet-tdt-0.6b-v3`. Run the Fedora command from the host, outside the
private frontend namespace.

```bash
# Fedora
curl -fsS http://127.0.0.1:18770/v1/models
# macOS
curl -fsS http://127.0.0.1:8765/v1/models
```

Use a scratch editor for the first live microphone-to-paste check.
Report which input you used and whether the text appeared in the editor.

## Verification

- Fedora RPM digests and unpacked payload passed. The existing Fedora
  installation completed a physical microphone-to-paste check. The
  unpacked release backend also returned two expected WebM transcripts
  and completed 1,104 XDNA commands with zero errors.
- The extracted Apple Silicon ZIP installed in a clean test home. The
  installed Parakeet stack returned three expected WebM transcripts.
  Process sampling of the packaged worker executable captured ANE
  requests. The first Mac pilot completed a live microphone-to-paste
  check with Whisper before the Parakeet switch.
- The native Apple Silicon `.pkg` installed into the current user's home
  on the M5 Pro, preserved the existing profile, and relaunched the local
  service. The installed Parakeet service returned the expected transcript
  for a synthetic WebM clip.
- The repository passed 40 tests with the pinned Fedora frontend RPM
  and Fedora namespace tests enabled.

The multi-app reliability, focus-change, permission-denial and retry
criteria remain open.
