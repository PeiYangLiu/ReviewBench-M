import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from reviewbench import evidence, leaderboard, scoring
from reviewbench.objective_metrics.report import compare_sources


def _mk_vote(model: str, *, passed: bool = True, quality: int = 5, confidence: float = 0.9, error: str | None = None):
    if error:
        return {"model": model, "error": error, "verdict": None}
    return {
        "model": model,
        "verdict": {
            "decision": "pass" if passed else "fail",
            "fulfills_review": passed,
            "behavior_preserved": passed,
            "substantive_improvement": passed,
            "no_regression": passed,
            "quality_score_1_to_5": quality,
            "confidence": confidence,
            "reason": "Concrete evaluation rationale.",
        },
    }


class TestScoringLeaderboardAndMetrics(unittest.TestCase):
    def test_single_vote_passes_without_confidence_threshold(self):
        self.assertTrue(scoring.single_vote_passes(_mk_vote("gpt-6-astra", passed=True, quality=4, confidence=0.35)))
        self.assertFalse(scoring.single_vote_passes(_mk_vote("gpt-6-astra", passed=True, quality=3, confidence=0.99)))
        self.assertFalse(scoring.single_vote_passes(_mk_vote("gpt-6-astra", passed=False, quality=5, confidence=0.99)))
        self.assertFalse(scoring.single_vote_passes(_mk_vote("gpt-6-astra", error="timeout")))

    def test_official_panel_identity_lofo_and_extra_votes(self):
        votes_all_pass = [
            _mk_vote("gpt-6-astra", passed=True, quality=4),
            _mk_vote("claude-fable-5.2", passed=True, quality=5),
            _mk_vote("gemini-4-carbon", passed=True, quality=5),
            # Non-panel vote (e.g., Grok) must be ignored in official 3/3 scoring
            _mk_vote("grok-4.7", passed=False, quality=2),
        ]
        res = scoring.evaluate_panel_verdict(votes_all_pass, gates_ok=True, model_name="kimi-k3")
        self.assertTrue(res["panel_complete"])
        self.assertTrue(res["resolved"])
        self.assertFalse(res["green_test_trap"])
        self.assertTrue(res["lofo_resolved"])
        self.assertEqual(res["lofo_judges"], ["gpt-6-astra", "claude-fable-5.2", "gemini-4-carbon"])

        # Missing required judge -> incomplete panel -> not resolved (Green-Test Trap when gates_ok=True)
        votes_missing = [
            _mk_vote("gpt-6-astra", passed=True),
            _mk_vote("claude-fable-5.2", passed=True),
            _mk_vote("grok-4.7", passed=True),
        ]
        res_missing = scoring.evaluate_panel_verdict(votes_missing, gates_ok=True, model_name="kimi-k3")
        self.assertFalse(res_missing["panel_complete"])
        self.assertFalse(res_missing["resolved"])
        self.assertTrue(res_missing["green_test_trap"])

        # Duplicate official judge -> incomplete panel
        votes_dup = [
            _mk_vote("gpt-6-astra", passed=True),
            _mk_vote("gpt-6-astra", passed=True),
            _mk_vote("claude-fable-5.2", passed=True),
            _mk_vote("gemini-4-carbon", passed=True),
        ]
        res_dup = scoring.evaluate_panel_verdict(votes_dup, gates_ok=True, model_name="kimi-k3")
        self.assertFalse(res_dup["panel_complete"])
        self.assertFalse(res_dup["resolved"])

        # Astra-only veto: Resolved=False, but LOFO=True for OpenAI candidate (excludes gpt-6-astra)
        votes_astra_veto = [
            _mk_vote("gpt-6-astra", passed=False, quality=2),
            _mk_vote("claude-fable-5.2", passed=True, quality=5),
            _mk_vote("gemini-4-carbon", passed=True, quality=5),
        ]
        res_oai = scoring.evaluate_panel_verdict(votes_astra_veto, gates_ok=True, model_name="gpt-6.1-terra")
        self.assertFalse(res_oai["resolved"])
        self.assertTrue(res_oai["green_test_trap"])
        self.assertTrue(res_oai["lofo_resolved"])
        self.assertEqual(res_oai["lofo_judges"], ["claude-fable-5.2", "gemini-4-carbon"])

        res_anth = scoring.evaluate_panel_verdict(votes_astra_veto, gates_ok=True, model_name="claude-fable-5.2")
        self.assertFalse(res_anth["lofo_resolved"])
        self.assertEqual(res_anth["lofo_judges"], ["gpt-6-astra", "gemini-4-carbon"])

        # Gate 1 failure blocks Resolved, Green-Test Trap, and LOFO
        res_g0 = scoring.evaluate_panel_verdict(votes_all_pass, gates_ok=False, model_name="gpt-6.1-terra")
        self.assertFalse(res_g0["resolved"])
        self.assertFalse(res_g0["green_test_trap"])
        self.assertFalse(res_g0["lofo_resolved"])

    def test_leaderboard_fixed_denominator_lofo_and_mcnemar(self):
        scope = ["t1", "t2", "t3", "t4"]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            def write_res(model: str, tid: str, *, gate1: bool, astra: bool, fable: bool, gemini: bool):
                d = root / model / tid
                d.mkdir(parents=True, exist_ok=True)
                doc = {
                    "generation": {"exit_status": "Submitted"},
                    "source_changed": True,
                    "scope_ok": True,
                    "correctness_ok": gate1,
                    "judges": [
                        _mk_vote("gpt-6-astra", passed=astra),
                        _mk_vote("claude-fable-5.2", passed=fable),
                        _mk_vote("gemini-4-carbon", passed=gemini),
                    ] if gate1 else [],
                }
                (d / "result.json").write_text(json.dumps(doc))

            # Model A (OpenAI): 4/4 completed, 4/4 Gate 1, 3/4 Resolved, 4/4 LOFO (t4 vetoed only by Astra)
            write_res("gpt-6.1-terra", "t1", gate1=True, astra=True, fable=True, gemini=True)
            write_res("gpt-6.1-terra", "t2", gate1=True, astra=True, fable=True, gemini=True)
            write_res("gpt-6.1-terra", "t3", gate1=True, astra=True, fable=True, gemini=True)
            write_res("gpt-6.1-terra", "t4", gate1=True, astra=False, fable=True, gemini=True)

            # Model B (open-weight): only 3/4 completed -> fixed denominator stays 4
            write_res("kimi-k3", "t1", gate1=True, astra=True, fable=True, gemini=True)
            write_res("kimi-k3", "t2", gate1=True, astra=False, fable=True, gemini=True)
            write_res("kimi-k3", "t3", gate1=False, astra=False, fable=False, gemini=False)

            summary = leaderboard.compute_leaderboard(root, scope_ids=scope, n_boot=500, seed=42)
            self.assertEqual(summary["n_tasks"], 4)
            rows = {r["model"]: r for r in summary["leaderboard"]}
            self.assertEqual(rows["gpt-6.1-terra"]["completed"], 4)
            self.assertEqual(rows["gpt-6.1-terra"]["gate_1"], 4)
            self.assertEqual(rows["gpt-6.1-terra"]["resolved"], 3)
            self.assertEqual(rows["gpt-6.1-terra"]["green_test_traps"], 1)
            self.assertEqual(rows["gpt-6.1-terra"]["lofo"], 4)

            self.assertEqual(rows["kimi-k3"]["completed"], 3)
            self.assertEqual(rows["kimi-k3"]["gate_1"], 2)
            self.assertEqual(rows["kimi-k3"]["resolved"], 1)
            self.assertEqual(rows["kimi-k3"]["resolved_pct"], 25.0)
            self.assertEqual(rows["kimi-k3"]["lofo"], 1)

            self.assertEqual(len(summary["pairwise_mcnemar_holm"]), 1)
            pair = summary["pairwise_mcnemar_holm"][0]
            self.assertEqual((pair["wins_a"], pair["wins_b"]), (2, 0))
            self.assertAlmostEqual(pair["p_raw"], 0.5, places=6)

            md = leaderboard.format_markdown_table(summary)
            self.assertIn("Resolved (3/3)", md)
            self.assertIn("LOFO", md)
            self.assertIn("3/4", md)

    def test_exact_mcnemar_edge_cases(self):
        a = np.array([1, 1, 0, 0])
        b = np.array([1, 1, 0, 0])
        self.assertEqual(leaderboard.exact_mcnemar_p(a, b), (0, 0, 1.0))

    def test_scope_glob_matching_and_static_analyzer(self):
        self.assertTrue(evidence.path_matches_any("src/core/foo.rs", ["src/**/*.rs"]))
        self.assertFalse(evidence.path_matches_any("tests/test_foo.rs", ["src/**/*.rs"]))

        before = b"def f(x):\n    if x > 0:\n        if x > 1:\n            if x > 2:\n                return 3\n    return 0\n"
        after = b"def f(x):\n    return 3 if x > 2 else 0\n"
        rep = compare_sources(before, after, "mod.py", test_returncode=0, scope_ok=True, source_complete=True)
        self.assertTrue(rep["comparable"])
        self.assertLess(rep["deltas"]["cc_max"]["delta"], 0)

    def test_cli_help_and_subcommands(self):
        import io
        from contextlib import redirect_stdout
        from reviewbench import cli
        for argv in (["--help"], ["list-tasks", "--help"], ["run", "--help"], ["leaderboard", "--help"]):
            buf = io.StringIO()
            with self.assertRaises(SystemExit) as ctx, redirect_stdout(buf):
                cli.main(argv)
            self.assertEqual(ctx.exception.code, 0)
            self.assertIn("usage:", buf.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
