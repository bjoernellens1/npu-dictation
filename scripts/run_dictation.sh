#!/usr/bin/env bash
# Launch a Fedora dictation frontend against the loaded local NPU model.
set -euo pipefail

usage() {
    printf 'Usage: %s [--backend-port PORT] (--check | -- FRONTEND [ARGS...])\n' "$0" >&2
    exit 2
}

port=18770
if [[ ${1:-} == --backend-port ]]; then
    (( $# >= 2 )) || usage
    port=$2
    shift 2
fi
if [[ ! $port =~ ^[0-9]{1,5}$ ]] || (( 10#$port < 1 || 10#$port > 65535 )); then
    printf 'Backend port must be an integer from 1 to 65535.\n' >&2
    exit 2
fi
port=$((10#$port))

check=false
case ${1:-} in
    --check)
        (( $# == 1 )) || usage
        check=true
        ;;
    --)
        shift
        (( $# >= 1 )) || usage
        ;;
    *) usage ;;
esac

model=parakeet-tdt-0.6b-v3
/usr/bin/python3 - "$port" "$model" <<'PY'
from http.client import HTTPConnection, HTTPException
import json
import signal
import sys

port, model = sys.argv[1:]


def deadline(*_):
    raise TimeoutError("backend checks exceeded five seconds")


def read_json(path):
    # Direct HTTPConnection neither uses proxies nor follows redirects.
    connection = HTTPConnection("127.0.0.1", int(port), timeout=2)
    try:
        connection.request("GET", path, headers={"Connection": "close"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"HTTP {response.status}")
        body = response.read(131073)
        if len(body) > 131072:
            raise ValueError("response exceeds 128 KiB")
        document = json.loads(body)
        if not isinstance(document, dict):
            raise ValueError("expected a JSON object")
        return document
    except (OSError, ValueError, HTTPException) as error:
        sys.exit(f"NPU backend {path} check failed at 127.0.0.1:{port} ({error})")
    finally:
        connection.close()


signal.signal(signal.SIGALRM, deadline)
signal.alarm(5)
health = read_json("/healthz")
if health.get("ok") is not True or health.get("npu") is not True:
    sys.exit("The backend /healthz must report both healthy and NPU enabled.")
models = read_json("/v1/models").get("data")
if not isinstance(models, list) or not any(
    isinstance(entry, dict) and entry.get("id") == model and entry.get("state") == "loaded"
    for entry in models
):
    sys.exit(f"The backend /v1/models must report {model} in the loaded state.")
signal.alarm(0)
PY

if "$check"; then
    printf '%s\n%s\n' http://127.0.0.1:8765/v1 "$model"
    exit 0
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
profile="${XDG_DATA_HOME:-$HOME/.local/share}/npu-dictation/pilot"
for path in "$profile" "$profile/config" "$profile/data" "$profile/cache"; do
    if [[ -L $path ]]; then
        printf 'The pilot profile must use real directories.\n' >&2
        exit 1
    fi
done
install -d -m 0700 -- "$profile" "$profile/config" "$profile/data" "$profile/cache"

runtime_root=${XDG_RUNTIME_DIR:-/tmp}
if [[ $runtime_root != /* || $runtime_root == *[,:]* ]]; then
    printf 'Expected an absolute runtime directory without commas or colons.\n' >&2
    exit 1
fi

runtime=
socket_path=
bridge=
frontend=
cleanup() {
    local pid
    for pid in "$frontend" "$bridge"; do
        if [[ -n $pid ]]; then
            kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
        fi
    done
    for pid in "$frontend" "$bridge"; do
        if [[ -n $pid ]]; then
            wait "$pid" 2>/dev/null || true
        fi
    done
    if [[ -n $socket_path ]]; then
        rm -f -- "$socket_path"
    fi
    if [[ -n $runtime ]]; then
        rmdir -- "$runtime"
    fi
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

runtime=$(mktemp -d -- "$runtime_root/npu-dictation.XXXXXXXX")
socket_path="$runtime/asr.sock"
/usr/bin/setsid /usr/bin/socat "UNIX-LISTEN:$socket_path,mode=0600,fork" "TCP4:127.0.0.1:$port" &
bridge=$!

for ((attempt=0; attempt<100; attempt++)); do
    kill -0 "$bridge" 2>/dev/null || break
    if [[ -S $socket_path ]]; then
        /usr/bin/setsid /usr/bin/bash "$script_dir/offline_client.sh" "$socket_path" \
            /usr/bin/env "XDG_CONFIG_HOME=$profile/config" "XDG_DATA_HOME=$profile/data" \
            "XDG_CACHE_HOME=$profile/cache" "$@" <&0 &
        frontend=$!
        status=0
        wait "$frontend" || status=$?
        frontend=
        exit "$status"
    fi
    sleep 0.02
done
printf 'The private NPU Unix socket bridge did not start.\n' >&2
exit 1
