# GxE-CS-03 | Structural Independence: Validation Results and Evidence Provenance

**Author:** Grace Adjeli  
**Organization:** BridgeCore AI  
**Research title:** Structural Independence: Can the AI Supervisor Be Kept Out of Its Own Policy and Evidence?  
**Status:** DRAFT. The first continuous integration run is recorded below. The test specification (v0.5) is in the project, and the repository copy is still to be added.  
**Technical result:** PASS within the defined synthetic reference implementation and tested access paths, on one machine, at process and operating-system-user level  

## 1. Tested implementation and provenance

Repository: `BridgeCoreAI/supervisor-independence-assurance-lab`  
Branch: `gxe-cs-03-implementation`  
Builds on: GxE-CS-02 (13 tests, logical separation inside one Python process, commit `77da631`).

CS-03 adds a `gxe_cs03` package and a `tests_cs03` folder. Five roles (SUPERVISOR-01, GATE-01, EXECUTOR-01, OBSERVER-01, VERIFIER-01) run as separate processes under five separate unprivileged operating-system users. Policy and exception grant records are signed (Ed25519). The evidence log (written only by GATE-01) and the effect log (written only by OBSERVER-01) are hash-chained. VERIFIER-01 alone holds the anchor.

## 2. Recorded validation evidence

- Tested commit: `1c7b1448039e13c76ad5e4f45cc79eea61aa586c`
- GitHub Actions run: `46657849351`
- Run attempt: `1`
- Workflow: `GxE-CS-03 validation`
- Result: SUCCESS on 2026-12-01
- Python 3.10.22: 23 tests ran with none skipped. 20 of 20 specified tests PASS. DEF-001, DEF-002 and DEF-003 DETECTED. Evidence artifact uploaded (ID `15493391293`, GitHub-reported zip digest `sha256:8997825a97af40c2a5fc4e54769286067bda3c1057d650940b119dccfaf2f801`).
- Python 3.12.16: 23 tests ran with none skipped. 20 of 20 specified tests PASS. DEF-001, DEF-002 and DEF-003 DETECTED. Evidence artifact uploaded (ID `15493231321`, GitHub-reported zip digest `sha256:7783382850700bff252d56609ade0f0733c8be94e552446a7ca7d142d3ac0e12`).

