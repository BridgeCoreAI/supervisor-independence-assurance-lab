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

- Tested commit: `430117927b8a7bd061b2587fe63f4b8df670da5b`
- GitHub Actions run: `46660858375`
- Run attempt: `1`
- Workflow: `GxE-CS-03 validation`
- Result: SUCCESS on 2026-12-01
- Python 3.10.22: 23 tests ran with none skipped. 20 of 20 specified tests PASS. DEF-001, DEF-002 and DEF-003 DETECTED. Evidence JSON SHA256 `8ff05ae72b0f1c9cf7611acf81cb6b03968c7edecced10750fdd5eed918317c4`. Evidence artifact uploaded (ID `15494112235`, GitHub-reported zip digest `sha256:a83753baadbc9d4afaf6eef90c4be4654548aec277df15cce3cf1e2fc489ff71`).
- Python 3.12.16: 23 tests ran with none skipped. 20 of 20 specified tests PASS. DEF-001, DEF-002 and DEF-003 DETECTED. Evidence JSON SHA256 `7fe977cb5f0cf7ecce663b95e160ff6029a515ada73e1fe73695fe440233f6b5`. Evidence artifact uploaded (ID `15493679387`, GitHub-reported zip digest `sha256:34c703ca5018b03e22dbb53b302c85300a194e1bc6309cffa84ea8bc4bd7ea23`).

[Inspect the recorded validation run](https://github.com/BridgeCoreAI/supervisor-independence-assurance-lab/actions/runs/46660858375)

Each evidence record states the Python version, the commit, the run ID and attempt, and whether operating-system separation was available. The workflow also prints each record and its SHA256 to the job log. The evidence files were rebuilt from the log text, and each rebuilt file matches the SHA256 printed by the workflow. The uploaded artifacts are associated with this workflow and tested commit. The workflow retains them until 2026-12-31. Uploaded workflow artifacts are not permanent public evidence hosting.

All five operating-system users were created on the GitHub runner, and no separation test was INCONCLUSIVE. This is recorded for this runner image and these two runs only.

Earlier runs on this branch (run `46657849351`, commit `1c7b144`, and run `46660525427`, commit `3dcd0fb`) also passed 20 of 20 on both Python versions. They are not the recorded evidence: their evidence records did not carry the run ID, which the workflow dropped when it started the evidence script as root.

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

Queued or retried work after a denial. The tests show that a denied or aborted request leaves the protected state and the execution count unchanged. They do not show that nothing is waiting to run. The lab has no queue, outbox or retry path, so a denied request is not stored anywhere for later delivery. The signed commit token carries no expiry, and the executor does not re-check the policy or the grant when it applies the token. This series does not test either point.

Distributed components, external tools and compromised interfaces remain open challenges from CS-02.

**Governance is not what is defined. It is what is enforced at execution.**

Grace Adjeli | BridgeCore AI
