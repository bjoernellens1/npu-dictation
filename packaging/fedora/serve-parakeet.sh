#!/usr/bin/env bash
set -euo pipefail
umask 077

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
port=${NPU_DICTATION_BACKEND_PORT:-18770}
if [[ ! $port =~ ^[0-9]{1,5}$ ]] || (( 10#$port < 1 || 10#$port > 65535 )); then
    printf 'NPU_DICTATION_BACKEND_PORT must be an integer from 1 to 65535.\n' >&2
    exit 2
fi
port=$((10#$port))
runtime=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
state=$runtime/npu-dictation-parakeet-$port
if [[ ! -d $runtime || $(stat -fc '%T' -- "$runtime") != tmpfs || -L $state ]]; then
    printf 'Parakeet needs a private runtime directory on tmpfs. Set XDG_RUNTIME_DIR to one.\n' >&2
    exit 1
fi
install -d -m 0700 -- "$state"

export XILINX_XRT="$root/xrt"
export LD_LIBRARY_PATH="$XILINX_XRT/lib:$root/onnxruntime"
export XDNA_ENGINE_ROOT="$root"
export NPU_XCLBIN_ROOT="$root"
export XRT_INI_PATH="$root/xrt.ini"
export NPU_KERNEL_MANIFEST_VERIFY=1
export PARAKEET_HYBRID=1
export NPU_HTTP_ENDPOINT=127.0.0.1:$port
export NPU_SOCKET_ENDPOINT="$state/asr.sock"
export NPU_TELEMETRY_LOG="$state"
export FFMPEG=/usr/bin/ffmpeg
export TMPDIR="$state"

if [[ ${1:-} == --check ]]; then
    [[ $# == 1 ]] || exit 2
    (cd "$root" && sha256sum --quiet -c SHA256SUMS)
    "$root/bin/npu" --help >/dev/null
    printf 'Runtime checksums and ELF loader check passed.\n'
    exit 0
fi
if [[ $# != 0 ]]; then
    printf 'Usage: %s [--check]\n' "$0" >&2
    exit 2
fi
if ! ulimit -l "$(ulimit -Hl)"; then
    printf 'Unable to raise the locked-memory limit for XDNA.\n' >&2
    exit 1
fi
cd "$root"
exec "$root/bin/npu" serve --config "$root/engine.toml"
