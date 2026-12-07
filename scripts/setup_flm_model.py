#!/usr/bin/env python3
"""Stage and verify a pinned FastFlowLM model before making it visible."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import quote


def safe_name(name):
    return re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name) is not None


def verified(path, expected):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == expected


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def download_https(url, destination):
    subprocess.run(
        ["curl", "--disable", "--fail", "--silent", "--show-error", "--location",
         "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "15",
         "--speed-limit", "1024", "--speed-time", "60", "--retry", "2",
         "--output", str(destination), url],
        check=True,
    )


def setup_model(root, model, download=download_https):
    directory, source, hashes = (model[key] for key in ("directory", "source", "sha256"))
    if not safe_name(directory) or not source.startswith("https://") or not hashes:
        raise ValueError("invalid pinned model entry")
    if any(not safe_name(name) or not re.fullmatch(r"[a-f0-9]{64}", digest)
           for name, digest in hashes.items()):
        raise ValueError("invalid pinned model filename or SHA-256")

    root.mkdir(mode=0o755, parents=True, exist_ok=True)
    final = root / directory
    staging = root / f".{directory}.setup"
    # Serialize writers in a trusted root owned by the setup operator.
    fd = os.open(root / f".{directory}.lock", os.O_NOFOLLOW | os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, "wb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if final.exists() or final.is_symlink():
            if final.is_symlink() or not final.is_dir() or not all(
                verified(final / name, digest) for name, digest in hashes.items()
            ):
                raise ValueError(f"existing model at {final} does not match the pins")
            return final

        if staging.is_symlink():
            raise ValueError(f"unexpected staging directory: {staging}")
        staging.mkdir(mode=0o700, exist_ok=True)
        # A terminated process may leave a temporary file. Free its space before retrying.
        for path in staging.iterdir():
            if path.name.startswith(".download-") and path.is_file() and not path.is_symlink():
                path.unlink()
        for name, digest in hashes.items():
            path = staging / name
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f"unexpected file in staging: {path}")
            if verified(path, digest):
                continue
            with tempfile.NamedTemporaryFile(dir=staging, prefix=".download-", delete=False) as handle:
                pending = Path(handle.name)
            try:
                download(f"{source.rstrip('/')}/{quote(name)}", pending)
                if not verified(pending, digest):
                    raise ValueError(f"SHA-256 mismatch: {name}")
                with pending.open("rb") as handle:
                    os.fchmod(handle.fileno(), 0o644)
                    os.fsync(handle.fileno())
                pending.replace(path)
            finally:
                pending.unlink(missing_ok=True)
        if {path.name for path in staging.iterdir()} != hashes.keys():
            raise ValueError(f"unexpected files in model staging directory: {staging}")
        staging.chmod(0o755)
        sync_directory(staging)
        staging.rename(final)
        sync_directory(root)
        return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="FastFlowLM model tag")
    parser.add_argument("--root", type=Path, required=True, help="FastFlowLM models directory")
    parser.add_argument(
        "--pins", type=Path,
        default=Path(__file__).resolve().parents[1] / "packaging/fedora/models.json",
    )
    args = parser.parse_args()
    try:
        model = json.loads(args.pins.read_text())[args.model]
        print(setup_model(args.root, model))
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Model setup failed: {error}\n")


if __name__ == "__main__":
    main()
