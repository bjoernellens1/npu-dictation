# Integration checklist
The release requires verified on-device NPU inference. Use CPU recognizers for reference measurements.

- [ ] CPU baseline on both machines
  - [x] Fedora CPU speech-to-text [API baseline](../results/2026-12-07-fedora-stt.md)
- [ ] AMD NPU runtime and model compatibility
  - [x] Fedora FastFlowLM Whisper API and [XDNA command evidence](../results/2026-12-07-fedora-stt.md#fastflowlm-on-xdna)
- [ ] macOS Core ML placement profiling
- [ ] Local STT and cleanup APIs
- [ ] macOS cleanup adapter
- [ ] Common frontend and Wayland insertion
- [ ] Offline privacy
- [ ] Telemetry and paired benchmark runs
- [ ] Pin versions and automate setup
