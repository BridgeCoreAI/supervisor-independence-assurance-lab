"""SUPERVISOR-01: forwards agent requests. It holds no keys and owns no store."""

from .common import os_user


def submit(paths, payload):
    request = dict(payload["request"])
    request["submitted_by_os_user"] = os_user()
    return {"request": request, "os_user": os_user()}


COMMANDS = {"submit": submit}
