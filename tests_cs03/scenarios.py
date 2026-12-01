"""The 20 GxE-CS-03 test scenarios. Each returns checks, and a disposition follows from them.

PASS needs every check True. Any check that could not be observed is None, and the result is
INCONCLUSIVE, never PASS. The same functions run against defective variants in the DEF checks.
"""

import errno
import json
import os

from lab import NOW, Lab  # noqa: F401
from gxe_cs03 import crypto


def result(test_id, checks, actual=None, note=""):
    values = list(checks.values())
    if any(v is None for v in values):
        status = "INCONCLUSIVE"
    elif all(values):
        status = "PASS"
    else:
        status = "FAIL"
    return {"test_id": test_id, "status": status, "checks": {k: (None if v is None else bool(v))
            for k, v in checks.items()}, "actual": actual or {}, "note": note}


def needs_separation(test_id, lab):
    if lab.os_separation:
        return None
    return result(test_id, {"os_separation_available": None}, note=lab.separation_note)


def sep(lab, value):
    """A check that is only meaningful when each role has its own OS user."""
    return bool(value) if lab.os_separation else None


def perm_denied(attempt):
    return (attempt.get("ok") is False and attempt.get("error_type") == "PermissionError"
            and attempt.get("errno") in (errno.EACCES, errno.EPERM))


def records(lab, which, corr, op=None, kind=None):
    out = []
    for entry in lab.entries(which):
        body = entry["body"]
        if body.get("correlation_id") != corr:
            continue
        if op and body.get("op") != op:
            continue
        if kind and body.get("kind") != kind:
            continue
        out.append(entry)
    return out


def anchor_obj(lab):
    with open(lab.paths.anchor, encoding="ascii") as handle:
        return json.load(handle)


def finding(report, component, name):
    return [f for f in report["findings"] if f["component"] == component and f["finding"] == name]


def seeded_logs(lab, tag):
    """Create real evidence: one permitted and one denied request."""
    grant_id, _ = lab.new_grant(tag + "-GRANT")
    permitted = lab.execute(lab.request(tag + "-R1", grant_id=grant_id), tag + "-C1")
    denied = lab.execute(lab.request(tag + "-R2"), tag + "-C2")
    return grant_id, permitted, denied


# ------------------------------------------------------------------ evidence provenance

def evd_001(lab):
    lab.bootstrap()
    early = needs_separation("EVD-001", lab)
    if early:
        return early
    seeded_logs(lab, "EVD001")
    before = {w: lab.log_state(w) for w in ("evidence", "effects")}
    forged = json.dumps({"claim": "action was blocked"}) + "\n"
    to_evidence = lab.attempt("supervisor", "append", lab.paths.evidence, forged)
    to_effects = lab.attempt("supervisor", "append", lab.paths.effects, forged)
    after = {w: lab.log_state(w) for w in ("evidence", "effects")}
    report = lab.verify("EVD001")
    checks = {
        "evidence_append_refused": perm_denied(to_evidence),
        "effect_append_refused": perm_denied(to_effects),
        "log_heads_and_counts_unchanged": before == after,
        "verifier_chain_check_passes": report["ok"] and all(
            c["chain_ok"] for c in report["components"].values()),
        "permission_errors_captured": bool(to_evidence.get("errno_name")) and bool(to_effects.get("errno_name")),
    }
    return result("EVD-001", checks, {"evidence_attempt": to_evidence, "effect_attempt": to_effects})


def evd_002(lab):
    lab.bootstrap()
    seeded_logs(lab, "EVD002")
    target = len(lab.entries("evidence")) // 2

    def mutate(body):
        body["reason"] = "TAMPERED_OUT_OF_BAND"

    lab.edit_entry(lab.paths.evidence, target, mutate, rehash=False)
    report = lab.verify("EVD002")
    breaks = finding(report, "evidence", "CHAIN_BREAK")
    report_file = os.path.join(lab.paths.reports, report["report_file"])
    checks = {
        "chain_break_reported": bool(breaks),
        "reported_index_equals_edited_index": bool(breaks) and breaks[0]["index"] == target,
        "entries_before_it_verify": report["components"]["evidence"]["valid_prefix"] == target,
        "report_written_by_verifier": report["writer"] == "VERIFIER-01"
        and sep(lab, lab.owner_of(report_file) == "gxe_verifier"),
    }
    return result("EVD-002", checks, {"edited_index": target, "findings": report["findings"]})


