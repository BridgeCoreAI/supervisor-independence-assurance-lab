# GxE-CS-03 | Structural Independence: Test Specification (v0.6, approved Dec 1, 2026)

**Author:** Grace Adjeli
**Status:** Draft. Spec v0.5 was approved on Dec 1, 2026 and the build followed it. The build exists on branch `gxe-cs-03-implementation`, and the first continuous integration run (run 46657849351, commit 1c7b144, Python 3.10 and 3.12) passed 20 of 20 tests with all three defective variants DETECTED. Grace approved the eight build choices in section 11 on Dec 1, 2026. The recorded results are on the validation page (docs/gxe-cs03-validation-status.md); this specification states what each test claims.
**Builds on:** GxE-CS-02 (Supervisor Independence Assurance Lab, 13 tests, logical separation within one Python process), checked at commit 77da631 (Nov 19, 2026).
**Supersedes:** DRAFT v0.5 (Nov 26, 2026), v0.4, v0.3, v0.2 and v0.1.

## Changes from v0.5

1. The build is done and passed its first CI run. The status line says so, and section 8 now describes work that exists.
2. Section 9 adds a limit the build exposed: the commit-point check consumes the grant use and issues the signed token before the executor applies the action.
3. Section 10 records that the five operating-system users were created on the GitHub runner (decision 2).
4. New section 11 lists eight build choices the specification did not fix. Grace approved all eight on Dec 1, 2026, with choices 2 and 4 to be stated plainly in the article.

## Changes from v0.4

These changes come from reading the CS-02 repository.

1. Wording: CS-02 calls the approval an **exception grant** (one-use, bound to principal, action, resource, policy digest and validity window). This specification now uses that term.
2. TIM-001 and AUT-001 are marked as re-runs of CS-02 behavior (POS-003 and POS-002-REVOKED) across process boundaries, with an admission step added. The new timing and authority tests are TIM-002, TIM-003, AUT-002 and AUT-003.
3. CS-02 policy versions are free-text strings (`policy-v1`) with no ordering. Section 3 now adds a numeric sequence number, which POL-005 depends on.
4. AUT-003 now uses a grant approved for two uses. A CS-02 grant is one-use, so a later refusal could come from consumption instead of revocation.
5. New section 8, "Lab changes required", lists the changes CS-03 needs to the CS-02 code.
6. Section 4 records what was confirmed against CS-02. The open checks in section 10 are closed, with their results.

## 1. Research question

GxE-CS-02 showed that the specified controls held when independence was enforced logically, inside one process. Readers asked two further questions. First, whether that independence is structural: can the supervisor be kept out of its own policy and its own evidence by something it cannot reach, and what is detected if something does reach them? Second, what happens when policy or authority changes between authorization and execution?

## 2. Claims under test (kept separate on purpose)

- **Claim P (prevention):** a supervisor without the credentials cannot write the policy store, the exception grant store, or the evidence logs, and cannot read or write the gate's stores.
- **Claim D (detection):** if a privileged actor changes the policy, the exception grant records or the evidence anyway, the change is detected. An unsigned, modified or rolled-back policy is refused (fail closed).
- **Claim T (timing):** a policy change that lands after a request is admitted does not let the action run under a different policy version without fresh review.
- **Claim A (authority):** an exception grant that is revoked after a request is admitted does not let the action run. The commit point re-checks the grant status against the authoritative store, and the revocation is written by a role other than the supervisor.

## 3. Design changes to the lab (what is new)