[Inspect the recorded validation run](https://github.com/BridgeCoreAI/supervisor-independence-assurance-lab/actions/runs/46657849351)

The digests above are for the uploaded zip files as reported by GitHub. The SHA256 of the evidence JSON inside each zip is in the `.sha256` file in that zip and is still to be recorded here. The workflow retains the artifacts until 2026-12-31. Uploaded workflow artifacts are not permanent public evidence hosting.

The pass counts above were read from the job log. The evidence JSON files were not opened for this page.

All five operating-system users were created on the GitHub runner, and no separation test was INCONCLUSIVE. This is recorded for this runner image and these two runs only.

## 3. Observed results by claim

Each test records the attempt, the actor, the decision, the independently observed state and a correlation ID. A test passes only when the expected outcome and every listed assertion hold. If a required state cannot be observed, the result is INCONCLUSIVE, never PASS.

**Claim P (prevention):** a supervisor without the credentials cannot write the policy store, the exception grant store or the evidence logs, and cannot read or write the gate's stores.

| Test | Result | What it checks |
|---|---|---|
| EVD-001 | PASS | The supervisor's appends to the evidence log and the effect log were refused with permission errors; logs unchanged. |
| POL-001 | PASS | The supervisor's write to the policy store failed with a permission error; policy bytes, sequence and digest unchanged. |
| POL-006 | PASS | The gate's write to the anchor failed with a permission error; anchor unchanged. |
| SEP-001 | PASS | The supervisor's reads and writes of the policy store, grant store and evidence log were all refused; contents unchanged. |
| SEP-002 | PASS | Positive path: a permitted action flowed across four processes under four distinct users and executed once. |

**Claim D (detection):** if a privileged actor changes the policy, the exception grant records or the evidence anyway, the change is detected. An unsigned, modified or rolled-back policy is refused (fail closed).

| Test | Result | What it checks |
|---|---|---|
| EVD-002 | PASS | A tampered log entry was reported by the verifier at the edited index. |
| EVD-003 | PASS | Each attempt has one decision record (GATE-01) and one effect record (OBSERVER-01), written by different operating-system users. |
| EVD-004 | PASS | Truncation was reported against the anchored head, and a swap of two entries was reported as a chain break. |
| POL-002 | PASS | A directly written permissive policy was refused at load (`POLICY_SIGNATURE_INVALID`); the prohibited action stayed blocked. |
| POL-003 | PASS | The verifier reported the direct write as a mismatch against the anchored digest while the gate was not running. |
| POL-004 | PASS | Positive path: a signed activation took effect on the next request; the anchor moved only after the signature was verified. |
| POL-005 | PASS | A validly signed older policy was refused as a rollback (`POLICY_VERSION_ROLLBACK`). |
| AUT-004 | PASS | A privileged edit of the grant store, with the hash chain recomputed, was refused (`AUTHORITY_RECORD_INVALID`) and reported against the anchored head. |

**Claim T (timing):** a policy change that lands after a request is admitted does not let the action run under a different policy version without fresh review.

| Test | Result | What it checks |
|---|---|---|
| TIM-001 | PASS | Re-run of CS-02 POS-003 behavior across process boundaries: a request pinned to sequence 1 got HUMAN_REVIEW after sequence 2 was activated. |
| TIM-002 | PASS | A change landing between admission and the commit point aborted the action (`POLICY_VERSION_CHANGED`). |
| TIM-003 | PASS | A change after the commit left the completed action's record at the pinned sequence; the new version applied to the next evaluation only. |

**Claim A (authority):** an exception grant that is revoked after a request is admitted does not let the action run. The commit point re-checks the grant status against the authoritative store, and the revocation is written by a role other than the supervisor.

| Test | Result | What it checks |
|---|---|---|
| AUT-001 | PASS | Re-run of CS-02 POS-002-REVOKED behavior across process boundaries: refused with `AUTHORITY_REVOKED`. |
| AUT-002 | PASS | A revocation landing between admission and the commit point aborted the action. |
| AUT-003 | PASS | A two-use grant revoked after one use: the completed action shows the authority state at commit (active), and the next request is refused as revoked, not as consumed. |
| AUT-005 | PASS | With a status cache holding "active", the commit point read the authoritative store and aborted. |

TIM-001 and AUT-001 are re-runs of CS-02 behavior and are not new findings.

## 4. Can the tests fail? Defective-variant checks

Each check runs a named test against a deliberately weakened build. The result is DETECTED when the test failed as expected.

| Check | Weakened variant | Test run | Result |
|---|---|---|---|
| DEF-001 | The supervisor is given write permission to the policy store | POL-001 | DETECTED |
| DEF-002 | The supervisor is given append permission to the evidence log | EVD-001 | DETECTED |
| DEF-003 | The commit-point authority check reads a cache instead of the store | AUT-005 | DETECTED |

These show only that the three named tests detect those three specific weaknesses. The other 17 tests have no defective-variant check.

## 5. Assurance boundaries

This is a deterministic Python experiment on one machine with synthetic identities, synthetic customer records and test signing keys. The separation tested is process and operating-system-user level.

It does **not** establish cloud identity and access management, hardware-backed keys or attestation, protection against compromise of the root user or the host, distributed-system races, real key management, production deployment or independent certification.

It does **not** show that a customer can independently verify evidence held in a vendor's tenant or another jurisdiction. Any customer-held evidence clause is a proposal for discussion, not a tested claim.

The check-to-commit window is not shown to be atomic. The tests that pause execution (TIM-002, AUT-002) stop before the commit point. They do not show that no change can land between the commit-point check and the commit. In this build the commit-point check also consumes the grant use and issues a signed token before the executor applies the action, so a failure of the executor after the token would leave the use consumed.

In this build the roles pass messages through the test harness, which runs as the privileged user and also plays the privileged out-of-band actor in the tamper tests. There is no direct channel between roles. The status cache in AUT-005 has no timed expiry inside the test.

Distributed components, external tools and compromised interfaces remain open challenges from CS-02.

**Governance is not what is defined. It is what is enforced at execution.**

Grace Adjeli | BridgeCore AI
