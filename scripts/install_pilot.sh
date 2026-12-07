#!/usr/bin/env bash
# Install the pinned OpenWhispr frontend and one launcher for the current user.
set -euo pipefail

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

if (( $# != 1 )); then
    printf 'Usage: %s OpenWhispr-1.12.2-linux-x86_64.rpm\n' "$0" >&2
    exit 2
fi
[[ -f $1 ]] || fail 'Supply the official OpenWhispr 1.12.2 x86_64 RPM.'
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
work=$(mktemp -d)
stage=
desktop_temp=
cleanup() {
    [[ -z $desktop_temp ]] || rm -f -- "$desktop_temp"
    [[ -z $stage ]] || rm -rf -- "$stage"
    rm -rf -- "$work"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

# Verify the same private RPM bytes that rpm2cpio will read.
digest=c76bbd49843113258a0e9ca8d7f1583e8756ffcc5b261af5a2ed5733cf53373f
cp --reflink=auto -- "$1" "$work/frontend.rpm"
actual=$(sha256sum < "$work/frontend.rpm")
[[ ${actual%% *} == "$digest" ]] || fail 'OpenWhispr RPM SHA-256 mismatch.'

data=${XDG_DATA_HOME:-$HOME/.local/share}
if [[ $data != /* || $data == *[=%]* || $data =~ [[:cntrl:]] ]]; then
    fail 'Expected an absolute XDG data path without control characters, = or %.'
fi
root=$data/npu-dictation
releases=$root/releases
release=$releases/openwhispr-1.12.2
applications=$data/applications
desktop=$applications/npu-dictation-pilot.desktop
for directory in "$root" "$releases" "$release" "$applications"; do
    [[ ! -L $directory ]] || fail "Refusing to follow $directory"
    [[ ! -e $directory || -d $directory ]] || fail "Expected a directory at $directory"
done

quote_exec() {
    local value=$1
    # Apply Exec quoting, then the desktop entry string escape layer.
    value=${value//\\/\\\\}
    value=${value//\"/\\\"}
    value=${value//\`/\\\`}
    value=${value//\$/\\\$}
    value=${value//\\/\\\\}
    printf '"%s"' "$value"
}

cat > "$work/pilot.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=NPU Dictation Pilot
Exec=$(quote_exec "$release/run_dictation.sh") -- $(quote_exec "$release/OpenWhispr/open-whispr-app") --ozone-platform=wayland
Terminal=false
EOF
check_desktop() {
    if [[ -e $desktop || -L $desktop ]]; then
        [[ ! -L $desktop && -f $desktop ]] && cmp -s -- "$desktop" "$work/pilot.desktop" \
            || fail "Refusing to replace existing launcher at $desktop"
    fi
}
check_desktop

initialize_profile() (
    local profile=$root/pilot
    local config=$profile/config
    local app_config=$config/open-whispr
    local storage="$app_config/Local Storage"
    local leveldb=$storage/leveldb
    local path
    for path in "$profile" "$config" "$app_config" "$storage" "$leveldb"; do
        [[ ! -L $path ]] || fail "Refusing to follow $path"
        [[ ! -e $path || -d $path ]] || fail "Expected a directory at $path"
    done
    [[ ! -d $leveldb ]] || return 0

    local seed=$script_dir/../packaging/fedora/openwhispr-pilot-leveldb
    [[ -d $seed && ! -L $seed ]] || fail 'The OpenWhispr pilot profile seed is missing.'
    shopt -s dotglob nullglob
    local files=("$seed"/*)
    for path in "${files[@]}"; do
        [[ -f $path && ! -L $path && ${path##*/} =~ ^(CURRENT|MANIFEST-[0-9]+|[0-9]+\.(log|ldb))$ ]] \
            || fail "Unexpected file in the OpenWhispr profile seed: ${path##*/}"
    done
    local manifest
    [[ -f $seed/CURRENT ]] && IFS= read -r manifest < "$seed/CURRENT" \
        && [[ $manifest =~ ^MANIFEST-[0-9]+$ && -f $seed/$manifest ]] \
        || fail 'The OpenWhispr pilot profile seed is incomplete.'

    umask 077
    mkdir -p -- "$storage"
    local database_stage
    database_stage=$(mktemp -d -- "$storage/.leveldb.XXXXXXXX")
    trap 'rm -rf -- "$database_stage"' EXIT
    install -m 0600 -- "${files[@]}" "$database_stage/"
    mv --no-clobber -T -- "$database_stage" "$leveldb"
    [[ ! -L $leveldb && -d $leveldb ]] || fail "Expected a directory at $leveldb"
)

mkdir -p -- "$releases" "$applications"
stage=$(mktemp -d -- "$releases/.install.XXXXXXXX")
mkdir -- "$stage/payload" "$stage/release"
(
    cd -- "$stage/payload"
    rpm2cpio "$work/frontend.rpm" | cpio -idm --quiet --no-absolute-filenames \
        --no-preserve-owner './opt/OpenWhispr' './opt/OpenWhispr/*'
)
[[ -x $stage/payload/opt/OpenWhispr/open-whispr-app ]] || fail 'OpenWhispr payload is incomplete.'
mv -- "$stage/payload/opt/OpenWhispr" "$stage/release/"
install -m 0755 -- "$script_dir/run_dictation.sh" "$script_dir/offline_client.sh" "$stage/release/"
mv --no-clobber -T -- "$stage/release" "$release"
if [[ -d $stage/release ]]; then
    [[ ! -L $release && -x $release/run_dictation.sh && -x $release/offline_client.sh \
        && -x $release/OpenWhispr/open-whispr-app ]] \
        && diff -qr --no-dereference -- "$stage/release" "$release" >/dev/null \
        || fail "Refusing to replace existing installation at $release"
fi

initialize_profile
desktop_temp=$(mktemp -- "$applications/.npu-dictation.XXXXXXXX")
install -m 0644 -- "$work/pilot.desktop" "$desktop_temp"
mv --no-clobber -T -- "$desktop_temp" "$desktop"
check_desktop
printf 'Installed NPU Dictation Pilot at %s\n' "$desktop"
