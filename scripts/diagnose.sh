#!/usr/bin/env bash
set -u
printf 'UTC: '; date -u +%FT%TZ
uname -srm
case $(uname -s) in
 Darwin) sw_vers; sysctl -n hw.model hw.memsize 2>/dev/null || true ;;
 Linux) cat /etc/os-release; printf 'Session: %s\n' "${XDG_SESSION_TYPE:-unknown}"; ls -l /dev/accel/accel* 2>/dev/null || true; lsmod | grep -E 'amdxdna|amdgpu' || true ;;
esac
for tool in flm lemonade-server whisper-server ollama handy amdtop xdna-top xrt-smi nvtop mactop macmon powermetrics; do
 if command -v "$tool" >/dev/null; then printf '%s: installed\n' "$tool"; fi
done
