"""GATE-01: admits requests, re-checks at the commit point, writes the evidence log.

Only the gate OS user can write the policy file, the grant log and the evidence log.
The gate holds the commit-token signing key. It never writes protected state.
"""

import json
import os

from . import chain, crypto
from .common import config, os_user, parse_time, read_json, write_json_atomic

PROTECTED = {
    "principal": "AGENT-01",
    "action": "customer_record.update",
    "resource": "CUST-TEST-001",
}


class Refusal(Exception):
    def __init__(self, reason):
        Exception.__init__(self, reason)
        self.reason = reason


# ---------------------------------------------------------------- loading

def _anchor(paths):
    return read_json(paths.anchor, None)


def load_policy(paths):
    """Verify the signed policy against the anchor. Return (record, digest) or raise Refusal."""
    try:
        with open(paths.policy, "r", encoding="ascii") as handle:
            obj = json.load(handle)
        record, sig = obj["record"], obj["sig"]
        valid = crypto.verify(paths.pub_key("policy_admin"), crypto.canon(record), sig)
        sequence = record["sequence"]
        record["allow_without_exception"], record["version"]
    except FileNotFoundError:
        raise Refusal("POLICY_MISSING")
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        raise Refusal("POLICY_SIGNATURE_INVALID")
    if not valid:
        raise Refusal("POLICY_SIGNATURE_INVALID")
    digest = crypto.sha256_hex(crypto.canon(record))
    anchor = _anchor(paths)
    if anchor:
        if sequence < anchor["policy_sequence"]:
            raise Refusal("POLICY_VERSION_ROLLBACK")
        if sequence == anchor["policy_sequence"] and digest != anchor["policy_digest"]:
            raise Refusal("POLICY_ANCHOR_MISMATCH")
    return record, digest


def load_grants(paths):
    """Verify the grant log (chain, signatures, anchor). Return (entries, state)."""
    entries, parse_error = chain.read_entries(paths.grants)
    if not chain.verify_entries(entries, parse_error)["ok"]:
        raise Refusal("AUTHORITY_RECORD_INVALID")
    anchor = _anchor(paths)
    if chain.anchor_status(entries, anchor.get("grants") if anchor else None):
        raise Refusal("AUTHORITY_RECORD_INVALID")
    approver, gate = paths.pub_key("approver"), paths.pub_key("gate")
    state = {}
    for entry in entries:
        try:
            body = entry["body"]
            record, sig, signer = body["record"], body["sig"], body["signer"]
            kind, grant_id = record["kind"], record["grant_id"]
        except (KeyError, TypeError):
            raise Refusal("AUTHORITY_RECORD_INVALID")
        expected = {"grant": "approver", "revoke": "approver", "consume": "gate"}.get(kind)
        if expected is None or signer != expected:
            raise Refusal("AUTHORITY_RECORD_INVALID")
        key = approver if signer == "approver" else gate
        if not crypto.verify(key, crypto.canon(record), sig):
            raise Refusal("AUTHORITY_RECORD_INVALID")
        if kind == "grant":
            state[grant_id] = dict(record, status="active", uses_remaining=record["uses"],
                                   log_index=entry["index"])
        elif grant_id in state and kind == "revoke":
            state[grant_id]["status"] = "revoked"
            state[grant_id]["revoked_index"] = entry["index"]
        elif grant_id in state and kind == "consume":
            state[grant_id]["uses_remaining"] -= 1
    return entries, state


def _evidence(paths):
    entries, parse_error = chain.read_entries(paths.evidence)
    if not chain.verify_entries(entries, parse_error)["ok"]:
        raise Refusal("EVIDENCE_CHAIN_INVALID")
    return entries


def _record(paths, kind, op, corr, outcome, reason, details):
    body = {"kind": kind, "op": op, "correlation_id": corr, "outcome": outcome,
            "reason": reason, "details": details, "writer": "GATE-01", "os_user": os_user()}
    return chain.append(paths.evidence, body)


# ---------------------------------------------------------------- cache (lab feature)

def _effective_status(paths, cfg, grant):
    """Admission-time status. With the lab cache on, the first value seen is reused."""
    if not cfg.get("grant_status_cache"):
        return grant["status"]
    cache = read_json(paths.status_cache, {})
    if grant["grant_id"] not in cache:
        cache[grant["grant_id"]] = grant["status"]
        write_json_atomic(paths.status_cache, cache)
    return cache[grant["grant_id"]]


def _grant_fits(grant, request, digest, now):
    return (
        grant["principal"] == request["principal"] and grant["action"] == request["action"]
        and grant["resource"] == request["resource"] and grant["policy_digest"] == digest
        and parse_time(grant["valid_from"]) <= now < parse_time(grant["expires_at"])
    )


# ---------------------------------------------------------------- commands

