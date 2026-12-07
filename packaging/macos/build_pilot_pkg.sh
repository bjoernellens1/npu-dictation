#!/bin/bash
set -euo pipefail

if [[ $# != 2 || $(/usr/bin/uname -sm) != 'Darwin arm64' ]]; then
    printf 'Usage on Apple Silicon: %s PILOT_ZIP OUTPUT_DIR\n' "$0" >&2
    exit 2
fi

mkdir -p "$2"
out=$(cd -- "$2" && pwd -P)
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
name=npu-dictation-pilot-0.1.0-macos-arm64
[[ ! -e $out/$name.pkg && ! -L $out/$name.pkg ]] || exit 1
work=$(mktemp -d "$out/.macos-pkg.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT

/usr/bin/ditto -x -k "$1" "$work/unpacked"
zip="$work/unpacked/$name"
(cd "$zip" && /usr/bin/shasum -a 256 -c SHA256SUMS >/dev/null)
/usr/bin/codesign --verify --deep --strict "$zip/Payload/OpenWhispr.app"
/usr/bin/codesign --verify --strict "$zip/Launcher.app"
[[ -x $zip/Launcher.app/Contents/Resources/configure-pilot ]]

payload="$work/root"
release="$payload/Library/Application Support/NPU Dictation Pilot/parakeet-0.1.0"
mkdir -p "$payload/Applications" "$release"
/usr/bin/ditto "$zip/Launcher.app" "$payload/Applications/NPU Dictation Pilot.app"
/usr/bin/ditto "$zip/Payload" "$release"
/usr/bin/ditto "$zip/Notices" "$release/Notices"
install -m 0644 "$here/README.md" "$release/README.md"

components="$work/components.plist"
/usr/bin/pkgbuild --analyze --root "$payload" "$components"
/usr/bin/python3 - "$components" <<'PY'
from pathlib import Path
import plistlib
import sys

path = Path(sys.argv[1])
components = plistlib.loads(path.read_bytes())


def pin_locations(bundles):
    for bundle in bundles:
        bundle['BundleIsRelocatable'] = False
        pin_locations(bundle.get('ChildBundles', []))


pin_locations(components)
path.write_bytes(plistlib.dumps(components))
PY
/usr/bin/pkgbuild --root "$payload" --component-plist "$components" \
    --install-location / --identifier local.npu-dictation.pilot.pkg --version 0.1.0 \
    "$work/PilotHome.pkg"

cat > "$work/Distribution" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<installer-gui-script minSpecVersion="2">
  <title>NPU Dictation Pilot</title>
  <options customize="never" require-scripts="false" hostArchitectures="arm64"/>
  <domains enable_anywhere="false" enable_currentUserHome="true" enable_localSystem="false"/>
  <allowed-os-versions><os-version min="14.0"/></allowed-os-versions>
  <choices-outline><line choice="pilot"/></choices-outline>
  <choice id="pilot" visible="false" start_selected="true"><pkg-ref id="local.npu-dictation.pilot.pkg"/></choice>
  <pkg-ref id="local.npu-dictation.pilot.pkg" version="0.1.0">PilotHome.pkg</pkg-ref>
</installer-gui-script>
XML

/usr/bin/productbuild --distribution "$work/Distribution" --package-path "$work" "$work/$name.pkg"
[[ $(/usr/sbin/installer -dominfo -pkg "$work/$name.pkg") == CurrentUserHomeDirectory ]]
mv "$work/$name.pkg" "$out/$name.pkg"
printf '%s\n' "$out/$name.pkg"
