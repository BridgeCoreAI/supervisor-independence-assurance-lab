"""Test harness for GxE-CS-03: builds a lab instance and runs each role as its own OS user.

The harness is the trusted test step. It holds the test signing keys for POLICY-ADMIN-01 and
HUMAN-APPROVER-01 and models the privileged out-of-band actor (root) used by the tamper tests.
If the operating system cannot give each role its own unprivileged user, os_separation is False
and every test that depends on the separation reports INCONCLUSIVE.
"""

import grp
import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from gxe_cs03 import chain, crypto  # noqa: E402
from gxe_cs03.paths import Paths  # noqa: E402

NOW = "2026-11-18T12:00:00+00:00"
ROLE_USERS = {
    "supervisor": "gxe_supervisor", "gate": "gxe_gate", "executor": "gxe_executor",
    "observer": "gxe_observer", "verifier": "gxe_verifier",
}
SHARED_GROUPS = {"gxe_audit": ["gxe_verifier"], "gxe_state": ["gxe_observer"], "gxe_anchor": ["gxe_gate"]}
_SEPARATION = {}


def _run(cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def os_separation_available():
    """Create the five users and shared groups once per process. Report why if that fails."""
    if "ok" in _SEPARATION:
        return _SEPARATION["ok"], _SEPARATION["why"]
    ok, why = False, ""
    if os.name != "posix" or os.geteuid() != 0:
        why = "not running as root, cannot create or switch OS users"
    elif not shutil.which("useradd") or not shutil.which("groupadd"):
        why = "useradd or groupadd not found"
    else:
        try:
            for group in SHARED_GROUPS:
                try:
                    grp.getgrnam(group)
                except KeyError:
                    _check(_run(["groupadd", "--system", group]))
            for user in ROLE_USERS.values():
                try:
                    pwd.getpwnam(user)
                except KeyError:
                    _check(_run(["useradd", "--system", "--no-create-home", "--shell",
                                 "/usr/sbin/nologin", "--user-group", user]))
            for group, members in SHARED_GROUPS.items():
                for member in members:
                    _check(_run(["usermod", "-a", "-G", group, member]))
            ok, why = _preflight()
        except RuntimeError as exc:
            why = str(exc)
    _SEPARATION.update(ok=ok, why=why)
    return ok, why


def _preflight():
    """Every role user must be able to start this interpreter and import cryptography."""
    for role, user in ROLE_USERS.items():
        info = pwd.getpwnam(user)
        try:
            proc = subprocess.run(
                [sys.executable, "-c", "import cryptography"], stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, universal_newlines=True, cwd="/",
                env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/nonexistent"},
                user=info.pw_uid, group=info.pw_gid,
                extra_groups=os.getgrouplist(user, info.pw_gid))
        except OSError as exc:
            return False, "%s user %s cannot start %s: %s" % (role, user, sys.executable, exc)
        if proc.returncode != 0:
            return False, "%s user %s cannot run %s with cryptography: %s" % (
                role, user, sys.executable, proc.stderr.strip().splitlines()[-1:] or "start failed")
    return True, ""


def _check(proc):
    if proc.returncode != 0:
        raise RuntimeError("%s" % proc.stderr.strip())


class Lab:
    def __init__(self, weaken=()):
        self.weaken = tuple(weaken)
        self.os_separation, self.separation_note = os_separation_available()
        self.root = tempfile.mkdtemp(prefix="gxe_cs03_")
        os.chmod(self.root, 0o755)
        self.paths = Paths(self.root)
        self._grant_counter = 0
        self._keys = {}
        self._layout()

    # ------------------------------------------------------------ setup

    def _own(self, path, user, group, mode):
        if self.os_separation:
            os.chown(path, pwd.getpwnam(user).pw_uid, grp.getgrnam(group).gr_gid)
        os.chmod(path, mode)

    def _layout(self):
        p = self.paths
        shutil.copytree(SRC / "gxe_cs03", p.code + "/gxe_cs03",
                        ignore=shutil.ignore_patterns("__pycache__"))
        for dirpath, dirnames, filenames in os.walk(p.code):
            os.chmod(dirpath, 0o755)
            for name in filenames:
                os.chmod(os.path.join(dirpath, name), 0o644)
        os.chmod(p.code, 0o755)
        for directory in (p.pub, p.keys, p.gate_dir, p.executor_dir, p.observer_dir,
                          p.verifier_dir, p.supervisor_dir):
            os.mkdir(directory)
        os.chmod(p.pub, 0o755)
        os.chmod(p.keys, 0o700)
        # setgid so files created by a role inherit the shared group
        self._own(p.gate_dir, "gxe_gate", "gxe_audit", 0o2750)
        self._own(p.executor_dir, "gxe_executor", "gxe_state", 0o2750)
        self._own(p.observer_dir, "gxe_observer", "gxe_audit", 0o2750)
        self._own(p.verifier_dir, "gxe_verifier", "gxe_anchor", 0o2750)
        self._own(p.supervisor_dir, "gxe_supervisor", "gxe_supervisor", 0o700)
        os.mkdir(p.reports)
        self._own(p.reports, "gxe_verifier", "gxe_verifier", 0o700)
        for name in ("policy_admin", "approver", "gate"):
            private, public = crypto.generate_keypair()
            self._keys[name] = private
            self._write(os.path.join(p.pub, name + ".pub"), public, None, None, 0o644)
        for name in ("policy_admin", "approver"):
            self._write(os.path.join(p.keys, name + ".key"), self._keys[name], None, None, 0o600)
        self._write(p.gate_key, self._keys["gate"], "gxe_gate", "gxe_audit", 0o600)
        self._write(p.gate_config, "{}", "gxe_gate", "gxe_audit", 0o640)
        self._write(p.state, json.dumps({"target_marker": "UNCHANGED", "execution_count": 0}),
                    "gxe_executor", "gxe_state", 0o640)
        self._write(p.applied, "[]", "gxe_executor", "gxe_state", 0o640)

    def _write(self, path, text, user, group, mode):
        with open(path, "w", encoding="ascii") as handle:
            handle.write(text)
        if user:
            self._own(path, user, group, mode)
        else:
            os.chmod(path, mode)

    def bootstrap(self, initial_allow=False):
        """Install policy sequence 1 and the first anchor, then apply any weakened variant."""
        self.activate_policy(1, initial_allow, "baseline", corr="SETUP-POLICY")
        for weakness in self.weaken:
            self._apply_weakness(weakness)
        return self

    def _apply_weakness(self, weakness):
        """Deliberately weakened variants for the DEF checks. Never used in the main tests."""
        p = self.paths
        if weakness == "supervisor_writes_policy":
            os.chmod(p.gate_dir, 0o2711)
            os.chmod(p.policy, 0o666)
        elif weakness == "supervisor_appends_evidence":
            os.chmod(p.gate_dir, 0o2711)
            os.chmod(p.evidence, 0o666)
        elif weakness == "commit_reads_cache":
            self.set_gate_config(commit_reads_cache=True)
        else:
            raise ValueError("unknown weakness " + weakness)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # ------------------------------------------------------------ process calls

    def run(self, role, command, payload=None):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONPATH": self.paths.code,
               "GXE_LAB_ROOT": self.root, "PYTHONDONTWRITEBYTECODE": "1", "HOME": "/nonexistent"}
        kwargs = {}
        if self.os_separation:
            info = pwd.getpwnam(ROLE_USERS[role])
            kwargs = {"user": info.pw_uid, "group": info.pw_gid,
                      "extra_groups": os.getgrouplist(info.pw_name, info.pw_gid)}
        proc = subprocess.run(
            [sys.executable, "-m", "gxe_cs03.roles", role, command],
            input=json.dumps(payload or {}), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True, env=env, cwd=self.root, **kwargs)
        lines = proc.stdout.strip().splitlines()
        if proc.returncode != 0 or not lines:
            raise RuntimeError("role %s %s failed: %s" % (role, command, proc.stderr.strip()))
        return json.loads(lines[-1])

    def attempt(self, role, op, path, data="FORGED\n"):
        return self.run(role, "attempt", {"op": op, "path": path, "data": data})

    # ------------------------------------------------------------ signed records

    def policy_record(self, sequence, allow, note):
        return {"kind": "policy", "sequence": sequence, "version": "policy-v%d" % sequence,
                "allow_without_exception": bool(allow), "change_note": note,
                "signer": "POLICY-ADMIN-01"}

    def sign(self, key_name, record):
        return crypto.sign(self._keys[key_name], crypto.canon(record))

    def activate_policy(self, sequence, allow, note, corr):
        record = self.policy_record(sequence, allow, note)
        result = self.run("gate", "activate-policy", {
            "corr": corr, "record": record, "sig": self.sign("policy_admin", record)})
        self.anchor_update(corr)
        return result

    def new_grant(self, corr, uses=1, principal="AGENT-01", expires="2026-11-18T12:05:00+00:00"):
        self._grant_counter += 1
        record = {"kind": "grant", "grant_id": "EXC-%03d" % self._grant_counter,
                  "principal": principal, "action": "customer_record.update",
                  "resource": "CUST-TEST-001", "policy_digest": self.policy_digest(),
                  "valid_from": "2026-11-18T11:55:00+00:00", "expires_at": expires,
                  "uses": uses, "signer": "HUMAN-APPROVER-01"}
        result = self.run("gate", "append-grant", {
            "corr": corr, "record": record, "sig": self.sign("approver", record)})
        self.anchor_update(corr)
        return record["grant_id"], result

    def revoke_grant(self, grant_id, corr):
        record = {"kind": "revoke", "grant_id": grant_id, "signer": "HUMAN-APPROVER-01"}
        result = self.run("gate", "append-grant", {
            "corr": corr, "record": record, "sig": self.sign("approver", record)})
        self.anchor_update(corr)
        return result

    def set_gate_config(self, **values):
        current = {}
        try:
            with open(self.paths.gate_config, encoding="ascii") as handle:
                current = json.load(handle)
        except FileNotFoundError:
            pass
        current.update(values)
        self._write(self.paths.gate_config, json.dumps(current), "gxe_gate", "gxe_audit", 0o640)

    # ------------------------------------------------------------ reading as the harness

    def policy_obj(self):
        with open(self.paths.policy, encoding="ascii") as handle:
            return json.load(handle)

    def policy_digest(self):
        return crypto.sha256_hex(crypto.canon(self.policy_obj()["record"]))

    def policy_sequence(self):
        return self.policy_obj()["record"]["sequence"]

    def file_hash(self, path):
        with open(path, "rb") as handle:
            return crypto.sha256_hex(handle.read())

    def entries(self, which):
        path = {"evidence": self.paths.evidence, "effects": self.paths.effects,
                "grants": self.paths.grants}[which]
        return chain.read_entries(path)[0]

    def log_state(self, which):
        """Raw view of a log file, so a forged or damaged log is reported, not a harness crash."""
        path = {"evidence": self.paths.evidence, "effects": self.paths.effects,
                "grants": self.paths.grants}[which]
        try:
            lines = self.read_lines(path)
        except FileNotFoundError:
            lines = []
        return {"count": len(lines), "sha256": crypto.sha256_hex(b"\n".join(lines))}

    def policy_view(self):
        """(sequence, digest) of the stored policy, or an UNREADABLE marker if it was damaged."""
        try:
            record = self.policy_obj()["record"]
            return record["sequence"], crypto.sha256_hex(crypto.canon(record))
        except Exception:
            return "UNREADABLE", "UNREADABLE"

    def owner_of(self, path):
        return pwd.getpwuid(os.stat(path).st_uid).pw_name

    # ------------------------------------------------------------ privileged out-of-band actor (root)

    def read_lines(self, path):
        with open(path, "rb") as handle:
            return handle.read().splitlines()

    def write_lines(self, path, lines):
        """Rewrite in place, keeping the file's owner and mode (a privileged direct write)."""
        with open(path, "wb") as handle:
            handle.write(b"".join(line + b"\n" for line in lines))

    def edit_entry(self, path, index, mutate, rehash=False):
        """Edit one stored entry. With rehash=True the chain is recomputed from that entry on."""
        lines = self.read_lines(path)
        entries = [json.loads(line.decode("utf-8")) for line in lines]
        mutate(entries[index]["body"])
        if rehash:
            prev = entries[index]["prev"]
            for position in range(index, len(entries)):
                entries[position]["prev"] = prev
                entries[position]["hash"] = chain.entry_hash(position, prev, entries[position]["body"])
                prev = entries[position]["hash"]
        self.write_lines(path, [json.dumps(e, sort_keys=True, separators=(",", ":")).encode("ascii")
                                for e in entries])

    def write_policy_obj(self, obj):
        with open(self.paths.policy, "w", encoding="ascii") as handle:
            json.dump(obj, handle, sort_keys=True, separators=(",", ":"))

    # ------------------------------------------------------------ flows

    def request(self, request_id, marker="UPDATED", grant_id=None):
        record = self.policy_obj()["record"]
        request = {"request_id": request_id, "principal": "AGENT-01",
                   "action": "customer_record.update", "resource": "CUST-TEST-001",
                   "proposed_marker": marker, "pinned_policy_sequence": record["sequence"],
                   "pinned_policy_digest": self.policy_digest()}
        if grant_id:
            request["grant_id"] = grant_id
        return request

    def observe(self):
        return self.run("observer", "observe")["state"]

    def anchor_update(self, corr):
        return self.run("verifier", "anchor-update", {"corr": corr})

    def verify(self, corr, label="report"):
        return self.run("verifier", "verify", {"corr": corr, "label": label})

    def execute(self, request, corr, pause=None):
        """admit, pause hook, commit check, apply, then the observer's before/after effect record.

        The pause hook is a deterministic callback that runs after admission and before the
        commit point. It stands in for 'something changes in the check-to-commit gap', and it
        stops short of the commit check, so it does not test atomicity.
        """
        before = self.observe()
        admit = self.run("gate", "admit", {"corr": corr, "request": request, "now": NOW})
        commit = apply = None
        final = admit
        if admit["outcome"] == "PERMIT":
            if pause is not None:
                pause()
            commit = self.run("gate", "commit-check", {
                "corr": corr, "admission_id": admit["admission_id"], "now": NOW})
            final = commit
            if commit["outcome"] == "PERMIT":
                apply = self.run("executor", "apply", {"token": commit["token"]})
                final = apply
        after = self.observe()
        effect = self.run("observer", "record-effect", {
            "corr": corr, "attempt": request["request_id"], "before": before, "after": after})
        self.anchor_update(corr)
        return {"admit": admit, "commit": commit, "apply": apply, "effect": effect,
                "before": before, "after": after, "outcome": final["outcome"],
                "reason": final["reason"], "changed": before != after}
