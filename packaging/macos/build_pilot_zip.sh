#!/bin/bash
set -euo pipefail
umask 077

if [[ $# != 6 || $(/usr/bin/uname -sm) != 'Darwin arm64' ]]; then
    printf 'Usage on Apple Silicon: %s OPENWHISPR_ZIP WORKER MODEL_DIR FLUID_LICENSE FFMPEG_ASSETS OUTPUT_DIR\n' "$0" >&2
    exit 2
fi
frontend=$1
worker=$2
model=$3
fluid_license=$4
ffmpeg=$5
mkdir -p "$6"
out=$(cd -- "$6" && pwd -P)
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(cd -- "$here/../.." && pwd -P)
pins="$here/parakeet-model-pins.json"
name=npu-dictation-pilot-0.1.0-macos-arm64
[[ ! -e $out/$name.zip && ! -L $out/$name.zip ]] || exit 1
stage=$(mktemp -d "$out/.macos-pilot.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
package="$stage/$name"
launcher="$package/Launcher.app/Contents"
runtime="$package/Payload/runtime"
mkdir -p "$launcher/MacOS" "$launcher/Resources" "$runtime/scripts" "$package/Notices"

printf '%s  %s\n' bb421db87110a886832eab167602e965c6e1f6915ff6f688fc8b21be7309cab4 "$frontend" |
    /usr/bin/shasum -a 256 -c
/usr/bin/ditto -x -k "$frontend" "$package/Payload"
/usr/bin/codesign --verify --deep --strict "$package/Payload/OpenWhispr.app"
install -m 0755 "$worker" "$runtime/parakeet-worker"
/usr/bin/codesign --verify "$runtime/parakeet-worker"
/usr/bin/ditto "$model" "$runtime/model"
/usr/bin/ditto "$ffmpeg" "$runtime/ffmpeg"
cp "$pins" "$package/Notices/parakeet-pins.json"
/usr/bin/python3 - "$runtime/model" "$pins" <<'PY'
import hashlib, json, sys
from pathlib import Path
root, pins = map(Path, sys.argv[1:])
document = json.loads(pins.read_text())
assert document['base'] == ('https://huggingface.co/FluidInference/parakeet-tdt-0.6b-v3-coreml/'
                            'resolve/7dd20fe6b1797d35f5e3307e8b1732d9a178edfe/')
assert len(document['files']) == 21
for name, expected in document['files'].items():
    with (root / name).open('rb') as file:
        digest = hashlib.sha256()
        for chunk in iter(lambda: file.read(1024 * 1024), b''):
            digest.update(chunk)
    assert digest.hexdigest() == expected, name
PY

cp "$repo/scripts/"{coreml_audio_bridge,parakeet_audio_bridge,qualify_speech}.py "$runtime/scripts/"
/usr/bin/ditto "$repo/packaging/fedora/openwhispr-pilot-leveldb" "$launcher/Resources/Settings"
install -m 0755 "$here/Install.command" "$package/Install.command"
install -m 0755 "$here/launch-pilot" "$launcher/MacOS/launch-pilot"
install -m 0755 "$here/configure-pilot" "$launcher/Resources/configure-pilot"
install -m 0644 "$here/Info.plist" "$launcher/Info.plist"
/usr/bin/codesign --force --sign - "$package/Launcher.app"

cp "$here/README.md" "$package/README.md"
cp "$fluid_license" "$package/Notices/FluidAudio-LICENSE"
cp "$repo/packaging/LICENSE.OpenWhispr" "$package/Notices/OpenWhispr-LICENSE"
(
    cd "$package"
    /usr/bin/find Install.command Launcher.app Payload/runtime Notices -type f -print0 |
        /usr/bin/xargs -0 /usr/bin/shasum -a 256 > SHA256SUMS
)
/usr/bin/ditto -c -k --keepParent "$package" "$stage/$name.zip"
/usr/bin/unzip -tq "$stage/$name.zip"
mv "$stage/$name.zip" "$out/$name.zip"
printf '%s\n' "$out/$name.zip"
