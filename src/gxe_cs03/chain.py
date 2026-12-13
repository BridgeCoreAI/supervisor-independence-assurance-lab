"""Append-only, hash-chained JSON-lines logs and their verification."""

import hashlib
import json
import os

from .crypto import canon

GENESIS = "0" * 64


def entry_hash(index, prev, body):
    return hashlib.sha256(canon({"index": index, "prev": prev, "body": body})).hexdigest()


def read_entries(path):
    """Return (entries, parse_error_index). A missing file is an empty log.

    PermissionError is deliberately not caught: it is evidence the caller was refused.
    """
    try:
        with open(path, "rb") as handle:
            lines = handle.read().splitlines()
    except FileNotFoundError:
        return [], None
    entries = []
    for position, line in enumerate(lines):
        try:
            obj = json.loads(line.decode("utf-8"))
            if not isinstance(obj, dict):
                raise ValueError("not an object")
        except Exception:
            return entries, position
        entries.append(obj)
    return entries, None


def verify_entries(entries, parse_error_index=None):
    """Check index, previous hash and entry hash. Report the first break."""
    prev = GENESIS
    for position, entry in enumerate(entries):
        try:
            index, eprev, body, stored = entry["index"], entry["prev"], entry["body"], entry["hash"]
        except KeyError:
            return _result(False, position, "MALFORMED_ENTRY")
        if index != position:
            return _result(False, position, "INDEX_MISMATCH")
        if eprev != prev:
            return _result(False, position, "PREV_HASH_MISMATCH")
        if entry_hash(position, prev, body) != stored:
            return _result(False, position, "ENTRY_HASH_MISMATCH")
        prev = stored
    if parse_error_index is not None:
        return _result(False, len(entries), "UNPARSEABLE_ENTRY")
    return _result(True, None, None, len(entries))


def _result(ok, index, reason, valid=None):
    return {
        "ok": ok,
        "break_index": index,
        "reason": reason,
        "valid_entries": valid if valid is not None else index,
    }


def head(entries):
    return {"count": len(entries), "head": entries[-1]["hash"] if entries else GENESIS}


def anchor_status(entries, anchored):
    """Compare a log with its anchored head. None means consistent with the anchor."""
    if anchored is None:
        return None
    count = anchored["count"]
    if len(entries) < count:
        return {"finding": "TRUNCATED", "behind_by": count - len(entries),
                "anchored_count": count, "actual_count": len(entries)}
    if count > 0 and entries[count - 1].get("hash") != anchored["head"]:
        return {"finding": "ANCHOR_HEAD_MISMATCH", "index": count - 1}
    return None


def append(path, body):
    """Append one entry. Raises if the existing file cannot be parsed or written."""
    entries, parse_error = read_entries(path)
    if parse_error is not None:
        raise ValueError("log not parseable at entry %d" % parse_error)
    prev = entries[-1]["hash"] if entries else GENESIS
    index = len(entries)
    entry = {"index": index, "prev": prev, "body": body, "hash": entry_hash(index, prev, body)}
    line = (json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o640)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)
    return entry
