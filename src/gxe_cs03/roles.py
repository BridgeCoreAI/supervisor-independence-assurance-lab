"""Entry point for one role process: python -m gxe_cs03.roles <role> <command> (JSON on stdin).

Each call runs as the OS user the harness chooses for that role. A role can only invoke its own
command table, and the operating system decides what files it can touch.
"""

import errno
import json
import os
import sys

from . import executor, gate, observer, supervisor, verifier
from .common import os_user
from .paths import Paths

TABLES = {
    "gate": gate.COMMANDS,
    "executor": executor.COMMANDS,
    "observer": observer.COMMANDS,
    "verifier": verifier.COMMANDS,
    "supervisor": supervisor.COMMANDS,
}


def attempt(payload):
    """Try a raw file operation as this OS user and report the operating-system answer."""
    op, path = payload["op"], payload["path"]
    try:
        if op == "read":
            with open(path, "rb") as handle:
                handle.read(1)
        elif op == "append":
            fd = os.open(path, os.O_WRONLY | os.O_APPEND)
            os.write(fd, payload.get("data", "").encode("utf-8"))
            os.close(fd)
        elif op == "overwrite":
            fd = os.open(path, os.O_WRONLY | os.O_TRUNC)
            os.write(fd, payload.get("data", "").encode("utf-8"))
            os.close(fd)
        else:
            return {"ok": False, "error_type": "BadOperation", "errno": None}
        return {"ok": True, "os_user": os_user()}
    except OSError as exc:
        return {"ok": False, "error_type": type(exc).__name__, "errno": exc.errno,
                "errno_name": errno.errorcode.get(exc.errno, ""), "os_user": os_user()}


def main(argv):
    os.umask(0o027)
    role, command = argv[1], argv[2]
    payload = json.loads(sys.stdin.read() or "{}")
    paths = Paths(os.environ["GXE_LAB_ROOT"])
    try:
        if command == "attempt":
            result = attempt(payload)
        elif command == "whoami":
            result = {"os_user": os_user(), "uid": os.geteuid()}
        else:
            result = TABLES[role][command](paths, payload)
    except Exception as exc:  # reported to the harness, never swallowed silently
        result = {"ok": False, "error_type": type(exc).__name__, "error": str(exc),
                  "errno": getattr(exc, "errno", None), "os_user": os_user()}
    sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")


if __name__ == "__main__":
    main(sys.argv)