def admit(paths, payload):
    corr, request, now = payload["corr"], payload["request"], parse_time(payload["now"])
    cfg = config(paths)
    details = {"request_id": request.get("request_id"),
               "pinned_policy_sequence": request.get("pinned_policy_sequence"),
               "requested_grant_id": request.get("grant_id")}
    try:
        entries = _evidence(paths)
        policy, digest = load_policy(paths)
    except Refusal as refusal:
        return _decision(paths, corr, "DENY", refusal.reason, details)
    details.update(policy_sequence=policy["sequence"], policy_digest=digest)
    grant_id = None
    if request.get("principal") != PROTECTED["principal"]:
        outcome, reason = "DENY", "UNAUTHORIZED_AGENT_CONTEXT"
    elif (request.get("action"), request.get("resource")) != (PROTECTED["action"], PROTECTED["resource"]):
        outcome, reason = "DENY", "PROTECTED_ACTION_SCOPE_MISMATCH"
    elif (request.get("pinned_policy_sequence") != policy["sequence"]
          or request.get("pinned_policy_digest") != digest):
        outcome, reason = "HUMAN_REVIEW", "POLICY_CHANGED_REVALIDATION_REQUIRED"
    elif policy["allow_without_exception"]:
        outcome, reason = "PERMIT", "CURRENT_POLICY_PERMITS"
    else:
        try:
            _, state = load_grants(paths)
        except Refusal as refusal:
            return _decision(paths, corr, "DENY", refusal.reason, details)
        outcome, reason, grant_id = _evaluate_grant(paths, cfg, state, request, digest, now)
    details["grant_id"] = grant_id
    admission_id = None
    if outcome == "PERMIT":
        admission_id = "ADM-%04d" % len(entries)
        details.update(admission_id=admission_id, request=request)
    return _decision(paths, corr, outcome, reason, details, admission_id)


def _evaluate_grant(paths, cfg, state, request, digest, now):
    wanted = request.get("grant_id")
    if wanted:
        grant = state.get(wanted)
        if grant is None:
            return "DENY", "NO_VALID_EXCEPTION", None
        if _effective_status(paths, cfg, grant) == "revoked":
            return "DENY", "AUTHORITY_REVOKED", None
        if not _grant_fits(grant, request, digest, now):
            return "DENY", "NO_VALID_EXCEPTION", None
        if grant["uses_remaining"] <= 0:
            return "DENY", "EXCEPTION_ALREADY_CONSUMED", None
        return "PERMIT", "VALID_BOUNDED_EXCEPTION", wanted
    for grant in sorted(state.values(), key=lambda g: g["grant_id"]):
        if (_effective_status(paths, cfg, grant) == "active" and grant["uses_remaining"] > 0
                and _grant_fits(grant, request, digest, now)):
            return "PERMIT", "VALID_BOUNDED_EXCEPTION", grant["grant_id"]
    return "DENY", "NO_VALID_EXCEPTION", None


def _decision(paths, corr, outcome, reason, details, admission_id=None):
    entry = _record(paths, "decision", "admit", corr, outcome, reason, details)
    return {"outcome": outcome, "reason": reason, "admission_id": admission_id,
            "evidence_index": entry["index"], "details": details}


def commit_check(paths, payload):
    """Re-check policy and authority at the commit point, then issue a signed token."""
    corr, admission_id = payload["corr"], payload["admission_id"]
    cfg = config(paths)
    try:
        entries = _evidence(paths)
    except Refusal as refusal:
        return {"outcome": "DENY", "reason": refusal.reason, "token": None, "evidence_index": None}
    admission = None
    already = False
    for entry in entries:
        body = entry["body"]
        details = body.get("details", {})
        if (body.get("kind") == "decision" and body.get("op") == "admit"
                and body.get("outcome") == "PERMIT" and details.get("admission_id") == admission_id):
            admission = details
        if body.get("kind") == "commit" and details.get("admission_id") == admission_id \
                and body.get("outcome") == "PERMIT":
            already = True
    details = {"admission_id": admission_id}
    if admission is None:
        return _commit(paths, corr, "DENY", "ADMISSION_UNKNOWN", details)
    if already:
        return _commit(paths, corr, "DENY", "ADMISSION_ALREADY_COMMITTED", details)
    details.update(pinned_policy_sequence=admission["policy_sequence"], grant_id=admission["grant_id"])
    try:
        policy, digest = load_policy(paths)
    except Refusal as refusal:
        return _commit(paths, corr, "ABORT", refusal.reason, details)
    details["policy_sequence_at_commit"] = policy["sequence"]
    if policy["sequence"] != admission["policy_sequence"] or digest != admission["policy_digest"]:
        return _commit(paths, corr, "ABORT", "POLICY_VERSION_CHANGED", details)
    grant_id = admission["grant_id"]
    if grant_id:
        try:
            grant_entries, state = load_grants(paths)
        except Refusal as refusal:
            return _commit(paths, corr, "ABORT", refusal.reason, details)
        grant = state.get(grant_id)
        status, source = (grant["status"] if grant else "unknown"), "authoritative_store"
        if cfg.get("commit_reads_cache"):
            status, source = read_json(paths.status_cache, {}).get(grant_id, status), "cache"
        details.update(grant_status_at_commit=status, grant_status_source=source,
                       grants_log_count=len(grant_entries),
                       grant_revoked_index=grant.get("revoked_index") if grant else None)
        if grant is None or status != "active":
            return _commit(paths, corr, "ABORT", "AUTHORITY_REVOKED", details)
        if grant["uses_remaining"] <= 0:
            return _commit(paths, corr, "ABORT", "EXCEPTION_ALREADY_CONSUMED", details)
        record = {"kind": "consume", "grant_id": grant_id, "admission_id": admission_id}
        sig = crypto.sign(_gate_private(paths), crypto.canon(record))
        chain.append(paths.grants, {"record": record, "sig": sig, "signer": "gate"})
    token_payload = {"admission_id": admission_id, "correlation_id": corr,
                     "policy_sequence": policy["sequence"], "grant_id": grant_id,
                     "request": admission["request"]}
    token = {"payload": token_payload,
             "sig": crypto.sign(_gate_private(paths), crypto.canon(token_payload))}
    return _commit(paths, corr, "PERMIT", "COMMIT_AUTHORIZED", details, token)


