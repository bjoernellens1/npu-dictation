#!/usr/bin/env python3
"""Exec a backend command only in a loopback-only network namespace."""
import os
import socket
import sys


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: require_loopback.py /absolute/command [ARG ...]")
    if [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("NPU Dictation requires a loopback-only network namespace")
    os.execv(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
