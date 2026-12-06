import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from openbrain.watchdog import HealthPatrol, canonical_digest

class TestWatchdog(unittest.TestCase):
    def test_spin_detection_identical_actions(self):
        patrol = HealthPatrol(spin_threshold=3)
        
        # Record 2 actions - not yet spinning
        patrol.record_action("file_edit", "src/auth.py", result_snippet="SyntaxError: unexpected EOF", success=False)
        patrol.record_action("file_edit", "src/auth.py", result_snippet="SyntaxError: unexpected EOF", success=False)
        is_spin, _ = patrol.check_spin()
        self.assertFalse(is_spin)

        # 3rd identical action triggers spin detection
        patrol.record_action("file_edit", "src/auth.py", result_snippet="SyntaxError: unexpected EOF", success=False)
        is_spin, msg = patrol.check_spin()
        self.assertTrue(is_spin)
        self.assertIn("spin detected", msg)

    def test_consecutive_failure_detection(self):
        patrol = HealthPatrol(spin_threshold=3)
        
        # 3 different failed actions
        patrol.record_action("run_command", "npm test", result_snippet="Error: 1 failed", success=False)
        patrol.record_action("run_command", "pytest", result_snippet="FAILED", success=False)
        patrol.record_action("run_command", "python run.py", result_snippet="ModuleNotFoundError", success=False)

        is_spin, msg = patrol.check_spin()
        self.assertTrue(is_spin)
        self.assertIn("Consecutive failure", msg)

    def test_context_ceiling_detection(self):
        patrol = HealthPatrol(context_limit=100000, ceiling_ratio=0.85)
        
        # 80k tokens -> 80% (under ceiling)
        breached, ratio = patrol.check_context_ceiling(80000)
        self.assertFalse(breached)
        self.assertAlmostEqual(ratio, 0.80, places=2)

        # 86k tokens -> 86% (breaches ceiling)
        breached, ratio = patrol.check_context_ceiling(86000)
        self.assertTrue(breached)
        self.assertAlmostEqual(ratio, 0.86, places=2)

    def test_health_diagnostics_report(self):
        patrol = HealthPatrol(spin_threshold=2, context_limit=100000, ceiling_ratio=0.85)
        patrol.record_action("run", "build", "Failed", success=False)
        patrol.record_action("run", "build", "Failed", success=False)

        status = patrol.get_health_status(current_tokens=90000)
        self.assertEqual(status["status"], "CRITICAL")
        self.assertTrue(status["is_spinning"])
        self.assertTrue(status["ceiling_breached"])
        self.assertGreater(len(status["recommendations"]), 0)

    def test_interleaved_failed_loop_detection(self):
        patrol = HealthPatrol(spin_threshold=3)

        # A -> B -> C -> A -> B -> C -> A (with interleaved successes on B/C so consecutive-fail doesn't fire)
        patrol.record_action("read_file", "a.py", result_snippet="FileNotFoundError", success=False)
        patrol.record_action("list_dir", "src", result_snippet="ok", success=True)
        patrol.record_action("grep", "foo", result_snippet="ok", success=True)
        patrol.record_action("read_file", "a.py", result_snippet="FileNotFoundError", success=False)
        patrol.record_action("list_dir", "src", result_snippet="ok2", success=True)
        patrol.record_action("grep", "foo", result_snippet="ok2", success=True)

        is_spin, _ = patrol.check_spin()
        self.assertFalse(is_spin)

        # 3rd identical failure on A triggers spin
        patrol.record_action("read_file", "a.py", result_snippet="FileNotFoundError", success=False)
        is_spin, msg = patrol.check_spin()
        self.assertTrue(is_spin)
        self.assertIn("Repeated identical failed action 3 times", msg)

    def test_asymmetric_success_vs_fail_threshold(self):
        patrol = HealthPatrol(spin_threshold=3, success_spin_threshold=10)

        for _ in range(3):
            patrol.record_action("read_file", "README.md", result_snippet="# Title", success=True)
        is_spin, _ = patrol.check_spin()
        self.assertFalse(is_spin)

        for _ in range(7):
            patrol.record_action("read_file", "README.md", result_snippet="# Title", success=True)
        is_spin, msg = patrol.check_spin()
        self.assertTrue(is_spin)
        self.assertIn("Repeated identical action 10 times", msg)

    def test_changed_result_resets_operation_streak(self):
        patrol = HealthPatrol(spin_threshold=3)

        patrol.record_action("run_command", "pytest", result_snippet="2 failed", success=False)
        patrol.record_action("run_command", "pytest", result_snippet="2 failed", success=False)
        # Result changes -> streak resets to 1
        patrol.record_action("run_command", "pytest", result_snippet="1 failed", success=False)

        op_digest = canonical_digest({"action_type": "run_command", "target": "pytest"})
        self.assertEqual(patrol.operation_streaks[op_digest]["streak"], 1)

    def test_canonical_dict_key_order_invariance(self):
        self.assertEqual(
            canonical_digest({"a": 1, "b": 2}),
            canonical_digest({"b": 2, "a": 1}),
        )

        patrol = HealthPatrol(spin_threshold=3)
        patrol.record_action("search", {"a": 1, "b": 2}, result_snippet="err", success=False)
        patrol.record_action("search", {"b": 2, "a": 1}, result_snippet="err", success=False)
        patrol.record_action("search", {"a": 1, "b": 2}, result_snippet="err", success=False)

        is_spin, _ = patrol.check_spin()
        self.assertTrue(is_spin)

    def test_reset_streaks_preserves_action_history(self):
        patrol = HealthPatrol(spin_threshold=3)
        patrol.record_action("edit", "x.py", result_snippet="err", success=False)
        patrol.record_action("edit", "x.py", result_snippet="err", success=False)
        self.assertEqual(len(patrol.action_history), 2)
        self.assertEqual(len(patrol.operation_streaks), 1)

        patrol.reset_streaks()
        self.assertEqual(len(patrol.operation_streaks), 0)
        self.assertEqual(len(patrol.action_history), 2)

    def test_cli_check_tool_repetition(self):
        script_path = Path(__file__).resolve().parent.parent / "scripts" / "check_tool_repetition.py"

        with tempfile.TemporaryDirectory() as tmpdir:
            clean_log = Path(tmpdir) / "clean.jsonl"
            clean_log.write_text(
                "\n".join([
                    "not valid json",
                    json.dumps({"tool": "read_file", "args": {"path": "a.py"}, "result": "ok", "success": True}),
                    json.dumps({"tool": "read_file", "args": {"path": "a.py"}, "result": "ok", "success": True}),
                    json.dumps({"tool": "read_file", "args": {"path": "a.py"}, "result": "ok", "success": True}),
                ]),
                encoding="utf-8",
            )
            res_clean = subprocess.run(
                [sys.executable, str(script_path), str(clean_log), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_clean.returncode, 0, res_clean.stderr)
            self.assertFalse(json.loads(res_clean.stdout)["is_spinning"])

            loop_log = Path(tmpdir) / "loop.jsonl"
            loop_log.write_text(
                "\n".join([
                    json.dumps({"tool": "edit", "args": {"a": 1, "b": 2}, "output": "boom", "is_error": True}),
                    json.dumps({"tool": "ls", "args": ".", "output": "ok", "is_error": False}),
                    json.dumps({"tool": "edit", "args": {"b": 2, "a": 1}, "output": "boom", "is_error": True}),
                    json.dumps({"tool": "ls", "args": ".", "output": "ok2", "is_error": False}),
                    json.dumps({"tool": "edit", "args": {"a": 1, "b": 2}, "output": "boom", "is_error": True}),
                ]),
                encoding="utf-8",
            )
            res_loop = subprocess.run(
                [sys.executable, str(script_path), str(loop_log), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_loop.returncode, 2, res_loop.stderr)
            self.assertTrue(json.loads(res_loop.stdout)["is_spinning"])

if __name__ == "__main__":
    unittest.main()