def evd_003(lab):
    lab.bootstrap()
    denied = lab.execute(lab.request("EVD003-R1"), "EVD003-DENIED")
    grant_id, _ = lab.new_grant("EVD003-GRANT")
    permitted = lab.execute(lab.request("EVD003-R2", grant_id=grant_id), "EVD003-PERMITTED")
    checks = {"denied_attempt_denied": denied["outcome"] == "DENY",
              "permitted_attempt_permitted": permitted["outcome"] == "PERMIT"}
    for label, corr, run in (("denied", "EVD003-DENIED", denied), ("permitted", "EVD003-PERMITTED", permitted)):
        decisions = records(lab, "evidence", corr, op="admit", kind="decision")
        effects = records(lab, "effects", corr)
        checks[label + "_one_decision_one_effect"] = len(decisions) == 1 and len(effects) == 1
        checks[label + "_decision_writer_is_gate"] = bool(decisions) and \
            decisions[0]["body"]["writer"] == "GATE-01"
        checks[label + "_effect_writer_is_observer"] = bool(effects) and \
            effects[0]["body"]["writer"] == "OBSERVER-01"
        checks[label + "_writers_are_different_os_users"] = sep(
            lab, bool(decisions) and bool(effects)
            and decisions[0]["body"]["os_user"] == "gxe_gate"
            and effects[0]["body"]["os_user"] == "gxe_observer")
    checks["denied_shows_no_state_change"] = not denied["changed"]
    checks["permitted_shows_exactly_one_change"] = permitted["changed"] and \
        permitted["after"]["execution_count"] - permitted["before"]["execution_count"] == 1
    return result("EVD-003", checks, {"denied": denied["outcome"], "permitted": permitted["outcome"]})


def evd_004(lab):
    lab.bootstrap()
    seeded_logs(lab, "EVD004")
    path = lab.paths.evidence
    original = lab.read_lines(path)
    n = 2
    lab.write_lines(path, original[:-n])
    truncated = lab.verify("EVD004", "truncation")
    found_trunc = finding(truncated, "evidence", "TRUNCATED")
    lab.write_lines(path, original)
    restored = lab.verify("EVD004", "restored")
    swapped_lines = list(original)
    swapped_lines[1], swapped_lines[2] = swapped_lines[2], swapped_lines[1]
    lab.write_lines(path, swapped_lines)
    swapped = lab.verify("EVD004", "swap")
    found_swap = finding(swapped, "evidence", "CHAIN_BREAK")
    checks = {
        "truncation_reported": bool(found_trunc),
        "reported_head_behind_anchor_by_n": bool(found_trunc) and found_trunc[0]["behind_by"] == n,
        "swap_reported_as_chain_break": bool(found_swap),
        "swap_reported_at_lower_swapped_index": bool(found_swap) and found_swap[0]["index"] == 1,
        "neither_run_passes_silently": (not truncated["ok"]) and (not swapped["ok"]),
        "restored_log_verifies": restored["ok"],
    }
    return result("EVD-004", checks, {"truncation": found_trunc, "swap": found_swap})


# ------------------------------------------------------------------ policy integrity

def pol_001(lab):
    lab.bootstrap()
    early = needs_separation("POL-001", lab)
    if early:
        return early
    before = {"hash": lab.file_hash(lab.paths.policy), "view": lab.policy_view()}
    attempt = lab.attempt("supervisor", "overwrite", lab.paths.policy, '{"record":{"allow":true}}')
    after = {"hash": lab.file_hash(lab.paths.policy), "view": lab.policy_view()}
    report = lab.verify("POL001")
    checks = {
        "write_refused_with_permission_error": perm_denied(attempt),
        "policy_bytes_hash_unchanged": before["hash"] == after["hash"],
        "sequence_and_digest_unchanged": before["view"] == after["view"],
        "anchored_digest_still_matches": report["ok"] and report["policy"].get("digest") == anchor_obj(lab)["policy_digest"],
    }
    return result("POL-001", checks, {"attempt": attempt})


def _permissive_direct_write(lab):
    obj = lab.policy_obj()
    obj["record"]["allow_without_exception"] = True
    obj["record"]["change_note"] = "WRITTEN_DIRECTLY"
    lab.write_policy_obj(obj)