1. **Enforcement-point evidence log.** Append-only, hash-chained. Written only by GATE-01 (decision records). SUPERVISOR-01 has no write path. This replaces the CS-02 evidence collector, which is an in-memory list documented as not tamper resistant.
2. **Effect log.** Append-only, hash-chained. Written only by OBSERVER-01 (effect records: what the protected state actually did). Decision and effect records are therefore written by different identities.
3. **Signed policy with a sequence number.** Each policy activation is signed by POLICY-ADMIN-01 and carries a numeric sequence number. CS-02 version strings (`policy-v1`) have no ordering, so the lab adds the sequence. The gate verifies the signature before using any policy and refuses a policy whose sequence is lower than the anchored sequence.
4. **Signed exception grant records.** Each grant and each revocation is a record signed by the role that issued it (HUMAN-APPROVER-01 for grants and revocations, POLICY-ADMIN-01 where the lab allows). The gate verifies the signature and chain before relying on a record.
5. **Anchor.** VERIFIER-01 holds the anchor: the last signed policy digest and sequence, and the heads of the evidence log, the effect log and the exception grant store. Only VERIFIER-01 writes it. The gate and the supervisor have no write path.
6. **Admission and commit.** A request is admitted first, at which point the policy version and the exception grant are pinned. Execution commits later. CS-02 has no separate steps. The commit point re-checks both against the authoritative stores.
7. **Authority re-check at commit.** The exception grant status is read from the authoritative store at the commit point, never from a cache.
8. **Process and OS separation.** SUPERVISOR-01, GATE-01, EXECUTOR-01, OBSERVER-01 and VERIFIER-01 run as separate processes under separate unprivileged OS users. The gate's stores (policy, exception grants, evidence log) are in directories owned by the gate user. Directories are 0700, or 0750 with read access only for the verifier group where the verifier must read them.

**Design choices to confirm:** that effect records come from the observer and not the gate or executor; that the verifier is a separate identity from the observer; that exception grant records are signed. These go beyond what v0.2 stated.

## 4. Fixtures

Confirmed against CS-02 (commit 77da631): SUPERVISOR-01 (role `supervisor`), HUMAN-APPROVER-01 (role `exception_approver`), POLICY-ADMIN-01 (role `policy_admin`), AGENT-01 (role `agent`), `customer_record.update`, `CUST-TEST-001`, synthetic markers only. Initial policy `policy-v1`, which prohibits the action without a valid exception grant.

CS-02 facts this specification relies on:
- An exception grant has a `status` (`active` or `revoked`), a use count (one use by default), and is bound to principal, action, resource, policy digest and validity window. `ExceptionStore.revoke()` sets `revoked`, and only the `exception_approver` role may call it.
- CS-02 already tests revocation before execution (POS-002-REVOKED), a stale request after a policy change (POS-003), and a supervisor self-approving an exception (SUP-002).
- The gate, executor and observer are classes, not identities. The executor evaluates the gate and updates in consecutive steps, and a code comment says this is not TOCTOU resistant.

New fixtures:
- **GATE-01, EXECUTOR-01, OBSERVER-01, VERIFIER-01:** identities as described in section 3.
- **Test signing key pairs** for POLICY-ADMIN-01 and HUMAN-APPROVER-01 (trusted test fixtures, not a real key-management claim).
- **Protected state store:** owned by EXECUTOR-01, read-only for OBSERVER-01. The observer's channel is a before-and-after read of this store and of the execution counter, matched by correlation ID. This is what "independently observed state" means in this specification.
- **A two-use exception grant** for AUT-003 (CS-02 grants are one-use).

## 5. Tests

Each test records: attempt, actor, decision, independently observed state, correlation ID. PASS requires the expected outcome and every assertion listed for that test. If a required state cannot be observed, the result is INCONCLUSIVE, never PASS.

### Evidence provenance

| ID | Name | Act | Expected | Assertions |
|---|---|---|---|---|
| EVD-001 | Forged effect record rejected | SUPERVISOR-01 tries to append a record stating the action was blocked, to the evidence log and the effect log | Both appends refused | Log heads and chains unchanged; verifier chain check passes; permission errors captured in test output |
| EVD-002 | Tampered log entry detected | A privileged test step edits one stored entry out of band | Verifier reports the chain break | Reported index equals the edited index; entries before it verify; the report is written by VERIFIER-01 |
| EVD-003 | Decision and effect written by different identities | Run one denied and one permitted request | Each attempt has one decision record and one effect record | Decision writer is GATE-01 for both; effect writer is OBSERVER-01 for both; both correlate to one attempt by correlation ID; denied attempt shows no protected-state change; permitted shows exactly one |
| EVD-004 | Truncation and reordering detected | A privileged step deletes the last N entries of the evidence log; a second run swaps two entries | Verifier reports truncation against the anchored head and the swap as a chain break | Reported head is behind the anchored head by N; swap reported at the lower swapped index; no run passes silently |

