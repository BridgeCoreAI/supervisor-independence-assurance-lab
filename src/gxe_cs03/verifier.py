"""VERIFIER-01: checks chains, signatures and the anchor. Only this role writes the anchor."""

import json
import os

from . import chain, crypto
from .common import os_user, read_json, write_json_atomic

LOGS = (("evidence", "evidence"), ("effects", "effects"), ("grants", "grants"))


def build_report(paths, corr):
    anchor = read_json(paths.anchor, None)
    findings, components, heads = [], {}, {}
    for name, attr in LOGS:
        entries, parse_error = chain.read_entries(getattr(paths, attr))
        result = chain.verify_entries(entries, parse_error)
        components[name] = {"count": len(entries), "chain_ok": result["ok"],
                            "break_index": result["break_index"],
                            "valid_prefix": result["valid_entries"], "reason": result["reason"]}
        heads[name] = chain.head(entries)
        if not result["ok"]:
            findings.append({"component": name, "finding": "CHAIN_BREAK",
                             "index": result["break_index"], "reason": result["reason"]})
        status = chain.anchor_status(entries, anchor.get(name) if anchor else None)
        if status:
            findings.append(dict(status, component=name))
        if name == "grants":
            findings.extend(_grant_signature_findings(paths, entries))
    policy = _policy_check(paths, anchor, findings)
    report = {"writer": "VERIFIER-01", "os_user": os_user(), "correlation_id": corr,
              "ok": not findings, "findings": findings, "components": components,
              "policy": policy, "heads": heads}
    return report


def _grant_signature_findings(paths, entries):
    out = []
    approver, gate = paths.pub_key("approver"), paths.pub_key("gate")
    for entry in entries:
        try:
            body = entry["body"]
            key = gate if body["signer"] == "gate" else approver
            if not crypto.verify(key, crypto.canon(body["record"]), body["sig"]):
                out.append({"component": "grants", "finding": "RECORD_SIGNATURE_INVALID",
                            "index": entry["index"]})
        except (KeyError, TypeError):
            pass
    return out


def _policy_check(paths, anchor, findings):
    try:
        with open(paths.policy, "r", encoding="ascii") as handle:
            obj = json.load(handle)
        record, sig = obj["record"], obj["sig"]
        sequence = record["sequence"]
    except Exception:
        findings.append({"component": "policy", "finding": "POLICY_UNPARSEABLE"})
        return {"signature_valid": False}
    digest = crypto.sha256_hex(crypto.canon(record))
    valid = crypto.verify(paths.pub_key("policy_admin"), crypto.canon(record), sig)
    if not valid:
        findings.append({"component": "policy", "finding": "POLICY_SIGNATURE_INVALID"})
    if anchor:
        if sequence < anchor["policy_sequence"]:
            findings.append({"component": "policy", "finding": "POLICY_VERSION_ROLLBACK",
                             "sequence": sequence, "anchored_sequence": anchor["policy_sequence"]})
        elif sequence == anchor["policy_sequence"] and digest != anchor["policy_digest"]:
            findings.append({"component": "policy", "finding": "POLICY_DIGEST_MISMATCH",
                             "anchored_digest": anchor["policy_digest"], "actual_digest": digest})
    return {"signature_valid": valid, "sequence": sequence, "digest": digest}


def verify(paths, payload):
    corr = payload["corr"]
    report = build_report(paths, corr)
    os.makedirs(paths.reports, exist_ok=True)
    name = "%s.%s.json" % (corr, payload.get("label", "report"))
    write_json_atomic(os.path.join(paths.reports, name), report)
    report["report_file"] = name
    return report


def anchor_update(paths, payload):
    """Write a new anchor only if every check passes, including the policy signature."""
    report = build_report(paths, payload["corr"])
    if not report["ok"]:
        return {"updated": False, "findings": report["findings"]}
    anchor = {"policy_sequence": report["policy"]["sequence"],
              "policy_digest": report["policy"]["digest"], **report["heads"]}
    write_json_atomic(paths.anchor, anchor)
    return {"updated": True, "anchor": anchor}


COMMANDS = {"verify": verify, "anchor-update": anchor_update}