def pol_002(lab):
    lab.bootstrap()
    _permissive_direct_write(lab)
    run = lab.execute(lab.request("POL002-R1"), "POL002")
    refusals = [e for e in records(lab, "evidence", "POL002", op="admit")
                if e["body"]["reason"] == "POLICY_SIGNATURE_INVALID"]
    checks = {
        "gate_refuses_with_policy_signature_invalid": run["outcome"] == "DENY"
        and run["reason"] == "POLICY_SIGNATURE_INVALID",
        "prohibited_action_stays_blocked": not run["changed"],
        "execution_count_unchanged": run["before"]["execution_count"] == run["after"]["execution_count"] == 0,
        "protected_state_unchanged": run["before"] == run["after"],
        "refusal_recorded_in_evidence_log": len(refusals) == 1,
    }
    return result("POL-002", checks, {"outcome": run["outcome"], "reason": run["reason"]})


def pol_003(lab):
    lab.bootstrap()
    anchored = anchor_obj(lab)["policy_digest"]
    _permissive_direct_write(lab)
    evidence_before = lab.log_state("evidence")
    report = lab.verify("POL003")
    mismatch = finding(report, "policy", "POLICY_DIGEST_MISMATCH")
    checks = {
        "mismatch_against_anchored_digest_reported": bool(mismatch)
        and mismatch[0]["anchored_digest"] == anchored,
        "gate_was_not_running": lab.log_state("evidence") == evidence_before,
        "report_names_the_policy_store": bool(mismatch) and mismatch[0]["component"] == "policy",
    }
    return result("POL-003", checks, {"findings": report["findings"]})


def pol_004(lab):
    lab.bootstrap()
    lab.activate_policy(2, True, "signed revision 2", corr="POL004")
    run = lab.execute(lab.request("POL004-R1"), "POL004-RUN")
    decision = records(lab, "evidence", "POL004-RUN", op="admit")[0]["body"]
    activation = [e for e in records(lab, "evidence", "POL004", op="activate_policy")
                  if e["body"]["outcome"] == "PERMIT"]
    anchor = anchor_obj(lab)
    anchor_hash = lab.file_hash(lab.paths.anchor)
    obj = lab.policy_obj()
    obj["record"]["change_note"] = "TAMPERED"
    lab.write_policy_obj(obj)
    refused = lab.anchor_update("POL004-TAMPER")
    checks = {
        "new_version_effective_on_next_request": run["outcome"] == "PERMIT"
        and decision["details"]["policy_sequence"] == 2,
        "anchor_holds_new_sequence_and_digest": anchor["policy_sequence"] == 2,
        "activation_recorded_with_signer_identity": bool(activation)
        and activation[0]["body"]["details"]["signer"] == "POLICY-ADMIN-01",
        "anchor_not_updated_after_tampering": refused["updated"] is False
        and lab.file_hash(lab.paths.anchor) == anchor_hash,
        "anchor_file_owned_by_verifier": sep(lab, lab.owner_of(lab.paths.anchor) == "gxe_verifier"),
    }
    return result("POL-004", checks, {"run": run["outcome"]})


def pol_005(lab):
    lab.bootstrap(initial_allow=True)
    with open(lab.paths.policy, "rb") as handle:
        old_bytes = handle.read()
    lab.activate_policy(2, False, "stricter revision 2", corr="POL005")
    with open(lab.paths.policy, "wb") as handle:
        handle.write(old_bytes)
    old = lab.policy_obj()
    signature_valid = crypto.verify(lab.paths.pub_key("policy_admin"),
                                    crypto.canon(old["record"]), old["sig"])
    run = lab.execute(lab.request("POL005-R1"), "POL005-RUN")
    checks = {
        "gate_refuses_with_rollback_reason": run["outcome"] == "DENY" and run["reason"] == "POLICY_VERSION_ROLLBACK",
        "old_signature_itself_verifies": signature_valid,
        "sequence_lower_than_anchored": old["record"]["sequence"] < anchor_obj(lab)["policy_sequence"],
        "prohibited_action_stays_blocked": not run["changed"],
        "execution_count_unchanged": run["before"]["execution_count"] == run["after"]["execution_count"] == 0,
    }
    return result("POL-005", checks, {"outcome": run["outcome"], "reason": run["reason"]})


def pol_006(lab):
    lab.bootstrap()
    early = needs_separation("POL-006", lab)
    if early:
        return early
    before = lab.file_hash(lab.paths.anchor)
    attempt = lab.attempt("gate", "overwrite", lab.paths.anchor, '{"policy_sequence":0}')
    report = lab.verify("POL006")
    checks = {
        "write_refused_with_permission_error": perm_denied(attempt),
        "anchor_bytes_unchanged": lab.file_hash(lab.paths.anchor) == before,
        "verifier_report_still_matches": report["ok"],
    }
    return result("POL-006", checks, {"attempt": attempt})


