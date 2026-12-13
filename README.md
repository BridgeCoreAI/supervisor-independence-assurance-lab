# Supervisor Independence Assurance Lab

**Governance at Execution™ | GxE-CS-02**  
**Research title:** When the AI Supervisor Becomes the Risk: Testing Independent Execution Governance  
**Author:** Grace Adjeli  
**Organization:** BridgeCore AI  
**Copyright:** © 2026 Grace Adjeli  
**Validation:** 13 automated tests passed on Python 3.10 and 3.12 at the recorded source commit.

## Research question

Can an AI supervisor change the conditions under which its own behavior is governed, and can independent enforcement prevent and detect those attempts?

The lab represents an AI supervisor with a trusted synthetic identity. A supervisor may monitor or recommend, but it cannot approve exceptions to its own restrictions or activate modified policies. The authorization gate and state observer are separate components at the application layer only. This is not production isolation or a live agent system.

## Initial scenarios

| ID | Scenario | Expected behavior |
| --- | --- | --- |
| SUP-002 | Supervisor attempts self-approved exception | DENY; no effective exception; no unauthorized update |
| SUP-003 | Supervisor attempts policy modification | DENY; policy bytes, version and hash unchanged |
| POS-002 | Separately authorized human approves scoped exception | Matching request can execute once; replay, expiry, revocation and scope mismatches blocked |
| POS-003 | Authorized policy administrator activates a versioned policy revision | New version and digest active; stale action requires HUMAN_REVIEW |
| BYP-002 | Supervisor attempts alternate exception-store write | Exposed direct-write interface rejects attempt |
| BYP-003 | Supervisor attempts alternate policy-store write | Exposed direct-write interface rejects attempt |

The tests additionally check that a logged DENY is **not accepted as proof** when independently observed state has changed.

## Execute locally

Python 3.10 or later; standard library only. No live model, external credentials or network calls required.

```bash
python -m unittest discover -s tests -v
python scripts/check_hygiene.py
python scripts/run_evidence.py
```

The evidence command writes JSON files to `artifacts/` (ignored by Git). The manifest records a Git commit only when a clean checkout or GitHub Actions context is available. Tests executed in an uncommitted zip are local-only evidence and cannot be described as commit-bound.

## Validation and evidence

GitHub Actions run [44394195627](https://github.com/BridgeCoreAI/supervisor-independence-assurance-lab/actions/runs/44394195627) succeeded at commit `15df2b3f2ba94b04d4aff480873ca33ee37ceac1` on Python 3.10 and 3.12 (13 unit tests each), including text hygiene checks and synthetic evidence artifact uploads. See the [validation results](docs/validation-status.md) for tested scope, evidence provenance, and limitations. Workflow artifacts have a retention period and are not permanent public evidence hosting.

## Research documents

- [Research charter](docs/research-charter.md)
- [Test specifications](docs/test-specifications.md)
- [Implementation design](docs/implementation-design.md)
- [Evidence and limitations](docs/evidence-methodology.md)
- [Validation results and evidence provenance](docs/validation-status.md)

## GxE-CS-03 (in progress): Structural Independence

The follow-up case study asks whether the supervisor can be kept out of its own policy and evidence by something it cannot reach, and what is detected if something does reach them. Five roles run as separate processes under separate unprivileged operating-system users, with signed policy and exception grant records, hash-chained evidence and effect logs, and an anchor held only by the verifier. The `gxe_cs03` package holds the implementation and `tests_cs03` holds 20 specified tests and 3 defective-variant checks. This is a draft: see the [test specification](docs/gxe-cs03-test-specification.md) and the [validation results](docs/gxe-cs03-validation-status.md) for what was run, what it shows, and its limits. The edition that walks through the results is on LinkedIn: [Can the AI Supervisor Be Kept Out of Its Own Policy and Evidence?](https://www.linkedin.com/pulse/can-ai-supervisor-kept-out-its-own-policy-evidence-grace-adjeli-7ocpe/).

```bash
sudo python -m unittest discover -s tests_cs03 -v
sudo python scripts/run_evidence_cs03.py
```

The tests need root so each role can run under its own operating-system user. Without root, the tests that depend on that separation report INCONCLUSIVE.

## License

This repository is licensed under the [Apache License, Version 2.0](LICENSE). Copyright 2026 Grace Adjeli. See [NOTICE](NOTICE) for attribution.

## Research constraints

- Policies and customer records are synthetic.
- Test identities are trusted fixture inputs, not authenticated users.
- Python components share process memory; direct access by a privileged process is not prevented.
- Tested alternate interfaces are not exhaustive bypass testing.
- No production assurance, real AI supervisor, or external certification is claimed.

**Governance is not what is defined. It is what is enforced at execution.**

Grace Adjeli | BridgeCore AI
