# Accelerator monitoring

Commands are candidates; verify installed versions and counter support.

## Fedora
- [amdtop](https://github.com/lhl/amdtop): interactive GPU/NPU monitoring; candidate install `sudo dnf install libdrm-devel` then `cargo install amdtop`.
- [xdna-top](https://github.com/boxwrench/xdna-top): contexts/submissions; consult upstream recording options.
- XRT: `xrt-smi examine`, `xrt-smi examine --report aie-partitions`, `xrt-smi examine --report platform`; check installed help for JSON export.
- `sudo dnf install nvtop`; NPU support depends on version and driver.
- `uname -r`; `ls -l /dev/accel/`; `lsmod | grep amdxdna`.

Per-process NPU percentages in `amdtop` need a cumulative `drm-engine-*` busy-time field in the NPU client's `/proc/<pid>/fdinfo/<fd>` file and a parser for the exact field name. Fedora 44 with kernel `7.2.13-200.fc44.x86_64` exposed XDNA memory allocations there without that field. The [Linux 7.4 release candidate driver](https://github.com/torvalds/linux/blob/v7.4-rc6/drivers/accel/amdxdna/amdxdna_pci_drv.c#L287-L295) emits `drm-engine-npu`. The `libamdgpu_top` 0.11.5 dependency of amdtop 0.2.6 assumes the longer legacy name. After upgrading to a kernel and parser that agree, check that the server's `drm-engine-npu` counter rises during repeat transcription requests and that `amdtop` reports a per-process percentage. See the [amdtop NPU guide](https://github.com/lhl/amdtop/blob/main/docs/NPU.md).

A device-level gauge can use the busiest valid NPU column from the APU firmware's `gpu_metrics` table. Built [amdtop PR #10](https://github.com/lhl/amdtop/pull/10) at `4ea2d0b15b7f09178f36330136b9ad126a9a208f` and verified the panel on the Fedora 44 host with the current kernel. It showed `firmware gpu_metrics`, 0% at idle and a peak of 76% during seven consecutive Whisper requests. The `flm-real` row showed `N/A` for its per-process percentage.

For the [Fedora transcription run](../results/2026-12-07-fedora-stt.md), per-process activity was verified with the `DRM_AMDXDNA_GET_ARRAY` hardware-context query against `/dev/accel/accel0`. Compare the serving process's submission, completion, and error counters before and after each request and during idle periods. These counters measure commands rather than time.

Build the context reader against the Fedora kernel headers and run it before and
after a test batch. The columns are PID, context ID, column count, submitted
commands, completed commands and errors.

```bash
cc -std=gnu17 -O2 scripts/xdna_context.c -o /tmp/npu-xdna-context
/tmp/npu-xdna-context /dev/accel/accel0
```

## macOS
- [mactop](https://github.com/metaspartan/mactop): `brew install mactop`; `mactop`.
- [macmon](https://github.com/vladkens/macmon): `brew install macmon`; `macmon pipe > telemetry.jsonl`.
- `sudo powermetrics -i 1000 --samplers cpu_power`; inspect ANE/CPU/GPU power. Confirm sampler availability.
- Instruments Core ML profiling for actual placement. ANE power is not utilization percent.

## Benchmark collection
Capture idle, CPU baseline, candidate NPU workload and concurrent GPU workload with synchronized UTC timestamps and tool versions. Missing metrics are null, not zero. Device presence or power alone does not prove exclusive NPU execution. Redact logs before publishing. Automated collection pending.
