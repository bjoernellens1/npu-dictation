# Fedora runtime packaging inputs

## Build the pilot RPM

Run from the repository root on Fedora 44 x86_64. Install `rpm-build`,
`cpio` and `desktop-file-utils`, then get the pinned OpenWhispr RPM.

```bash
mkdir -p dist
curl -fL -o dist/OpenWhispr-1.12.2-linux-x86_64.rpm \
  https://github.com/OpenWhispr/openwhispr/releases/download/v1.12.2/OpenWhispr-1.12.2-linux-x86_64.rpm
bash packaging/fedora/build_pilot_rpm.sh dist/OpenWhispr-1.12.2-linux-x86_64.rpm dist
```

The build verifies the upstream RPM checksum, extracts the published
payload and runs no upstream installation scriptlets. The pilot launcher
expects the local Parakeet V3 endpoint on `127.0.0.1:18770`. See the
[installation guide](../../docs/pilot-release.md#fedora-44-kde-on-strix-halo).

## Stage the qualified XDNA runtime

If you have the qualified xdna-engine build tree and local AMD XRT
installation used for the pilot, you can stage the matching private
runtime archive. The input directory must contain the engine binary in
`src/rust/target/release`, the model and engine tree under `src/`, the
verified `runtime-seed/`, the active `engine.toml`, the local `xrt-root/`
and the ONNX Runtime wheel environment under `venv/`. The command
checks the exact qualified binary digest before building the archive.

```bash
bash packaging/fedora/build_runtime_bundle.sh /path/to/qualified-xdna-stage dist
```

The [Fedora qualification notes](../../results/2026-12-07-fedora-qualification.md#parakeet-on-xdna)
record the runtime, model and driver revisions. Obtain the AMD files from
AMD for your local installation. A clean clone contains the packaging
recipe and needs those local runtime inputs to create the XDNA archive.

## Other Fedora packaging inputs

The user-local pilot installer is separate from the system inference package.
It extracts the pinned OpenWhispr RPM and initializes a fresh pilot profile
with known local settings. The seed contains only LevelDB renderer preferences
produced for OpenWhispr 1.12.2. It carries no audio, history, account data, or
portal permissions. The installer preserves existing profile databases.
[Pilot setup](../../docs/app.md#fedora-kde)

These inputs are for a Fedora 44 x86_64 bundle after the speech and desktop
selection gates. See the [qualification result](../../results/2026-12-07-fedora-qualification.md)
for the current release status.

- [Runtime pin](runtime.json) identifies the portable FastFlowLM XRT archive.
  Verify its SHA-256 before extraction into
  `/usr/libexec/npu-dictation/fastflowlm`. Preserve its tree and symlinks,
  keep all three notices, and exclude the upstream binaries from RPM stripping.
- [Model pins](models.json) and
  [explicit setup](../../scripts/setup_flm_model.py) fetch immutable revisions.
  For a future system install, run setup as the package administrator with
  `--root /var/lib/npu-dictation/models`. An interrupted download leaves
  verified files available for retry. Once every file verifies, setup activates
  the model directory with a single rename. A validated model needs no download
  at app launch.
- The system units use a dedicated user and `LimitMEMLOCK=infinity`.
  Once the model qualifies and verified setup succeeds, write its exact tag
  as `FLM_ASR_MODEL` in the root-owned `/etc/npu-dictation/model.env`.
  Install [the namespace guard](../../scripts/require_loopback.py) under
  `/usr/libexec/npu-dictation`. Enable `npu-dictation.socket` and grant only
  approved desktop users membership in `npu-dictation`. A client connection to
  the mode-0660 Unix socket triggers the inference and proxy units.
- Use [the desktop launcher](../../scripts/offline_client.sh)
  with `/run/npu-dictation/asr.sock` and the selected frontend command.
  It creates a separate loopback-only namespace and connects
  `127.0.0.1:8765` to the group-restricted socket. Keep pathname Unix sockets
  for Wayland, PipeWire and KDE portals. Verify the app and consent path in
  that exact launch configuration.
- In the clean RPM test, inspect the frontend's upstream notices and
  scriptlets, test a sound recording and transcripts through the desktop
  entry, verify model-cache and interrupted-setup behavior, and verify offline
  relaunch and uninstall. Use the [desktop procedure](../../docs/desktop-qualification.md)
  for reliability, permission denial and focus changes.

A Fedora smoke test passed an HTTP response between two private loopback-only
namespaces through a mode-0660 Unix socket. The Fedora user manager had an 8 MiB hard
memlock ceiling. Its unprivileged reproduction of the two-unit system socket
chain could not establish the shared namespace. The namespace guard checks
the network interface list in the process that executes the backend or proxy
so either process fails closed if systemd falls back to the host network.
Verify the actual system units and group permissions from a clean system
installation after selection. The reference API runs used a foreground
process with an unlimited memlock limit.
