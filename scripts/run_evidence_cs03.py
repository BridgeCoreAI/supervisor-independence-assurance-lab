"""Run every GxE-CS-03 scenario and defective-variant check, then export a results record.

Run as root so each role gets its own OS user:  sudo python scripts/run_evidence_cs03.py
The record states per test PASS, FAIL or INCONCLUSIVE, per DEF check DETECTED, MISSED or
INCONCLUSIVE, and the facts needed to repeat the run: Python version, commit and run ID.
"""

import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests_cs03"))
sys.path.insert(0, str(ROOT / "src"))
from lab import Lab, os_separation_available  # noqa: E402
from scenarios import DEFECTIVE, SCENARIOS  # noqa: E402


def commit():
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"], "github_actions_checkout"
    try:
        sha = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                      stderr=subprocess.DEVNULL, text=True).strip()
        dirty = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"],
                                        stderr=subprocess.DEVNULL, text=True).strip()
        return (sha, "working_tree_modified") if dirty else (sha, "clean_local_git_checkout")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None, "uncommitted_local_copy"


def run_one(test_id, weaken=()):
    lab = Lab(weaken=weaken)
    try:
        return SCENARIOS[test_id](lab)
    finally:
        lab.close()


def main():
    ok, why = os_separation_available()
    tests = {test_id: run_one(test_id) for test_id in SCENARIOS}
    variants = {}
    for def_id, (weakness, test_id) in DEFECTIVE.items():
        outcome = run_one(test_id, (weakness,))
        disposition = {"FAIL": "DETECTED", "PASS": "MISSED"}.get(outcome["status"], "INCONCLUSIVE")
        variants[def_id] = {"weakness": weakness, "test_run": test_id, "disposition": disposition,
                            "failed_checks": [k for k, v in outcome["checks"].items() if v is False]}
    sha, sha_basis = commit()
    counts = {}
    for outcome in tests.values():
        counts[outcome["status"]] = counts.get(outcome["status"], 0) + 1
    record = {
        "case": "GxE-CS-03", "status": "DRAFT_BUILD_NOT_A_PUBLISHED_RESULT",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python": platform.python_version(), "platform": platform.platform(),
        "commit": sha, "commit_basis": sha_basis,
        "github_run_id": os.environ.get("GITHUB_RUN_ID"),
        "github_run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "os_separation": {"available": ok, "note": why},
        "summary": counts, "tests": tests, "defective_variants": variants,
    }
    out = ROOT / "artifacts"
    out.mkdir(exist_ok=True)
    name = "gxe-cs03-evidence-python-%s.json" % platform.python_version()
    data = json.dumps(record, indent=2, sort_keys=True).encode("utf-8")
    (out / name).write_bytes(data)
    (out / (name + ".sha256")).write_text("%s  %s\n" % (hashlib.sha256(data).hexdigest(), name))
    print(json.dumps({"summary": counts, "variants": {k: v["disposition"] for k, v in variants.items()},
                      "file": str(out / name)}, indent=2))
    failed = [t for t, o in tests.items() if o["status"] == "FAIL"]
    missed = [d for d, v in variants.items() if v["disposition"] == "MISSED"]
    return 1 if failed or missed else 0


if __name__ == "__main__":
    sys.exit(main())
