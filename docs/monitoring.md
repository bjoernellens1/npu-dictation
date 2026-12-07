# Accelerator monitoring

Commands are candidates; verify installed versions and counter support.

## Fedora
- [amdtop](https://github.com/lhl/amdtop): interactive GPU/NPU monitoring; candidate install `sudo dnf install libdrm-devel` then `cargo install amdtop`.
- [xdna-top](https://github.com/boxwrench/xdna-top): contexts/submissions; consult upstream recording options.
- XRT: `xrt-smi examine`, `xrt-smi examine --report aie-partitions`, `xrt-smi examine --report platform`; check installed help for JSON export.
- `sudo dnf install nvtop`; NPU support depends on version and driver.
- `uname -r`; `ls -l /dev/accel/`; `lsmod | grep amdxdna`.

## macOS
- [mactop](https://github.com/metaspartan/mactop): `brew install mactop`; `mactop`.
- [macmon](https://github.com/vladkens/macmon): `brew install macmon`; `macmon pipe > telemetry.jsonl`.
- `sudo powermetrics -i 1000 --samplers cpu_power`; inspect ANE/CPU/GPU power. Confirm sampler availability.
- Instruments Core ML profiling for actual placement. ANE power is not utilization percent.

## Benchmark collection
Capture idle, CPU baseline, candidate NPU workload and concurrent GPU workload with synchronized UTC timestamps and tool versions. Missing metrics are null, not zero. Device presence or power alone does not prove exclusive NPU execution. Redact logs before publishing. Automated collection pending.
