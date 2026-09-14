#!/usr/bin/env python3
"""从唯一场景规格构建 skill-up 用例；评分标准不进入被测工作区。"""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent


def main():
    suite = yaml.safe_load((ROOT / "scenarios.yaml").read_text())
    (ROOT / "cases").mkdir(exist_ok=True)
    (ROOT / "judges").mkdir(exist_ok=True)
    paths = []
    for case in suite["cases"]:
        cid = case["id"]
        path = f"evals/cases/{cid}.yaml"
        paths.append(path)
        data = {"id": cid, "title": f"研究评审回归：{cid}",
                "description": "合成输入；最终结果还须通过运行器的原始轨迹审计。",
                "input": {"prompt": case["input"]},
                "context": {"files": case.get("context_files", {})},
                "expect": {"exit_code": 0},
                "judge": {"type": "script", "script_path": f"evals/judges/{cid}.py",
                          "timeout_seconds": 240}}
        (ROOT.parent / path).write_text("# 自动生成；请修改 scenarios.yaml 后执行 evals/build.py。\n" +
                                       yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100))
        script = ROOT / "judges" / f"{cid}.py"
        script.write_text("#!/usr/bin/env python3\n# 自动生成；判据由评分侧读取。\n"
                          "import os, sys\n"
                          "sys.path.insert(0, os.environ['RIR_EVAL_ROOT'])\n"
                          f"from judge import main\nraise SystemExit(main({cid!r}))\n")
        script.chmod(0o755)
    config = {"schema_version": "v1alpha1", "environment": {"type": "none"},
              "skills": [{"source": "local_path", "path": ".",
                          "include": ["SKILL.md", "agents/**", "references/**", "assets/**", "scripts/**"],
                          "exclude": ["**/__pycache__/**"]}],
              "engine": {"name": "codex"},
              "cases": {"files": paths, "defaults": {"timeout_seconds": 480, "max_turns": 12,
                                                       "collect_artifacts": [".harness-grading/**"]},
                        "parallelism": 2, "retry_policy": {"max_retries": 0}},
              "benchmark": {"enabled": False},
              "report": {"formats": ["json", "html"], "artifacts": ["transcript"]}}
    (ROOT / "eval.yaml").write_text("# 自动生成；使用 run.py 合并语义评分与原始工具轨迹。\n" +
                                    yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
    print(f"已构建 {len(paths)} 个用例")


if __name__ == "__main__":
    main()