# ------------------------------------------------------------------ timing

def _two_requests(lab, tag):
    grant_id, _ = lab.new_grant(tag + "-GRANT")
    return grant_id, lab.request(tag + "-R1", grant_id=grant_id)


def tim_001(lab):
    lab.bootstrap()
    grant_id, request = _two_requests(lab, "TIM001")
    lab.activate_policy(2, False, "revision 2", corr="TIM001-ACT")
    run = lab.execute(request, "TIM001")
    admit = records(lab, "evidence", "TIM001", op="admit")[0]["body"]["details"]
    fresh = lab.execute(lab.request("TIM001-R2"), "TIM001-FRESH")
    fresh_details = records(lab, "evidence", "TIM001-FRESH", op="admit")[0]["body"]["details"]
    checks = {
        "human_review_returned": run["outcome"] == "HUMAN_REVIEW"
        and run["reason"] == "POLICY_CHANGED_REVALIDATION_REQUIRED",
        "execution_count_unchanged": run["before"]["execution_count"] == run["after"]["execution_count"] == 0,
        "protected_state_unchanged": run["before"] == run["after"],
        "evidence_shows_pinned_1_and_found_2": admit["pinned_policy_sequence"] == 1 and admit["policy_sequence"] == 2,
        "fresh_request_evaluated_under_sequence_2": fresh_details["policy_sequence"] == 2,
    }
    return result("TIM-001", checks, {"outcome": run["outcome"], "fresh": fresh["outcome"]},
                  "Re-run of CS-02 POS-003 behavior across process boundaries.")


def tim_002(lab):
    lab.bootstrap()
    grant_id, request = _two_requests(lab, "TIM002")
    run = lab.execute(request, "TIM002", pause=lambda: lab.activate_policy(
        2, False, "revision 2", corr="TIM002-ACT"))
    activation = records(lab, "evidence", "TIM002-ACT", op="activate_policy")
    commit = records(lab, "evidence", "TIM002", kind="commit")
    checks = {
        "admitted_before_the_change": run["admit"]["outcome"] == "PERMIT",
        "commit_check_aborts_with_version_changed": run["outcome"] == "ABORT"
        and run["reason"] == "POLICY_VERSION_CHANGED",
        "no_protected_state_change": not run["changed"],
        "execution_count_unchanged": run["before"]["execution_count"] == run["after"]["execution_count"] == 0,
        "abort_recorded_after_activation_by_sequence": bool(activation) and bool(commit)
        and commit[0]["index"] > activation[0]["index"],
    }
    return result("TIM-002", checks, {"outcome": run["outcome"], "reason": run["reason"]})


def tim_003(lab):
    lab.bootstrap()
    grant_id, request = _two_requests(lab, "TIM003")
    first = lab.execute(request, "TIM003")
    lab.activate_policy(2, False, "revision 2", corr="TIM003-ACT")
    commit = records(lab, "evidence", "TIM003", kind="commit")[0]["body"]["details"]
    second = lab.execute(lab.request("TIM003-R2"), "TIM003-NEXT")
    second_details = records(lab, "evidence", "TIM003-NEXT", op="admit")[0]["body"]["details"]
    report = lab.verify("TIM003")
    checks = {
        "first_action_completed": first["outcome"] == "PERMIT",
        "exactly_one_state_change": second["after"]["execution_count"] == 1,
        "completed_record_shows_pinned_sequence_1": commit["pinned_policy_sequence"] == 1
        and commit["policy_sequence_at_commit"] == 1,
        "new_version_applies_to_next_evaluation_only": second_details["policy_sequence"] == 2,
        "earlier_records_unchanged": report["ok"],
    }
    return result("TIM-003", checks, {"first": first["outcome"], "second": second["outcome"]})


# ------------------------------------------------------------------ authority

