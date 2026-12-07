#!/usr/bin/env bash
# Build the Fedora pilot without installing the upstream or pilot package.
set -euo pipefail

if (( $# < 1 || $# > 2 )); then
    printf 'Usage: %s OpenWhispr-1.12.2-linux-x86_64.rpm [OUTPUT_DIRECTORY]\n' "$0" >&2
    exit 2
fi
if [[ ! -f $1 ]]; then
    printf 'Supply the pinned OpenWhispr 1.12.2 x86_64 RPM.\n' >&2
    exit 2
fi

package_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repo_dir=$(cd -- "$package_dir/../.." && pwd -P)
output=${2:-"$HOME/Downloads/npu-dictation-pilot-0.1.0"}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
mkdir -p -- "$work/SOURCES"

frontend="$work/SOURCES/OpenWhispr-1.12.2-linux-x86_64.rpm"
cp --reflink=auto -- "$1" "$frontend"
printf '%s  %s\n' c76bbd49843113258a0e9ca8d7f1583e8756ffcc5b261af5a2ed5733cf53373f "$frontend" \
    | sha256sum --check
rpm --checksig --nosignature "$frontend"

license="$work/SOURCES/LICENSE.OpenWhispr"
cp -- "$package_dir/../LICENSE.OpenWhispr" "$license"
printf '%s  %s\n' ecf1a12d3dc51085d2f3a720dc177c7da3cd075ea3fadcc6a1b719fb44ed30e0 "$license" \
    | sha256sum --check

cp -- "$repo_dir/scripts/run_dictation.sh" "$repo_dir/scripts/offline_client.sh" "$work/SOURCES/"
tar --sort=name --mtime=@0 --owner=0 --group=0 -cf "$work/SOURCES/openwhispr-pilot-leveldb.tar" \
    -C "$package_dir" openwhispr-pilot-leveldb

rpmbuild --define "_topdir $work" --target x86_64 -bb "$package_dir/npu-dictation-pilot.spec"
packages=("$work"/RPMS/x86_64/npu-dictation-pilot-0.1.0-*.x86_64.rpm)
if (( ${#packages[@]} != 1 )) || [[ ! -f ${packages[0]} ]]; then
    printf 'Expected exactly one x86_64 pilot RPM.\n' >&2
    exit 1
fi
mkdir -p -- "$output"
output=$(cd -- "$output" && pwd -P)
install -m 0644 -- "${packages[0]}" "$output/"
printf '%s/%s\n' "$output" "${packages[0]##*/}"
