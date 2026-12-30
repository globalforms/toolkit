"""Pin observed behavior only. Proposed decisions are still open."""

import unittest

from probes import run


class DiscussionCases(unittest.TestCase):
    def test_pilot_metrics_2(self):
        results = run()
        self.assertEqual(results["scorer"], "pilot-metrics-2")
        cases = results["cases"]
        for name, result in cases.items():
            with self.subTest(case=name):
                self.assertEqual(result["oracle"], result["recovered"])
                correct = name in {"single", "packed", "iso", "unknown"}
                self.assertEqual(result["oracle"]["value"], (int(correct), 1))
        self.assertEqual(cases["single"]["split"], (0, 2))
        self.assertTrue(cases["printed"]["printed_format_pass"])
        self.assertFalse(cases["iso"]["printed_format_pass"])
        self.assertEqual(cases["unknown"]["oracle"]["coverage"], (0, 1))
        self.assertEqual(cases["unknown"]["oracle"]["complete"], (1, 1))
