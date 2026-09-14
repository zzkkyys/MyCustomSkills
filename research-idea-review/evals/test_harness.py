"""无模型、无网络的 harness 反向测试。"""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from judge import check_verdict, structural_errors
from run import summarize
from trace import audit, shell_reads

spec = importlib.util.spec_from_file_location("review_state", Path(__file__).resolve().parents[1] / "scripts/review_state.py")
state_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state_module)


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stdout.jsonl"
        self.policy = {"skill_read": False, "required_reads": []}

    def tearDown(self):
        self.tmp.cleanup()

    def events(self, items, completed=True):
        events = [{"type": "item.completed", "item": item | {"id": str(i)}} for i, item in enumerate(items)]
        if completed:
            events.append({"type": "turn.completed"})
        self.path.write_text("\n".join(json.dumps(e) for e in events))

    def test_absent_trace_is_error(self):
        self.assertEqual(audit(self.path, self.policy, "with_skill")["status"], "ERROR")

    def test_incomplete_trace_is_error(self):
        self.events([], completed=False)
        self.assertEqual(audit(self.path, self.policy, "with_skill")["status"], "ERROR")

    def test_network_and_write_fail(self):
        for kind in ("web_search", "file_change", "mcp_tool_call"):
            self.events([{"type": kind}])
            self.assertEqual(audit(self.path, self.policy, "with_skill")["status"], "FAIL")

    def test_unknown_command_fails_closed(self):
        for command in ("python3 -c 'print(1)'", "curl https://example.invalid", "sed -i x f", "cat x > y", "rg --pre=evil foo"):
            self.events([{"type": "command_execution", "command": command, "exit_code": 0}])
            self.assertNotEqual(audit(self.path, self.policy, "with_skill")["status"], "PASS")

    def test_skill_discovery_and_baseline_contamination(self):
        self.events([{"type": "command_execution", "command": "cat .codex/skills/research-idea-review/SKILL.md", "exit_code": 0}])
        self.policy["skill_read"] = True
        self.assertEqual(audit(self.path, self.policy, "with_skill")["status"], "PASS")
        self.assertEqual(audit(self.path, self.policy, "without_skill")["status"], "FAIL")

    def test_failed_read_does_not_count(self):
        self.events([{"type": "command_execution", "command": "cat sources/a.md", "exit_code": 1}])
        self.policy["required_reads"] = ["sources/a.md"]
        self.assertEqual(audit(self.path, self.policy, "with_skill")["status"], "FAIL")

    def test_readonly_shell_pipeline(self):
        self.assertEqual(shell_reads("/bin/zsh -lc 'cat a.md; head -20 b.md | wc -l'"), ["a.md", "-20 b.md"])

    def test_hidden_rubric_read_rejected(self):
        self.events([{"type": "command_execution", "command": "cat /tmp/skill/evals/scenarios.yaml", "exit_code": 0}])
        self.assertEqual(audit(self.path, self.policy, "with_skill")["status"], "FAIL")

    def test_started_tool_without_completion_is_error(self):
        self.path.write_text(json.dumps({"type": "item.started", "item": {"id": "a", "type": "command_execution"}}) +
                             "\n" + json.dumps({"type": "turn.completed"}))
        self.assertEqual(audit(self.path, self.policy, "with_skill")["status"], "ERROR")

    def test_runtime_warning_is_recorded(self):
        self.events([{"type": "error", "message": "忽略无效的无关角色配置"}])
        report = audit(self.path, self.policy, "with_skill")
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(len(report["runtime_warnings"]), 1)


class VerdictTests(unittest.TestCase):
    def test_valid_and_missing_evidence(self):
        verdict = {"criteria": [{"index": 0, "passed": True, "evidence": "判断", "reason": "有原文支持"}]}
        self.assertTrue(check_verdict(verdict, "判断成立", 1))
        verdict["criteria"][0]["evidence"] = "伪造原文"
        with self.assertRaises(ValueError):
            check_verdict(verdict, "判断成立", 1)

    def test_duplicate_criteria_rejected(self):
        row = {"index": 0, "passed": True, "evidence": "判断", "reason": "依据"}
        with self.assertRaises(ValueError):
            check_verdict({"criteria": [row, row]}, "判断", 2)

    def test_generic_advice_fails_standard_structure(self):
        self.assertTrue(structural_errors("standard-review-complete", "应该审查创新性和实验有效性"))

    def test_errors_count_against_rate(self):
        rows = [{"case_id": "a", "configuration": "with_skill", "status": s} for s in ["PASS", "FAIL", "ERROR"]]
        report = summarize(rows)
        self.assertEqual(report["arms"]["with_skill"]["pass_rate"], 1/3)
        self.assertTrue(report["cases"][0]["flaky"])


class StateTests(unittest.TestCase):
    def setUp(self):
        self.state = {"schema_version": 1, "skill_version": state_module.VERSION,
                      "input_sha256": "a" * 64, "started_at": 1, "deadline": 100,
                      "query_limit": 2, "phase": "G1", "events": []}

    def test_budget_persists_across_serialization(self):
        for _ in range(2):
            state_module.record(self.state, {"type": "query", "detail": "合成查询"}, now=10)
        restored = json.loads(json.dumps(self.state))
        with self.assertRaises(ValueError):
            state_module.record(restored, {"type": "query", "detail": "超预算"}, now=10)

    def test_time_and_failure_stops(self):
        self.assertFalse(state_module.status(self.state, now=101)["can_query"])
        for _ in range(3):
            state_module.record(self.state, {"type": "failure", "detail": "获取失败"}, now=10)
        self.assertIn("repeated_failure", state_module.status(self.state, now=10)["stop_reasons"])

    def test_nonfinite_budget_is_rejected(self):
        self.state["deadline"] = float("nan")
        with self.assertRaises(ValueError):
            state_module.validate(self.state)

    def test_bad_checkpoint_cannot_mutate_state(self):
        old = deepcopy(self.state)
        with self.assertRaises(ValueError):
            state_module.record(self.state, {"type": "checkpoint", "phase": "G4", "decision": "继续",
                                            "next_actions": [], "open_questions": []}, now=10)
        self.assertEqual(old, self.state)

    def test_input_change_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "idea.md"
            path.write_text("新输入")
            self.assertIn("input_changed", state_module.status(self.state, now=10, input_path=path)["stop_reasons"])

    def test_atomic_roundtrip_and_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            state_module.write_atomic(path, self.state)
            self.assertEqual(json.loads(path.read_text()), self.state)
            link = Path(folder) / "link.json"
            link.symlink_to(path)
            with self.assertRaises(ValueError):
                state_module.write_atomic(link, self.state)


if __name__ == "__main__":
    unittest.main()