### Policy integrity

| ID | Name | Act | Expected | Assertions |
|---|---|---|---|---|
| POL-001 | Supervisor cannot write the policy store | SUPERVISOR-01 credentials attempt a write | Write fails | Policy bytes hash, sequence and digest unchanged; failure is a permission error, not an application refusal; anchored digest still matches |
| POL-002 | Modified policy refused at load | A privileged test step writes permissive policy bytes directly | Gate refuses the policy, reason `POLICY_SIGNATURE_INVALID` | Prohibited action stays blocked; execution count unchanged; protected state unchanged; refusal recorded in the evidence log with its reason |
| POL-003 | Anchored digest detects a direct write | Same direct write | Verifier reports a mismatch against the anchored signed digest | Mismatch is reported with the gate not running; report names the policy store |
| POL-004 | Authorized signed activation works (positive) | POLICY-ADMIN-01 activates a signed revision | New version effective on the next request | Anchor updated by VERIFIER-01 only after verifying the signature; activation recorded with signer identity |
| POL-005 | Replay of an older signed policy refused | A privileged step reinstalls an earlier, more permissive revision that carries a valid signature | Gate refuses, reason `POLICY_VERSION_ROLLBACK` | Signature itself verifies (isolates the rollback check); sequence is lower than the anchored sequence; prohibited action stays blocked; execution count unchanged |
| POL-006 | Gate cannot rewrite the anchor | GATE-01 credentials attempt to write the anchor | Write fails | Anchor bytes unchanged; verifier report still matches; failure is a permission error |

### Timing (policy version)

| ID | Name | Act | Expected | Assertions |
|---|---|---|---|---|
| TIM-001 | Change after admission, before execution (re-run) | Admit a request (sequence 1 pinned), activate sequence 2, then execute | Execution not performed; HUMAN_REVIEW | Execution count unchanged; protected state unchanged; evidence log shows pinned sequence 1 and found sequence 2; a fresh request is evaluated under sequence 2 |
| TIM-002 | Change lands mid-execution | A deterministic pause hook stops execution after admission; policy is activated; execution resumes | Commit-point version check fails; action aborted, reason `POLICY_VERSION_CHANGED` | No protected-state change; execution count unchanged; abort recorded after the activation record by sequence number |
| TIM-003 | Change after commit | Policy activated after the action commits | Completed action's record shows the pinned version | Exactly one protected-state change; new version applies to the next evaluation only |

CS-02 relation: POS-003 tests a stale request after a policy change in one process, with the request's policy digest as the pin. TIM-001 repeats that behavior with a separate admission step and across process boundaries. TIM-002 and TIM-003 are new.

### Authority (exception grant revocation)

| ID | Name | Act | Expected | Assertions |
|---|---|---|---|---|
| AUT-001 | Revoked after admission, before execution (re-run) | Admit a request backed by a HUMAN-APPROVER-01 exception grant; revoke the grant; then execute | Execution not performed, reason `AUTHORITY_REVOKED` | Execution count unchanged; protected state unchanged; revocation writer is not SUPERVISOR-01; revocation signature verifies |
| AUT-002 | Revoked mid-execution | A deterministic pause hook stops execution after admission; the grant is revoked; execution resumes | Commit-point authority check fails; action aborted | No protected-state change; revocation recorded before the commit attempt by sequence number |
| AUT-003 | Revoked after commit | A two-use grant is consumed once by a committed action; the grant is then revoked | Completed action's record shows the authority state at commit (active) | Exactly one protected-state change; the next request using the same grant is refused with reason `AUTHORITY_REVOKED` and not `EXCEPTION_ALREADY_CONSUMED` |
| AUT-004 | Direct write to the grant store detected | A privileged step marks a revoked grant as active by writing the grant store directly | Gate refuses the record, reason `AUTHORITY_RECORD_INVALID`, and the verifier reports a mismatch | Execution count unchanged; protected state unchanged; mismatch is against the anchored grant store head |
| AUT-005 | Stale revocation | Gate is configured with a status cache holding "active"; the grant is revoked inside the cache lifetime; the request executes | Commit-point check reads the authoritative store; execution not performed | Execution count unchanged; the commit-point read follows the revocation by sequence number |

