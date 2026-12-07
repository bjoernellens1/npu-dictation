#!/usr/bin/env bash
# Launch a desktop candidate with a private loopback-to-Unix-socket bridge.
set -euo pipefail

if (( $# < 2 )); then
    printf 'Usage: %s ABSOLUTE_ASR_SOCKET COMMAND [ARG ...]\n' "$0" >&2
    exit 2
fi
socket_path=$1
shift
# socat treats comma and colon as address separators.
if [[ $socket_path != /* || $socket_path == *[,:]* || ! -S $socket_path ]]; then
    printf 'Expected an existing absolute ASR Unix socket path.\n' >&2
    exit 1
fi

exec /usr/bin/bwrap --unshare-net --die-with-parent --dev-bind / / \
    --unsetenv http_proxy --unsetenv HTTP_PROXY --unsetenv https_proxy --unsetenv HTTPS_PROXY \
    --unsetenv all_proxy --unsetenv ALL_PROXY --unsetenv no_proxy --unsetenv NO_PROXY \
    -- /usr/bin/bash -euc '
        socket_path=$1
        shift
        if ! /usr/bin/python3 -c "import socket, sys; sock = socket.socket(socket.AF_UNIX); sock.settimeout(3); sock.connect(sys.argv[1])" "$socket_path" 2>/dev/null; then
            printf "Could not connect to the ASR Unix socket.\n" >&2
            exit 1
        fi
        /usr/bin/socat TCP4-LISTEN:8765,bind=127.0.0.1,reuseaddr,fork "UNIX-CONNECT:$socket_path" &
        bridge=$!
        trap "kill \"$bridge\" 2>/dev/null || true; wait \"$bridge\" 2>/dev/null || true" EXIT
        trap "exit 143" TERM
        for ((attempt=0; attempt<50; attempt++)); do
            kill -0 "$bridge" 2>/dev/null || break
            if ( : </dev/tcp/127.0.0.1/8765 ) 2>/dev/null; then
                "$@"
                exit $?
            fi
            sleep 0.02
        done
        printf "ASR loopback bridge did not start.\n" >&2
        exit 1
    ' offline-client "$socket_path" "$@"
