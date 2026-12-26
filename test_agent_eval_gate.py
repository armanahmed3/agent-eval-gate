import json
import os
import unittest

from agent_eval_gate import compare_runs, render_markdown, GateConfig

HERE = os.path.dirname(os.path.abspath(__file__))


def case(cid, passed, score=0.9, latency=800, cost=0.004, critical=False):
    return {"id": cid, "passed": passed, "score": score,
            "latency_ms": latency, "cost_usd": cost, "critical": critical}


class TestEvalGate(unittest.TestCase):
    def test_ship_when_nothing_regresses(self):
        base = [case("a", True), case("b", True)]
        cand = [case("a", True), case("b", True)]
        self.assertEqual(compare_runs(base, cand).verdict, "SHIP")

    def test_block_on_critical_regression(self):
        base = [case("pay", True, critical=True), case("a", True)]
        cand = [case("pay", False, critical=True), case("a", True)]
        r = compare_runs(base, cand)
        self.assertEqual(r.verdict, "BLOCK")
        self.assertEqual(r.critical_regressions, ["pay"])

    def test_hold_on_plain_regression(self):
        base = [case(str(i), True) for i in range(50)]
        cand = [case(str(i), i != 7) for i in range(50)]
        r = compare_runs(base, cand)
        self.assertEqual(r.verdict, "HOLD")
        self.assertEqual(r.regressions, ["7"])

    def test_block_on_big_pass_rate_drop(self):
        base = [case(str(i), True) for i in range(10)]
        cand = [case(str(i), i < 7) for i in range(10)]
        self.assertEqual(compare_runs(base, cand).verdict, "BLOCK")

    def test_improvements_listed(self):
        r = compare_runs([case("a", False)], [case("a", True)])
        self.assertEqual(r.improvements, ["a"])
        self.assertEqual(r.verdict, "SHIP")

    def test_missing_case_holds(self):
        r = compare_runs([case("a", True), case("b", True)], [case("a", True)])
        self.assertEqual(r.verdict, "HOLD")
        self.assertEqual(r.missing_in_candidate, ["b"])

    def test_latency_spike_holds(self):
        base = [case("a", True, latency=500)]
        cand = [case("a", True, latency=1000)]
        r = compare_runs(base, cand)
        self.assertEqual(r.verdict, "HOLD")
        self.assertAlmostEqual(r.latency_delta_pct, 100.0)

    def test_cost_spike_holds(self):
        r = compare_runs([case("a", True, cost=0.002)], [case("a", True, cost=0.004)])
        self.assertEqual(r.verdict, "HOLD")

    def test_empty_candidate_blocks(self):
        self.assertEqual(compare_runs([case("a", True)], []).verdict, "BLOCK")

    def test_duplicate_ids_rejected(self):
        with self.assertRaises(ValueError):
            compare_runs([case("a", True), case("a", True)], [case("a", True)])

    def test_custom_thresholds(self):
        base = [case("a", True, latency=500)]
        cand = [case("a", True, latency=700)]
        cfg = GateConfig(max_latency_rise_pct=50)
        self.assertEqual(compare_runs(base, cand, cfg).verdict, "SHIP")

    def test_bundled_fixture_blocks(self):
        with open(os.path.join(HERE, "fixtures", "clinic-agent-evals.json")) as fh:
            data = json.load(fh)
        r = compare_runs(data["baseline"], data["candidate"])
        self.assertEqual(r.verdict, "BLOCK")
        self.assertIn("cancel-appointment", r.critical_regressions)
        self.assertIn("BLOCK", render_markdown(r))


if __name__ == "__main__":
    unittest.main()
