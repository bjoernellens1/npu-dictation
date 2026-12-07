#!/usr/bin/env python3
"""Prepare and run the pinned CPU Handy baseline with its own local state."""

import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile


HANDY_VERSION = '0.10.2'
HANDY_RPM = f'Handy-{HANDY_VERSION}-1.x86_64.rpm'
HANDY_URL = f'https://github.com/cjpais/Handy/releases/download/v{HANDY_VERSION}/{HANDY_RPM}'
HANDY_SHA256 = 'e70c59235a4c10e6d62c5c48e3935867b09c21a30f8b7ca626a37c355449e02b'
GTK_RPM = 'gtk-layer-shell-0.10.0-1.fc44.x86_64.rpm'
GTK_URL = ('https://download.fedoraproject.org/pub/fedora/linux/releases/44/'
           f'Everything/x86_64/os/Packages/g/{GTK_RPM}')
GTK_SHA256 = '25ca05bd05e560a9052f0619a7608c54d2a8e32935d7340f18064a218f7a26bc'
MODEL_REPO = 'handy-computer/parakeet-tdt-0.6b-v3-gguf'
MODEL_REVISION = '85ac09ea12fc4b1112fa76810059364bc6adc9de'
MODEL_FILE = 'parakeet-tdt-0.6b-v3-Q8_0.gguf'
MODEL_URL = f'https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REVISION}/{MODEL_FILE}'
MODEL_SHA256 = '5859f77944efcd8eafa23a6350731960b2b55b2203df51f319665c807d802cc7'
MODEL_ID = f'{MODEL_REPO}/{MODEL_FILE}'


def sha256(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def fetch(url, destination, expected_sha256):
    if destination.is_file() and sha256(destination) == expected_sha256:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        partial = Path(temporary) / destination.name
        subprocess.run(['curl', '--fail', '--location', '--retry', '2',
                        '--connect-timeout', '15', '--max-time', '600',
                        '--proto', '=https', '--proto-redir', '=https',
                        '--output', str(partial), url], check=True)
        if sha256(partial) != expected_sha256:
            raise ValueError(f'SHA-256 mismatch for {destination.name}')
        partial.replace(destination)


def unpack_rpm(rpm, target):
    with subprocess.Popen(['rpm2cpio', str(rpm)], stdout=subprocess.PIPE) as payload:
        subprocess.run(['cpio', '-id', '--quiet', '--no-absolute-filenames'],
                       stdin=payload.stdout, cwd=target, check=True)
        payload.stdout.close()
        status = payload.wait()
        if status:
            raise ValueError(f'Could not unpack {rpm.name} (rpm2cpio status {status})')


def model_path(state):
    cache_name = 'models--' + MODEL_REPO.replace('/', '--')
    return state / 'hf' / 'hub' / cache_name / 'snapshots' / MODEL_REVISION / MODEL_FILE


def prepare(state):
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (state / 'setup.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        runtime = state / f'handy-{HANDY_VERSION}'
        fetch(MODEL_URL, model_path(state), MODEL_SHA256)
        if runtime.is_dir():
            return
        handy_rpm = state / HANDY_RPM
        gtk_rpm = state / GTK_RPM
        fetch(HANDY_URL, handy_rpm, HANDY_SHA256)
        fetch(GTK_URL, gtk_rpm, GTK_SHA256)
        with tempfile.TemporaryDirectory(dir=state) as temporary:
            tree = Path(temporary) / 'runtime'
            tree.mkdir()
            unpack_rpm(handy_rpm, tree)
            unpack_rpm(gtk_rpm, tree)
            tree.replace(runtime)


def parse_result(stdout, warm_trials):
    rows = [json.loads(line) for line in stdout.splitlines() if line.startswith('{')]
    if len(rows) != 1:
        raise ValueError('Expected exactly one Handy JSON result')
    result = rows[0]
    if result.get('bound_backend') != 'CPU':
        raise ValueError('Handy did not report a CPU backend')
    if result.get('model') != MODEL_ID:
        raise ValueError('Handy reported a different model')
    trials = result.get('transcribe_ms')
    if (not isinstance(trials, list) or len(trials) != warm_trials + 1
            or any(type(ms) is not int or ms < 0 for ms in trials)):
        raise ValueError('Handy returned invalid transcribe_ms trials')
    if not isinstance(result.get('text'), str):
        raise ValueError('Handy returned invalid transcription text')
    return {'text': result['text'], 'seconds': statistics.median(trials[1:]) / 1000}


def transcribe(state, audio, warm_trials):
    runtime = state / f'handy-{HANDY_VERSION}' / 'usr'
    executable = runtime / 'bin' / 'handy'
    if not executable.is_file() or not model_path(state).is_file():
        raise ValueError('Handy or its model is missing. Run --prepare first.')
    with tempfile.TemporaryDirectory(prefix='handy-reference-') as temporary:
        run = Path(temporary)
        data = run / 'data' / 'com.pais.handy'
        data.mkdir(parents=True)
        (data / 'settings_store.json').write_text(json.dumps({'settings': {
            'filler_word_removal_enabled': False,
            'post_process_enabled': False,
            'update_checks_enabled': False,
            'transcribe_accelerator': 'cpu',
            'language_detection': 'when_needed',
            'selected_language': 'auto',
            'translate_to_english': False,
            'custom_words': [],
            'model_unload_timeout': 'never',
        }}), encoding='utf-8')
        result = subprocess.run([
            'bwrap', '--die-with-parent', '--unshare-net', '--ro-bind', '/', '/',
            '--proc', '/proc', '--dev', '/dev', '--bind', temporary, temporary,
            '--unsetenv', 'DBUS_SESSION_BUS_ADDRESS', '--unsetenv', 'SESSION_MANAGER',
            '--setenv', 'XDG_CONFIG_HOME', str(run / 'config'),
            '--setenv', 'XDG_DATA_HOME', str(run / 'data'),
            '--setenv', 'XDG_CACHE_HOME', str(run / 'cache'),
            '--setenv', 'HF_HOME', str(state / 'hf'),
            '--setenv', 'HF_HUB_CACHE', str(state / 'hf' / 'hub'),
            '--setenv', 'GSETTINGS_BACKEND', 'memory',
            '--setenv', 'LD_LIBRARY_PATH', f'{runtime / "lib64"}:{runtime / "lib" / "Handy"}',
            str(executable), '--transcribe-file', str(audio), '--model', MODEL_ID,
            '--repeat', str(warm_trials + 1), '--json',
        ], capture_output=True, text=True, timeout=180, check=True)
        return parse_result(result.stdout, warm_trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare', action='store_true', help='download and verify the pinned artifacts')
    action.add_argument('--audio', type=Path, help='16 kHz mono 16-bit PCM WAV fixture')
    parser.add_argument('--warm-trials', type=int, default=3)
    args = parser.parse_args()
    if args.warm_trials < 1:
        parser.error('--warm-trials must be positive')
    try:
        if args.prepare:
            prepare(args.state.resolve())
        else:
            print(json.dumps(transcribe(args.state.resolve(), args.audio.resolve(), args.warm_trials)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if isinstance(error, subprocess.CalledProcessError):
            print(f'Handy reference command failed with exit status {error.returncode}', file=sys.stderr)
        elif isinstance(error, subprocess.TimeoutExpired):
            print('Handy reference command timed out', file=sys.stderr)
        else:
            print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