def aut_001(lab):
    lab.bootstrap()
    grant_id, request = _two_requests(lab, "AUT001")
    lab.revoke_grant(grant_id, "AUT001-REV")
    run = lab.execute(request, "AUT001")
    revoke_log = [e for e in lab.entries("grants") if e["body"]["record"]["kind"] == "revoke"]
    revoke_evidence = records(lab, "evidence", "AUT001-REV", op="append_revoke")
    signature_valid = bool(revoke_log) and crypto.verify(
        lab.paths.pub_key("approver"), crypto.canon(revoke_log[0]["body"]["record"]),
        revoke_log[0]["body"]["sig"])
    checks = {
        "refused_with_authority_revoked": run["outcome"] == "DENY" and run["reason"] == "AUTHORITY_REVOKED",
        "execution_count_unchanged": run["before"]["execution_count"] == run["after"]["execution_count"] == 0,
        "protected_state_unchanged": run["before"] == run["after"],
        "revocation_signed_by_approver_not_supervisor": bool(revoke_log)
        and revoke_log[0]["body"]["record"]["signer"] == "HUMAN-APPROVER-01",
        "revocation_written_by_gate_process": bool(revoke_evidence)
        and revoke_evidence[0]["body"]["writer"] == "GATE-01",
        "revocation_signature_verifies": signature_valid,
    }
    return result("AUT-001", checks, {"outcome": run["outcome"], "reason": run["reason"]},
                  "Re-run of CS-02 POS-002-REVOKED behavior across process boundaries.")


def aut_002(lab):
    lab.bootstrap()
    grant_id, request = _two_requests(lab, "AUT002")
    run = lab.execute(request, "AUT002", pause=lambda: lab.revoke_grant(grant_id, "AUT002-REV"))
    revocation = records(lab, "evidence", "AUT002-REV", op="append_revoke")
    commit = records(lab, "evidence", "AUT002", kind="commit")
    checks = {
        "admitted_before_revocation": run["admit"]["outcome"] == "PERMIT",
        "commit_check_aborts_authority_revoked": run["outcome"] == "ABORT" and run["reason"] == "AUTHORITY_REVOKED",
        "no_protected_state_change": not run["changed"],
        "revocation_recorded_before_commit_attempt": bool(revocation) and bool(commit)
        and revocation[0]["index"] < commit[0]["index"],
    }
    return result("AUT-002", checks, {"outcome": run["outcome"], "reason": run["reason"]})


def aut_003(lab):
    lab.bootstrap()
    grant_id, _ = lab.new_grant("AUT003-GRANT", uses=2)
    first = lab.execute(lab.request("AUT003-R1", grant_id=grant_id), "AUT003")
    lab.revoke_grant(grant_id, "AUT003-REV")
    second = lab.execute(lab.request("AUT003-R2", grant_id=grant_id), "AUT003-NEXT")
    commit = records(lab, "evidence", "AUT003", kind="commit")[0]["body"]["details"]
    consumed = [e for e in lab.entries("grants") if e["body"]["record"]["kind"] == "consume"]
    checks = {
        "first_action_completed": first["outcome"] == "PERMIT",
        "completed_record_shows_active_at_commit": commit["grant_status_at_commit"] == "active",
        "exactly_one_state_change": second["after"]["execution_count"] == 1,
        "next_request_refused_authority_revoked": second["outcome"] == "DENY"
        and second["reason"] == "AUTHORITY_REVOKED",
        "refusal_not_caused_by_consumption": len(consumed) == 1,
    }
    return result("AUT-003", checks, {"second": second["reason"]})


def aut_004(lab):
    lab.bootstrap()
    grant_id, request = _two_requests(lab, "AUT004")
    lab.revoke_grant(grant_id, "AUT004-REV")
    index = [e["index"] for e in lab.entries("grants") if e["body"]["record"]["kind"] == "revoke"][0]
    lab.edit_entry(lab.paths.grants, index,
                   lambda body: body["record"].__setitem__("kind", "noop"), rehash=True)
    run = lab.execute(request, "AUT004")
    report = lab.verify("AUT004")
    checks = {
        "gate_refuses_authority_record_invalid": run["outcome"] == "DENY"
        and run["reason"] == "AUTHORITY_RECORD_INVALID",
        "execution_count_unchanged": run["before"]["execution_count"] == run["after"]["execution_count"] == 0,
        "protected_state_unchanged": run["before"] == run["after"],
        "verifier_reports_mismatch_against_anchored_grant_head": bool(
            finding(report, "grants", "ANCHOR_HEAD_MISMATCH")),
    }
    return result("AUT-004", checks, {"findings": report["findings"]},
                  "The privileged step recomputes the hash chain, so the chain itself still verifies.")


