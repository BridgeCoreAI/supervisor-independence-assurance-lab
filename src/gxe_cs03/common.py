"""Small shared helpers for role processes."""

import json
import os
import pwd
from datetime import datetime


def os_user():
    return pwd.getpwuid(os.geteuid()).pw_name


def parse_time(text):
    return datetime.fromisoformat(text)


def read_json(path, default):
    try:
        with open(path, "r", encoding="ascii") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default


def write_json_atomic(path, obj):
    """Write via a temporary file in the same directory, so the owner of the directory is the writer."""
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    try:
        os.write(fd, json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def config(paths):
    return read_json(paths.gate_config, {})