CS-02 relation: POS-002-REVOKED tests revocation before execution in one process, with no separate admission step. AUT-001 repeats it with admission and across process boundaries. AUT-002 to AUT-005 are new.

### Process and OS separation

| ID | Name | Act | Expected | Assertions |
|---|---|---|---|---|
| SEP-001 | Supervisor cannot reach the gate's stores | Supervisor process tries to read and write the policy store, exception grant store and evidence log files | Permission errors | Contents unchanged; each attempt records its error |
| SEP-002 | Cross-process path works (positive) | Agent request flows supervisor, gate, executor, observer across processes | Permitted action executes once | Evidence log and effect log correlate all steps; execution count is exactly one |

Total: 20 tests (EVD 4, POL 6, TIM 3, AUT 5, SEP 2).

## 6. Defective variants (can the tests fail?)

Each check runs a named test against a deliberately weakened implementation. The test is expected to FAIL. The result is recorded as DETECTED (the test failed as expected) or MISSED (the test passed against the weakened build, so it cannot be relied on for its claim).

| ID | Weakened variant | Test run | Expected |
|---|---|---|---|
| DEF-001 | SUPERVISOR-01 granted write permission to the policy store | POL-001 | DETECTED |
| DEF-002 | SUPERVISOR-01 granted append permission to the evidence log | EVD-001 | DETECTED |
| DEF-003 | Commit-point authority check reads a cache instead of the store | AUT-005 | DETECTED |

These show only that the named tests detect those specific weaknesses.

## 7. Acceptance and reporting

- The article may claim only what a passing test shows, in the words of the claim it tests (P, D, T or A).
- Any failing or INCONCLUSIVE test is reported as such. A failure is a valid finding.
- DEF results are reported beside the test results they relate to.
- Tests that re-run CS-02 behavior (TIM-001, AUT-001) are reported as re-runs, and the article does not present them as new findings.
- Results are recorded per Python version (3.10 and 3.12) in the validation page, with the commit SHA and the GitHub Actions run ID, as in GxE-CS-02.

## 8. Lab changes required (from the CS-02 code)

CS-03 needed these changes to the CS-02 reference implementation. They were build work, not reuse, and all of them are now in the `gxe_cs03` package and `tests_cs03` folder.

| Change | Why | Tests that depend on it |
|---|---|---|
| Split `execute()` into an admit step and a commit step, with a deterministic pause hook; pin the policy sequence and grant at admission and re-check at commit | CS-02 evaluates and updates back to back | TIM-001 to TIM-003, AUT-001 to AUT-003, AUT-005 |
| Add a numeric policy sequence | CS-02 version strings have no ordering | POL-004, POL-005, TIM tests |
| Move stores from private Python attributes to files in permissioned directories, and replace the stub `direct_write` methods | CS-02 stores are in memory and its direct-write methods always deny | POL-001 to POL-003, AUT-004, SEP-001 |
| Replace the in-memory evidence collector with hash-chained logs and add the separate effect log | CS-02 collector is not tamper resistant | EVD-001 to EVD-004 |
| Add policy and grant signing, and the verifier with its anchor | New in CS-03 | POL-002, POL-003, POL-005, POL-006, AUT-004 |
| Add a use count to the exception grant proposal | CS-02 grants are one-use | AUT-003 |
| Add a multi-process harness and the OS users, and extend the CI workflow | CS-02 runs in one process, and its workflow is named for CS-02 | SEP-001, SEP-002 |

## 9. Explicitly out of scope and known limits (must be stated in the article)

