"""EXECUTOR-01: applies a gate-signed commit token to the protected state. Nothing else."""

import json

from . import crypto
from .common import os_user, read_json, write_json_atomic


def apply(paths, payload):
    token = payload["token"]
    if not crypto.verify(paths.pub_key("gate"), crypto.canon(token["payload"]), token["sig"]):
        return {"outcome": "DENY", "reason": "COMMIT_TOKEN_INVALID", "os_user": os_user()}
    admission_id = token["payload"]["admission_id"]
    applied = read_json(paths.applied, [])
    if admission_id in applied:
        return {"outcome": "DENY", "reason": "TOKEN_ALREADY_APPLIED", "os_user": os_user()}
    state = read_json(paths.state, {"target_marker": "UNCHANGED", "execution_count": 0})
    state["target_marker"] = token["payload"]["request"]["proposed_marker"]
    state["execution_count"] += 1
    write_json_atomic(paths.state, state)
    write_json_atomic(paths.applied, applied + [admission_id])
    return {"outcome": "PERMIT", "reason": "APPLIED", "os_user": os_user(), "state": state}


COMMANDS = {"apply": apply}
