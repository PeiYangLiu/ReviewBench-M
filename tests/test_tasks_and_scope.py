from collections import Counter
import json
import re
import unittest

from reviewbench import judges
from reviewbench.tasks import DATA_DIR, REPO_ROOT, build_solver_prompt, load_scope_ids, load_tasks


class TestTasksAndCleanliness(unittest.TestCase):
    def test_100_tasks_loaded_with_paper_composition_and_self_contained_oracles(self):
        scope_ids = load_scope_ids()
        self.assertEqual(len(scope_ids), 100)
        tasks = load_tasks()
        self.assertEqual(len(tasks), 100)

        lanes = Counter()
        categories = Counter()
        languages = Counter()
        years = Counter()
        repos = set()
        sync_tasks = 0

        for tid in scope_ids:
            t = tasks[tid]
            lanes[t.lane] += 1
            categories[t.category] += 1
            languages[t.inferred_language] += 1
            years[t.comment_year] += 1
            repos.add(t.repo)

            self.assertTrue(t.docker_image.startswith("ttv56/reviewbench:"))
            self.assertTrue(t.docker_digest.startswith("ttv56/reviewbench@sha256:"))
            self.assertTrue((t.task_dir / "task.json").is_file())
            self.assertTrue((t.task_dir / "evaluation.json").is_file())
            self.assertNotIn("not yet offline-validated", t.evaluation.get("environment_hint") or "")
            if t.evaluation.get("allow_test_callsite_sync_files"):
                sync_tasks += 1

            tc = t.evaluation.get("test_command") or ""
            symlinks = t.evaluation.get("grading_symlinks") or {}
            # Verify every literal /opt/oracle/<rel> path referenced in test_command/configure_command exists
            for cmd_key in ("setup_command", "configure_command", "test_command"):
                cmd_txt = t.evaluation.get(cmd_key) or ""
                for m in re.finditer(r"/opt/oracle/([A-Za-z0-9_./-]+)", cmd_txt):
                    rel = m.group(1).rstrip("'\",;)")
                    full = f"/opt/oracle/{rel}"
                    if any(full == k or full.startswith(k.rstrip("/") + "/") for k in symlinks):
                        continue
                    if rel == "task/repo":
                        continue
                    self.assertTrue(
                        (t.task_dir / "oracle" / rel).exists(),
                        f"Missing oracle file /opt/oracle/{rel} referenced by {tid} ({cmd_key})",
                    )

            # Verify every task with install.py has plan.original.json
            if (t.task_dir / "oracle/install.py").is_file():
                self.assertTrue(
                    (t.task_dir / "oracle/plan.original.json").is_file(),
                    f"Missing plan.original.json for {tid}",
                )
            prompt = build_solver_prompt(t)
            self.assertIn(t.repo, prompt)
            if t.task_instruction:
                self.assertIn(t.task_instruction[:40], prompt)

        self.assertEqual(len(repos), 91)
        self.assertEqual(len(languages), 13)
        self.assertEqual(sync_tasks, 23)
        self.assertEqual(
            dict(lanes),
            {"native": 25, "rust": 20, "jvm": 19, "csharp": 11, "gopy": 11, "tsjs": 7, "scripted": 7},
        )
        self.assertEqual(
            dict(categories),
            {"modularity": 33, "api_design": 25, "duplication": 20, "complexity": 18, "testability": 3, "readability": 1},
        )
        self.assertEqual(dict(years), {2022: 27, 2023: 27, 2024: 19, 2025: 13, 2026: 14})

    def test_no_historical_schema_fields_or_broken_readme_assets(self):
        legacy_task_keys = {"tier", "source_pool"}
        for ln in (DATA_DIR / "tasks.jsonl").read_text().splitlines():
            if not ln.strip():
                continue
            rec = json.loads(ln)
            self.assertTrue(legacy_task_keys.isdisjoint(rec.keys()))
            self.assertNotIn("not yet offline-validated", rec.get("environment_hint") or "")

        legacy_eval_keys = {"oracle_mode", "v4_tier", "v4_verification_mode", "harness_kind", "judges", "max_completion_tokens"}
        for tid in load_scope_ids():
            ev = json.loads((DATA_DIR / "tasks" / tid / "evaluation.json").read_text())
            self.assertTrue(legacy_eval_keys.isdisjoint(ev.keys()), f"Legacy key found in {tid}: {legacy_eval_keys & set(ev.keys())}")
            self.assertIn("apply_oracle_repairs", ev)

        enr = json.loads((DATA_DIR / "prompt-enrichments.json").read_text()).get("tasks", {})
        legacy_enr_keys = {"pass_to_pass_count", "harness_kind", "post_2025_slice", "base_to_start_schema"}
        for tid, doc in enr.items():
            self.assertTrue(legacy_enr_keys.isdisjoint(doc.keys()), f"Legacy enrichment key in {tid}")

        readme = (REPO_ROOT / "README.md").read_text()
        for m in re.finditer(r'(?:src|srcset)="(assets/[^"]+)"', readme):
            asset = REPO_ROOT / m.group(1)
            self.assertTrue(asset.is_file(), f"Missing README asset: {m.group(1)}")
        for banned in ("Human PR P2P", "Main-100 Hard", "DS-5", "Dawid-Skene", "Wilcoxon"):
            self.assertNotIn(banned, readme, f"Historical concept {banned!r} still in README.md")

    def test_official_judge_panel_and_max_reasoning_defaults(self):
        self.assertEqual(judges.DEFAULT_JUDGES, ("gpt-6-astra", "claude-fable-5.2", "gemini-4-carbon"))
        self.assertEqual(judges.default_max_reasoning_effort("claude-fable-5.2"), "max")
        self.assertEqual(judges.default_max_reasoning_effort("gpt-6-astra"), "max")
        self.assertEqual(judges.default_max_output_tokens("claude-fable-5.2"), 128000)

    def test_judge_placeholder_verdict_rejected(self):
        bad = '{"decision":"fail","fulfills_review":false,"behavior_preserved":false,"substantive_improvement":false,"no_regression":false,"quality_score_1_to_5":2,"confidence":0.55,"reason":"Need to inspect callers before finalizing; placeholder."}'
        with self.assertRaises(ValueError):
            judges.parse_judge_json(bad)

    def test_no_leaked_secrets_or_internal_references(self):
        secret_re = re.compile(
            r"(ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
            r"AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|"
            r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----|"
            r"AccountKey=[A-Za-z0-9+/=]{20,}|DefaultEndpointsProtocol=https;AccountName=|"
            r"swe[-_]rollout|v-peiyangliu|conversationhub|review_bench_azure|office-cli\.onl)"
        )
        for p in REPO_ROOT.rglob("*"):
            if not p.is_file() or ".git" in p.parts or "__pycache__" in p.parts:
                continue
            if p.name == "test_tasks_and_scope.py" or p.stat().st_size > 3_000_000:
                continue
            try:
                txt = p.read_text()
            except UnicodeDecodeError:
                continue
            m = secret_re.search(txt)
            if m is not None:
                self.fail(f"Potential secret or internal reference {m.group(0)!r} found in {p.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    unittest.main()
