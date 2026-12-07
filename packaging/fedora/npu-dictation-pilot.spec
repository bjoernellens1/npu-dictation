Name:           npu-dictation-pilot
Version:        0.1.0
Release:        1%{?dist}
Summary:        Local NPU dictation pilot with OpenWhispr
License:        MIT
URL:            https://github.com/bjoernellens1/npu-dictation
Source0:        https://github.com/OpenWhispr/openwhispr/releases/download/v1.12.2/OpenWhispr-1.12.2-linux-x86_64.rpm
Source1:        run_dictation.sh
Source2:        offline_client.sh
Source3:        openwhispr-pilot-leveldb.tar
Source4:        LICENSE.OpenWhispr
BuildArch:      x86_64
BuildRequires:  cpio
BuildRequires:  desktop-file-utils
BuildRequires:  rpm
BuildRequires:  tar
Requires:       bash
Requires:       bubblewrap
Requires:       coreutils
Requires:       python3
Requires:       socat
Requires:       /usr/bin/setsid
Requires:       at-spi2-core
Requires:       gtk3
Requires:       libnotify
Requires:       libXScrnSaver
Requires:       libXtst
Requires:       libuuid
Requires:       libpipewire-0.3.so.0()(64bit)
Requires:       nss
Requires:       xdg-desktop-portal
Requires:       xdg-desktop-portal-kde
Requires:       xdg-utils

# The upstream private Electron tree includes unused GPU plug-ins. Preserve
# the published payload and declare its application dependencies explicitly.
AutoReqProv:    no
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _binary_payload w6.zstdio
%global pilot_dir %{_libexecdir}/%{name}

%description
An isolated OpenWhispr 1.12.2 profile for local Parakeet V3 dictation on
Fedora KDE. Launches the frontend with a private network namespace and
connects it to the separately supplied loopback NPU backend.

%prep
%setup -q -c -T
printf '%s  %s\n' c76bbd49843113258a0e9ca8d7f1583e8756ffcc5b261af5a2ed5733cf53373f '%{SOURCE0}' \
    | sha256sum --check
printf '%s  %s\n' ecf1a12d3dc51085d2f3a720dc177c7da3cd075ea3fadcc6a1b719fb44ed30e0 '%{SOURCE4}' \
    | sha256sum --check

%build

%install
set -o pipefail
app='%{buildroot}%{pilot_dir}'
install -d -- "$app" '%{buildroot}%{_bindir}' '%{buildroot}%{_datadir}/applications' \
    '%{buildroot}%{_defaultlicensedir}/%{name}'

mkdir -p -- payload
(
    cd payload
    rpm2cpio '%{SOURCE0}' | cpio -idm --quiet --no-absolute-filenames --no-preserve-owner \
        './opt/OpenWhispr' './opt/OpenWhispr/*'
)
test -x payload/opt/OpenWhispr/open-whispr-app
cp -a -- payload/opt/OpenWhispr "$app/"
install -m 0755 -- '%{SOURCE1}' '%{SOURCE2}' "$app/"
tar -xf '%{SOURCE3}' -C "$app"
test -f "$app/openwhispr-pilot-leveldb/CURRENT"
install -m 0644 -- '%{SOURCE4}' '%{buildroot}%{_defaultlicensedir}/%{name}/LICENSE.OpenWhispr'

cat > "$app/launch.sh" <<'SH'
#!/usr/bin/bash
set -euo pipefail

app=$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")
port=${NPU_DICTATION_BACKEND_PORT:-18770}
if [[ ${1:-} == --check ]]; then
    exec "$app/run_dictation.sh" --backend-port "$port" "$@"
fi
"$app/run_dictation.sh" --backend-port "$port" --check >/dev/null

initialize_profile() (
    local root=${XDG_DATA_HOME:-"$HOME/.local/share"}/npu-dictation
    local config=$root/pilot/config/open-whispr
    local storage="$config/Local Storage"
    local leveldb=$storage/leveldb
    local path
    for path in "$root" "$root/pilot" "$root/pilot/config" "$config" "$storage" "$leveldb"; do
        if [[ -L $path || ( -e $path && ! -d $path ) ]]; then
            printf 'Expected a real directory at %s.\n' "$path" >&2
            exit 1
        fi
    done
    [[ ! -d $leveldb ]] || return 0

    umask 077
    mkdir -p -- "$storage"
    local stage
    stage=$(mktemp -d -- "$storage/.leveldb.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    trap 'exit 1' HUP INT TERM
    install -m 0600 -- "$app/openwhispr-pilot-leveldb/"* "$stage/"
    mv --no-clobber -T -- "$stage" "$leveldb"
    [[ -d $leveldb && ! -L $leveldb ]]
)

initialize_profile
exec "$app/run_dictation.sh" --backend-port "$port" -- \
    "$app/OpenWhispr/open-whispr-app" --ozone-platform=wayland "$@"
SH
chmod 0755 "$app/launch.sh"
ln -rs -- "$app/launch.sh" '%{buildroot}%{_bindir}/npu-dictation-pilot'

cat > '%{buildroot}%{_datadir}/applications/npu-dictation-pilot.desktop' <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=NPU Dictation Pilot
Comment=Dictate into your apps with local speech recognition
Exec=%{_bindir}/npu-dictation-pilot
Icon=audio-input-microphone
Categories=Utility;Accessibility;
Terminal=false
DESKTOP

%check
desktop-file-validate '%{buildroot}%{_datadir}/applications/npu-dictation-pilot.desktop'
bash -n '%{buildroot}%{pilot_dir}/launch.sh'
bash -n '%{buildroot}%{pilot_dir}/run_dictation.sh'
bash -n '%{buildroot}%{pilot_dir}/offline_client.sh'
diff -qr --no-dereference -- payload/opt/OpenWhispr '%{buildroot}%{pilot_dir}/OpenWhispr'

%files
%license %{_defaultlicensedir}/%{name}/LICENSE.OpenWhispr
%{_bindir}/npu-dictation-pilot
%{pilot_dir}/
%{_datadir}/applications/npu-dictation-pilot.desktop

%changelog
* Mon Dec 07 2026 NPU Dictation contributors - 0.1.0-1
- Package the Fedora OpenWhispr pilot.
