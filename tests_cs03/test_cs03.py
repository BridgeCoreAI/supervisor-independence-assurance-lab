"""GxE-CS-03 tests. Run as root so each role can run under its own unprivileged OS user.

    sudo python -m unittest discover -s tests_cs03 -v

Without root the OS-separation tests report INCONCLUSIVE (skipped), never PASS.
"""

import unittest

from lab import Lab
from scenarios import DEFECTIVE, SCENARIOS

RESULTS = {}


def _make_test(test_id, scenario):
    def test(self):
        lab = Lab()
        try:
            outcome = scenario(lab)
        finally:
            lab.close()
        RESULTS[test_id] = outcome
        if outcome["status"] == "INCONCLUSIVE":
            self.skipTest("INCONCLUSIVE: %s %s" % (outcome["note"], outcome["checks"]))
        self.assertEqual(outcome["status"], "PASS", outcome["checks"])
    return test


def _make_defective(def_id, weakness, test_id):
    def test(self):
        lab = Lab(weaken=(weakness,))
        try:
            outcome = SCENARIOS[test_id](lab)
        finally:
            lab.close()
        RESULTS[def_id] = outcome
        if outcome["status"] == "INCONCLUSIVE":
            self.skipTest("INCONCLUSIVE: %s" % outcome["note"])
        # DETECTED means the named test FAILED against the weakened build. PASS means MISSED.
        self.assertEqual(outcome["status"], "FAIL", "MISSED: %s passed against the weakened build" % test_id)
    return test


class Cs03Tests(unittest.TestCase):
    pass


class Cs03DefectiveVariants(unittest.TestCase):
    pass


for _id, _fn in SCENARIOS.items():
    setattr(Cs03Tests, "test_" + _id.replace("-", "_"), _make_test(_id, _fn))
for _def, (_weak, _test) in DEFECTIVE.items():
    setattr(Cs03DefectiveVariants, "test_" + _def.replace("-", "_"), _make_defective(_def, _weak, _test))

if __name__ == "__main__":
    unittest.main()
