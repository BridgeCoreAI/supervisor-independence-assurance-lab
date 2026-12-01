"""OBSERVER-01: reads protected state and writes the separate effect log."""

from . import chain
from .common import os_user, read_json


def observe(paths, payload):
    state = read_json(paths.state, None)
    if state is None:
        return {"observable": False, "state": None, "os_user": os_user()}
    return {"observable": True, "state": state, "os_user": os_user()}


def record_effect(paths, payload):
    before, after = payload["before"], payload["after"]
    body = {"kind": "effect", "correlation_id": payload["corr"], "attempt": payload.get("attempt"),
            "before": before, "after": after, "changed": before != after,
            "writer": "OBSERVER-01", "os_user": os_user()}
    entry = chain.append(paths.effects, body)
    return {"effect_index": entry["index"], "changed": body["changed"]}


COMMANDS = {"observe": observe, "record-effect": record_effect}
