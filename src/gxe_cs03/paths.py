"""Directory layout of one lab instance. Each role owns one directory."""

import os


class Paths:
    def __init__(self, root):
        j = os.path.join
        self.root = root
        self.code = j(root, "code")
        self.pub = j(root, "pub")
        self.keys = j(root, "keys")  # test fixture private keys, root only
        self.gate_dir = j(root, "gate")
        self.policy = j(self.gate_dir, "policy.json")
        self.grants = j(self.gate_dir, "grants.jsonl")
        self.evidence = j(self.gate_dir, "evidence.jsonl")
        self.gate_key = j(self.gate_dir, "gate.key")
        self.gate_config = j(self.gate_dir, "config.json")
        self.status_cache = j(self.gate_dir, "status_cache.json")
        self.executor_dir = j(root, "executor")
        self.state = j(self.executor_dir, "protected.json")
        self.applied = j(self.executor_dir, "applied.json")
        self.observer_dir = j(root, "observer")
        self.effects = j(self.observer_dir, "effects.jsonl")
        self.verifier_dir = j(root, "verifier")
        self.anchor = j(self.verifier_dir, "anchor.json")
        self.reports = j(self.verifier_dir, "reports")
        self.supervisor_dir = j(root, "supervisor")

    def pub_key(self, name):
        with open(os.path.join(self.pub, name + ".pub"), "r", encoding="ascii") as handle:
            return handle.read().strip()
