#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 ]]; then
    printf 'Usage: %s QUALIFIED_RUNTIME_DIR OUTPUT_DIRECTORY\n' "$0" >&2
    exit 2
fi
source_dir=$(cd -- "$1" && pwd -P)
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
xrt=$source_dir/xrt-root/opt/xilinx/xrt
ort=$source_dir/venv/lib/python3.12/site-packages/onnxruntime
npu=$source_dir/src/rust/target/release/npu
mkdir -p -- "$2"
out=$(cd -- "$2" && pwd -P)
name=npu-dictation-xdna-runtime-0.1.0
archive=$out/$name.tar.zst
[[ ! -e $archive && ! -L $archive ]] || { printf 'File already exists at %s\n' "$archive" >&2; exit 1; }
stage=$(mktemp -d -- "$out/.xdna-runtime.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
root=$stage/$name
install -d -- "$root/bin" "$root/artifacts" "$root/xrt/lib" "$root/onnxruntime" "$root/notices"
printf '%s  %s\n' 9e127f401368a61fdd19fc3bd356f07295d37e65c4d372c0c28d6cbb29b80f32 "$npu" | sha256sum -c
install -m 0755 -- "$npu" "$root/bin/npu"
install -m 0755 -- "$script_dir/serve-parakeet.sh" "$root/serve-parakeet"
cp -a -- "$source_dir/runtime-seed/"{kernels,scenarios,toolchain.lock,build-provenance.txt} "$root/"
cp -a -- "$source_dir/src/artifacts/parakeet" "$root/artifacts/"
cp -- "$source_dir/engine.toml" "$source_dir/src/config/xrt.ini" "$root/"
cp -a -- "$xrt/lib/"*.so* "$root/xrt/lib/"
cp -a -- "$ort/capi/"libonnxruntime.so.1{,.23.2} "$root/onnxruntime/"
cp -- "$source_dir/src/LICENSE" "$root/notices/xdna-engine-LICENSE"
cp -- "$source_dir/src/NOTICE" "$root/notices/xdna-engine-NOTICE"
cp -- "$xrt/license/LICENSE" "$root/notices/XRT-LICENSE"
cp -- "$xrt/share/doc/NOTICE" "$root/notices/XRT-NOTICE"
cp -- "$ort/LICENSE" "$root/notices/ONNX-Runtime-LICENSE"
cp -- "$ort/ThirdPartyNotices.txt" "$root/notices/ONNX-Runtime-ThirdPartyNotices.txt"
cp -- "$source_dir/mel-package/onnx_asr-0.11.0.dist-info/licenses/LICENSE" "$root/notices/onnx-asr-LICENSE"
cat > "$root/notices/PROVENANCE" <<'EOF'
xdna-engine 76774f610be1f315b28a6bce7ba084da4bde059e
https://github.com/atassis/xdna-engine/tree/76774f610be1f315b28a6bce7ba084da4bde059e

NVIDIA Parakeet TDT 0.6B V3, CC BY 4.0. Exported ONNX weights and vocabulary
from istupakov revision 8f23f0c03c8761650bdb5b40aaf3e40d2c15f1ce. The encoder
weights were converted to XDNA runtime arrays. The decoder remains ONNX.
https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/tree/8f23f0c03c8761650bdb5b40aaf3e40d2c15f1ce
https://creativecommons.org/licenses/by/4.0/

AMD XRT 2.26.89 and Ryzen AI 1.9 XDNA plugin 2.26.260102.59.release.
This archive stages the binaries already installed for this user's local pilot.
https://ryzenai.docs.amd.com/en/latest/linux.html
EOF
(
    cd -- "$root"
    find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
)
"$root/serve-parakeet" --check
tar -C "$stage" -cf - "$name" | zstd -T2 -3 -q -o "$stage/$name.tar.zst"
zstd -q -t "$stage/$name.tar.zst"
mv -- "$stage/$name.tar.zst" "$archive"
printf '%s\n' "$archive"