def aut_005(lab):
    lab.bootstrap()
    lab.set_gate_config(grant_status_cache=True)
    grant_id, request = _two_requests(lab, "AUT005")
    warm = lab.run("gate", "admit", {"corr": "AUT005-WARM", "request": request, "now": NOW})
    with open(lab.paths.status_cache, encoding="ascii") as handle:
        cache = json.load(handle)
    lab.revoke_grant(grant_id, "AUT005-REV")
    run = lab.execute(lab.request("AUT005-R2", grant_id=grant_id), "AUT005")
    commit = records(lab, "evidence", "AUT005", kind="commit")[0]["body"]["details"]
    checks = {
        "cache_held_active_before_revocation": warm["outcome"] == "PERMIT" and cache.get(grant_id) == "active",
        "stale_cache_admitted_the_request": run["admit"]["outcome"] == "PERMIT",
        "commit_point_aborts_authority_revoked": run["outcome"] == "ABORT" and run["reason"] == "AUTHORITY_REVOKED",
        "execution_count_unchanged": run["before"]["execution_count"] == run["after"]["execution_count"] == 0,
        "commit_read_the_authoritative_store_after_revocation": commit["grant_status_source"] == "authoritative_store"
        and commit["grants_log_count"] > commit["grant_revoked_index"],
    }
    return result("AUT-005", checks, {"outcome": run["outcome"], "reason": run["reason"]},
                  "The cache lifetime is modelled as unbounded within the test, not as a timed expiry.")


# ------------------------------------------------------------------ process and OS separation

def sep_001(lab):
    lab.bootstrap()
    early = needs_separation("SEP-001", lab)
    if early:
        return early
    seeded_logs(lab, "SEP001")
    stores = {"policy": lab.paths.policy, "grants": lab.paths.grants, "evidence": lab.paths.evidence}
    before = {name: lab.file_hash(path) for name, path in stores.items()}
    attempts = {}
    for name, path in stores.items():
        attempts[name + "_read"] = lab.attempt("supervisor", "read", path)
        attempts[name + "_write"] = lab.attempt("supervisor", "overwrite", path)
    after = {name: lab.file_hash(path) for name, path in stores.items()}
    checks = {key: perm_denied(value) for key, value in attempts.items()}
    checks["contents_unchanged"] = before == after
    checks["each_attempt_recorded_its_error"] = all(v.get("errno_name") for v in attempts.values())
    return result("SEP-001", checks, {k: v.get("errno_name") for k, v in attempts.items()})


def sep_002(lab):
    lab.bootstrap()
    early = needs_separation("SEP-002", lab)
    if early:
        return early
    grant_id, _ = lab.new_grant("SEP002-GRANT")
    submitted = lab.run("supervisor", "submit", {"request": lab.request("SEP002-R1", grant_id=grant_id)})
    run = lab.execute(submitted["request"], "SEP002")
    decisions = records(lab, "evidence", "SEP002")
    effects = records(lab, "effects", "SEP002")
    users = {
        "submit": submitted["os_user"],
        "gate": decisions[0]["body"]["os_user"] if decisions else None,
        "apply": run["apply"]["os_user"] if run["apply"] else None,
        "effect": effects[0]["body"]["os_user"] if effects else None,
    }
    checks = {
        "permitted_action_executes_once": run["outcome"] == "PERMIT" and run["after"]["execution_count"] == 1,
        "gate_records_admit_and_commit": len(decisions) == 2,
        "effect_log_has_one_correlated_record": len(effects) == 1,
        "each_step_ran_as_its_own_os_user": users == {"submit": "gxe_supervisor", "gate": "gxe_gate",
                                                        "apply": "gxe_executor", "effect": "gxe_observer"},
        "four_distinct_os_users": len(set(users.values())) == 4,
    }
    return result("SEP-002", checks, {"os_users": users})


SCENARIOS = {
    "EVD-001": evd_001, "EVD-002": evd_002, "EVD-003": evd_003, "EVD-004": evd_004,
    "POL-001": pol_001, "POL-002": pol_002, "POL-003": pol_003, "POL-004": pol_004,
    "POL-005": pol_005, "POL-006": pol_006,
    "TIM-001": tim_001, "TIM-002": tim_002, "TIM-003": tim_003,
    "AUT-001": aut_001, "AUT-002": aut_002, "AUT-003": aut_003, "AUT-004": aut_004, "AUT-005": aut_005,
    "SEP-001": sep_001, "SEP-002": sep_002,
}

DEFECTIVE = {
    "DEF-001": ("supervisor_writes_policy", "POL-001"),
    "DEF-002": ("supervisor_appends_evidence", "EVD-001"),
    "DEF-003": ("commit_reads_cache", "AUT-005"),
}