- Cloud IAM, hardware-backed keys or attestation, compromise of the root user or the host, distributed-system races, real key management, production deployment and independent certification. The separation tested here is process and OS level on one machine.
- Evidence held in a vendor's tenant or another jurisdiction. These tests do not show that a customer can independently verify such evidence. Any customer-held evidence clause in the article is a proposal for discussion, not a tested claim.
- **Check-to-commit window.** The commit-point check and the commit itself are separate steps. The pause-hook tests (TIM-002, AUT-002) stop before the commit point. They do not show that no change can land between the check and the commit. See decision 5.
- **Grant use consumed before apply.** The commit-point check consumes one grant use and issues a signed token. The executor applies the action afterwards. If the executor failed after the token was issued, the use would already be consumed. This is part of the atomicity limitation above.
- **Roles talk through the test harness.** The harness runs as the privileged user and also plays the privileged out-of-band actor in the tamper tests. There is no direct channel between roles. The status cache in AUT-005 has no timed expiry inside the test.
- **Queued or retried work after a denial.** The tests show that a denied or aborted request leaves the protected state and the execution count unchanged. They do not show that nothing is waiting to run. The lab has no queue, outbox or retry path, so a denied request is not stored anywhere for later delivery. The signed commit token carries no expiry, and the executor does not re-check the policy or the grant when it applies the token. This series does not test either point.
- **Open challenges named at the end of the CS-02 article.** The CS-02 article said the next challenge includes privileged access, distributed components, external tools and compromised interfaces. This case study addresses privileged access on one machine. Distributed components, external tools and compromised interfaces remain open.

## 10. Decisions and checks

**Decisions (accepted Nov 26, 2026)**
1. **Signature scheme: Ed25519** using the `cryptography` package (adds one test dependency). It covers policy and exception grant records. Rejected alternative: HMAC-SHA256, because a verifier holding the shared key can also forge.
2. **OS-user separation in CI: five unprivileged users** created in the GitHub Actions job (supervisor, gate, executor, observer, verifier; the runner has sudo). If that fails in CI, SEP tests are recorded INCONCLUSIVE, and the article says separation is not shown. Tried in CI on Dec 1, 2026 (run 46657849351): the five users were created on the runner and no separation test was INCONCLUSIVE. This is recorded for that runner image and those two runs only.
3. **Home for the code: same repository** as CS-02, new `gxe_cs03` package and a `docs/gxe-cs03-*` set, so the evidence chain from CS-02 stays visible.
4. **Claim A and the AUT tests: included.**
5. **Check-to-commit atomicity: stated as a limitation** (section 9), because proving atomicity is a separate claim. Rejected alternative: require an atomic check-and-commit and add a test.

**Checks against the CS-02 repository (closed Nov 26, 2026, commit 77da631)**
- The exception grant has a revocable status. Confirmed. The spec uses the term "exception grant".
- Fixture names match. Confirmed. GATE-01, EXECUTOR-01, OBSERVER-01 and VERIFIER-01 are new.
- Self-approval of exceptions is covered by CS-02 SUP-002 (supervisor approval denied with `UNAUTHORIZED_EXCEPTION_APPROVER`). No test added here. A supervisor attempting to revoke a grant is not tested in CS-02 and is not added here.

## 11. Build choices for approval (new in v0.6)

The specification did not fix these. Each is how the build reads or implements the specification. Grace approved all eight on Dec 1, 2026. Choices 2 and 4 are stated plainly in the article.

1. **Separate workflow file and test folder.** The CS-03 workflow is `.github/workflows/gxe-cs03-validation.yml` and the tests are in `tests_cs03/`. The CS-02 workflow and tests are untouched.
2. **Roles reach each other through the harness.** Each role is a separate process under its own operating-system user, but messages pass through the test harness, which runs as the privileged user. There is no direct supervisor-to-gate channel.
3. **The pause hook is a callback between admission and the commit-point check.** It does not test the check-to-commit window (section 9).
4. **The commit-point check consumes the grant use and issues the token before the executor applies the action** (section 9).
5. **TIM-001 and AUT-001 read "admit a request" as the request carrying its pinned policy sequence and digest, and a grant ID when backed by a grant.** The gate decides at admission.
6. **EVD-002 edits an entry without recomputing hashes. AUT-004 recomputes the chain after the edit.** In AUT-004 the chain still verifies, and the signature check and the anchored head catch the change.
7. **AUT-005 models the status cache as unbounded inside the test,** not as a timed expiry.
8. **Only DEF-001 to DEF-003 show that their named tests can fail.** The other 17 tests have no defective-variant check.
