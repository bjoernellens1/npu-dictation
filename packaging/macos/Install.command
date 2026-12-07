#!/bin/bash
set -euo pipefail
umask 077

case "${1:-}" in
    '') launch=true ;;
    --no-launch) launch=false ;;
    *) printf 'Usage: %s [--no-launch]\n' "$0" >&2; exit 2 ;;
esac
[[ $# -le 1 && $(/usr/bin/uname -sm) == 'Darwin arm64' ]] || {
    printf 'This installer requires Apple Silicon macOS.\n' >&2
    exit 1
}
/usr/bin/python3 -c 'import sys; assert sys.version_info >= (3, 9)' || {
    printf 'Install Apple Command Line Tools with xcode-select --install, then rerun this installer.\n' >&2
    exit 1
}

package=$(cd -- "$(dirname -- "$0")" && pwd -P)
root="$HOME/Library/Application Support/NPU Dictation Pilot"
release="$root/parakeet-0.1.0"
profile="$root/profile-parakeet"
storage="$profile/Local Storage"
apps="$HOME/Applications"
launcher="$apps/NPU Dictation Pilot.app"
agents="$HOME/Library/LaunchAgents"
label=local.npu-dictation.parakeet

(cd "$package" && /usr/bin/shasum -a 256 -c SHA256SUMS >/dev/null)
/usr/bin/codesign --verify --deep --strict "$package/Payload/OpenWhispr.app"

for path in "$root" "$release" "$profile" "$storage" "$storage/leveldb" "$launcher" "$agents/$label.plist"; do
    [[ ! -L $path ]] || { printf 'Expected a real path at %s\n' "$path" >&2; exit 1; }
done
mkdir -p "$root/logs" "$storage" "$apps" "$agents"
lock="$root/.install-lock"
mkdir "$lock" || { printf 'The pilot installer is already running.\n' >&2; exit 1; }
stage=""
app_stage=""
cleanup() {
    [[ -z $stage ]] || rm -rf -- "$stage"
    [[ -z $app_stage ]] || rm -rf -- "$app_stage"
    rmdir "$lock"
}
trap cleanup EXIT

if [[ ! -e $release ]]; then
    stage=$(mktemp -d "$root/.parakeet-install.XXXXXXXX")
    /usr/bin/ditto "$package/Payload/OpenWhispr.app" "$stage/OpenWhispr.app"
    /usr/bin/ditto "$package/Payload/runtime" "$stage/runtime"
    mv "$stage" "$release"
    stage=""
fi

if [[ ! -d $storage/leveldb ]]; then
    /usr/bin/ditto "$package/Settings" "$storage/leveldb"
    printf '%s\n' 'DICTATION_KEY=Control+Alt+J' > "$profile/.env"
fi

/usr/bin/python3 - "$release" "$root/logs/parakeet.log" "$agents/$label.plist" <<'PY'
import os
from pathlib import Path
import plistlib
import sys
import tempfile

release, log, path = map(Path, sys.argv[1:])
runtime = release / 'runtime'
job = {
    'Label': 'local.npu-dictation.parakeet',
    'ProgramArguments': ['/usr/bin/python3', '-m', 'scripts.parakeet_audio_bridge',
                         '--worker', str(runtime / 'parakeet-worker'),
                         '--model-dir', str(runtime / 'model')],
    'WorkingDirectory': str(runtime),
    'EnvironmentVariables': {'PATH': str(runtime / 'ffmpeg') + ':/usr/bin:/bin'},
    'StandardOutPath': '/dev/null',
    'StandardErrorPath': str(log),
}
with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
    plistlib.dump(job, file)
os.replace(file.name, path)
PY

if [[ -e $launcher ]]; then
    id=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$launcher/Contents/Info.plist")
    [[ $id == local.npu-dictation.pilot ]] || {
        printf 'Another app is installed at %s\n' "$launcher" >&2
        exit 1
    }
fi
app_stage=$(mktemp -d "$apps/.dictation-pilot.XXXXXXXX")
/usr/bin/ditto "$package/Launcher.app" "$app_stage"
if [[ -e $launcher ]]; then
    backup=$(mktemp -d "$root/.previous-launcher.XXXXXXXX")
    mv "$launcher" "$backup/NPU Dictation Pilot.app"
fi
mv "$app_stage" "$launcher"
app_stage=""
printf 'Installed %s\n' "$launcher"
if "$launch"; then
    /usr/bin/open "$launcher"
fi
