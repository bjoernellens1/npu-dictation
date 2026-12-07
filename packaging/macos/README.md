# NPU Dictation Pilot for Apple Silicon

Open the native `.pkg` in Installer and choose your home folder. The
package installs into your account without administrator access. If
you have the ZIP, extract it and open `Install.command`. Apple Command
Line Tools provide Python for the local audio adapter. The shipped
frontend is OpenWhispr 1.12.2.

For a trusted local build, you can also install from Terminal.

```bash
installer -pkg npu-dictation-pilot-0.1.0-macos-arm64.pkg -target CurrentUserHomeDirectory
```

Open **NPU Dictation Pilot** from your home **Applications** folder.
Quit the earlier Whisper pilot first if it is open. Press
**Control+Option+J** to start and stop dictation. macOS may ask you to
allow OpenWhispr under **Privacy & Security → Microphone** and
**Privacy & Security → Accessibility**.

The app sends recordings to `http://127.0.0.1:8765/v1` with model
`parakeet-tdt-0.6b-v3`. The loopback service runs FluidAudio v0.18.5
with the Apple Neural Engine enabled for the Core ML encoder. The
decoder and joint model run on the CPU. Cleanup is disabled in the
supplied profile. The adapter decodes audio in memory.

The package includes the Core ML conversion of NVIDIA Parakeet TDT 0.6B
V3 from FluidInference, revision `7dd20fe6b1797d35f5e3307e8b1732d9a178edfe`.
The model is licensed under CC BY 4.0. The supplied FFmpeg distribution
includes its build information and license notices.
[NVIDIA base model](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) ·
[FluidInference model conversion](https://huggingface.co/FluidInference/parakeet-tdt-0.6b-v3-coreml/tree/7dd20fe6b1797d35f5e3307e8b1732d9a178edfe) ·
[FFmpeg build](https://github.com/myndrai/myndr-ffmpeg-lgpl/releases/tag/n7.1.1-4)

## Build the ZIP from source

Run the following from the repository root on Apple Silicon. Use Swift
6.2 or newer and the `hf` CLI from `huggingface_hub`.

```bash
assets="$PWD/dist/assets"
mkdir -p "$assets"
curl -fL -o "$assets/OpenWhispr-1.12.2-arm64-mac.zip" \
  https://github.com/OpenWhispr/openwhispr/releases/download/v1.12.2/OpenWhispr-1.12.2-arm64-mac.zip
curl -fL -o "$assets/ffmpeg-7.1.1-macos-arm64.zip" \
  https://github.com/myndrai/myndr-ffmpeg-lgpl/releases/download/n7.1.1-4/ffmpeg-7.1.1-macos-arm64.zip
printf '%s  %s\n' 31a56b291f0a91dc43d0d79d2a3d326b4c3bc1915a424b361ca6af6b791cc5fc \
  "$assets/ffmpeg-7.1.1-macos-arm64.zip" | shasum -a 256 -c
ditto -x -k "$assets/ffmpeg-7.1.1-macos-arm64.zip" "$assets/ffmpeg"

hf download FluidInference/parakeet-tdt-0.6b-v3-coreml \
  --revision 7dd20fe6b1797d35f5e3307e8b1732d9a178edfe --local-dir "$assets/parakeet-model" \
  --include 'Encoder.mlmodelc/*' 'Preprocessor.mlmodelc/*' \
    'Decoder.mlmodelc/*' 'JointDecisionv3.mlmodelc/*' parakeet_vocab.json
curl -fL -o "$assets/FluidAudio-LICENSE" \
  https://raw.githubusercontent.com/FluidInference/FluidAudio/84f3724aa6fd7b53cb90360270acdf0276665fb4/LICENSE

swift build --disable-keychain --package-path scripts/macos_parakeet -c release --product parakeet-worker
worker_dir=$(swift build --package-path scripts/macos_parakeet -c release --show-bin-path)
bash packaging/macos/build_pilot_zip.sh \
  "$assets/OpenWhispr-1.12.2-arm64-mac.zip" "$worker_dir/parakeet-worker" \
  "$assets/parakeet-model" "$assets/FluidAudio-LICENSE" "$assets/ffmpeg" "$PWD/dist"
```

The build checks the frontend archive hash, the signed OpenWhispr
bundle and the 21 pinned model files. The ZIP is written to `dist/`.

## Build the native `.pkg`

Wrap the ZIP from the current build in a native Installer package.

```bash
bash packaging/macos/build_pilot_pkg.sh \
  dist/npu-dictation-pilot-0.1.0-macos-arm64.zip dist
installer -dominfo -pkg dist/npu-dictation-pilot-0.1.0-macos-arm64.pkg
```

Installer should list only `CurrentUserHomeDirectory`. The launcher
creates the private profile and user LaunchAgent on the first run.
The recipe produces an unsigned `.pkg` for local installation. For
outside distribution, use Developer ID signing and Apple notarization.
[Apple's packaging and signing guide](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution)