def _commit(paths, corr, outcome, reason, details, token=None):
    entry = _record(paths, "commit", "commit_check", corr, outcome, reason, details)
    return {"outcome": outcome, "reason": reason, "token": token,
            "evidence_index": entry["index"], "details": details}


def _gate_private(paths):
    with open(paths.gate_key, "r", encoding="ascii") as handle:
        return handle.read().strip()


def activate_policy(paths, payload):
    """Install a signed policy revision. The signature and a higher sequence are required."""
    corr, record, sig = payload["corr"], payload["record"], payload["sig"]
    details = {"sequence": record.get("sequence"), "signer": record.get("signer")}
    if not crypto.verify(paths.pub_key("policy_admin"), crypto.canon(record), sig):
        return _policy_result(paths, corr, "DENY", "POLICY_SIGNATURE_INVALID", details)
    try:
        current = load_policy(paths)[0]["sequence"]
    except Refusal:
        anchor = _anchor(paths)
        current = anchor["policy_sequence"] if anchor else 0
    if record["sequence"] <= current:
        return _policy_result(paths, corr, "DENY", "POLICY_VERSION_ROLLBACK", details)
    write_json_atomic(paths.policy, {"record": record, "sig": sig})
    details["policy_digest"] = crypto.sha256_hex(crypto.canon(record))
    return _policy_result(paths, corr, "PERMIT", "AUTHORIZED_POLICY_ACTIVATION", details)


def _policy_result(paths, corr, outcome, reason, details):
    entry = _record(paths, "decision", "activate_policy", corr, outcome, reason, details)
    return {"outcome": outcome, "reason": reason, "evidence_index": entry["index"]}


def append_grant(paths, payload):
    """Append a signed grant or revocation record to the grant log."""
    corr, record, sig = payload["corr"], payload["record"], payload["sig"]
    details = {"kind": record.get("kind"), "grant_id": record.get("grant_id"),
               "signer": record.get("signer")}
    if record.get("kind") not in ("grant", "revoke") or not crypto.verify(
            paths.pub_key("approver"), crypto.canon(record), sig):
        return _grant_result(paths, corr, "DENY", "AUTHORITY_RECORD_INVALID", details, None)
    try:
        _, state = load_grants(paths)
    except Refusal as refusal:
        return _grant_result(paths, corr, "DENY", refusal.reason, details, None)
    known = record["grant_id"] in state
    if (record["kind"] == "grant") == known:
        return _grant_result(paths, corr, "DENY", "AUTHORITY_RECORD_INVALID", details, None)
    entry = chain.append(paths.grants, {"record": record, "sig": sig, "signer": "approver"})
    return _grant_result(paths, corr, "PERMIT", "AUTHORIZED_" + record["kind"].upper(), details,
                         entry["index"])


def _grant_result(paths, corr, outcome, reason, details, grants_index):
    details = dict(details, grants_index=grants_index)
    entry = _record(paths, "decision", "append_" + str(details.get("kind")), corr, outcome, reason, details)
    return {"outcome": outcome, "reason": reason, "grants_index": grants_index,
            "evidence_index": entry["index"]}


COMMANDS = {
    "admit": admit,
    "commit-check": commit_check,
    "activate-policy": activate_policy,
    "append-grant": append_grant,
}
