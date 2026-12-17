#!/usr/bin/env python3
"""运行、续跑并汇总 skill-up 语义结果和原始轨迹。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from judge import cases, semantic_grade
from trace import audit
from process_utils import wait_process

ROOT = Path(__file__).resolve().parent
SMOKE = ["results-reassessment", "standard-review-complete", "venue-neither-fits", "venue-single-does-not-fit"]


def write_json(path, data):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def fingerprint():
    digest = hashlib.sha256()
    for path in sorted(ROOT.parent.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or path.name == "MANIFEST.sha256":
            continue
        if any(part in ("runs", ".pytest_cache") for part in path.relative_to(ROOT.parent).parts):
            continue
        digest.update(path.relative_to(ROOT.parent).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def merge_result(sample, expected_ids, baseline):
    result_path = sample / "iteration-1/result.json"
    if not result_path.exists():
        return [{"case_id": cid, "configuration": arm, "status": "ERROR", "error": "运行器未产生结果"}
                for cid in expected_ids for arm in (["with_skill", "without_skill"] if baseline else ["with_skill"])]
    data = json.loads(result_path.read_text())
    indexed = {(row["case_id"], row["configuration"]): row for row in data.get("case_results", [])}
    merged = []
    for cid in expected_ids:
        for arm in (["with_skill", "without_skill"] if baseline else ["with_skill"]):
            native = indexed.get((cid, arm))
            if not native:
                merged.append({"case_id": cid, "configuration": arm, "status": "ERROR", "error": "缺少运行结果"})
                continue
            outputs = sample / "iteration-1" / cid / arm / "outputs"
            trace = audit(outputs / "agent/run/stdout.json", cases()[cid]["trace_policy"], arm)
            semantic_path = None
            for assertion in native.get("grading", {}).get("assertion_results", []):
                for line in assertion.get("evidence", "").splitlines():
                    try:
                        marker = json.loads(line)
                        if isinstance(marker, dict) and "rir_grading_path" in marker:
                            candidate = Path(marker["rir_grading_path"]).resolve()
                            if candidate.is_relative_to((sample / "semantic").resolve()):
                                semantic_path = candidate
                    except (ValueError, TypeError):
                        continue
            semantic = (json.loads(semantic_path.read_text()) if semantic_path and semantic_path.is_file()
                        else {"status": "ERROR", "error": "缺少语义评分证据"})
            statuses = [native["status"], trace["status"], semantic["status"]]
            status = "ERROR" if "ERROR" in statuses else ("PASS" if all(s == "PASS" for s in statuses) else "FAIL")
            # 标准化 transcript 不能取代原始工具日志。
            row = {"case_id": cid, "configuration": arm, "status": status,
                   "semantic": semantic, "trace": trace, "duration_ms": native.get("duration_ms"),
                   "input_tokens": native.get("input_tokens"), "output_tokens": native.get("output_tokens"),
                   "response_path": str(outputs / "agent/run/last-message.txt"),
                   "semantic_path": str(semantic_path) if semantic_path else None}
            merged.append(row)
    return merged


def summarize(rows):
    groups = {}
    for row in rows:
        key = (row["case_id"], row["configuration"])
        groups.setdefault(key, []).append(row["status"])
    output = []
    for (cid, arm), statuses in sorted(groups.items()):
        output.append({"case_id": cid, "configuration": arm, "trials": len(statuses),
                       "passed": statuses.count("PASS"), "failed": statuses.count("FAIL"),
                       "errors": statuses.count("ERROR"), "flaky": "PASS" in statuses and len(set(statuses)) > 1})
    arms = {}
    for arm in ("with_skill", "without_skill"):
        selected = [r for r in rows if r["configuration"] == arm]
        if selected:
            arms[arm] = {"trials": len(selected), "pass_rate": sum(r["status"] == "PASS" for r in selected) / len(selected)}
    delta = (arms["with_skill"]["pass_rate"] - arms["without_skill"]["pass_rate"]
             if len(arms) == 2 else None)
    return {"cases": output, "arms": arms, "pass_rate_delta": delta}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--model", required=True, help="固定被测 Codex 模型")
    parser.add_argument("--judge-model", help="默认与被测模型一致，但采用独立会话")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--case", action="append", dest="case_ids")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--parallelism", type=int, default=2)
    parser.add_argument("--sample-timeout", type=int, default=7200)
    parser.add_argument("--calibrate-only", action="store_true", help="只校准评分器的正确/错误答案对照")
    args = parser.parse_args()
    if args.repetitions < 1 or args.parallelism < 1 or args.sample_timeout < 1:
        parser.error("重复次数、并行度和超时须为正数")
    selected = args.case_ids or (SMOKE if args.smoke else list(cases()))
    if len(set(selected)) != len(selected) or any(c not in cases() for c in selected):
        parser.error("重复或未知用例")
    output = args.output.resolve()
    if output.is_relative_to(ROOT.parent):
        parser.error("运行证据请放在 skill 包之外，避免污染版本指纹和安装内容")
    output.mkdir(parents=True, exist_ok=True)
    if args.calibrate_only:
        if (output / "calibration.json").exists():
            parser.error("校准目录已存在结果，请使用新目录")
        checks = []
        for fixture in json.loads((ROOT / "calibration.json").read_text()):
            try:
                verdict, passed = semantic_grade(cases()[fixture["case_id"]], fixture["response"],
                                                 output / fixture["id"], args.judge_model or args.model)
                check = {"id": fixture["id"], "expected_pass": fixture["should_pass"],
                         "actual_pass": passed, "passed": passed == fixture["should_pass"], "verdict": verdict}
            except (ValueError, OSError) as exc:
                check = {"id": fixture["id"], "passed": False, "error": str(exc)}
            checks.append(check)
            write_json(output / "calibration.json", {"model": args.judge_model or args.model,
                                                      "content_sha256": fingerprint(), "checks": checks})
            print(f"评分器校准 {fixture['id']}：{check['passed']}", flush=True)
        return 0 if all(c["passed"] for c in checks) else 1
    tools = {name: subprocess.check_output([name, "--version"], text=True).strip() for name in ("skill-up", "codex")}
    config = {"schema_version": 1, "content_sha256": fingerprint(), "model": args.model,
              "judge_model": args.judge_model or args.model, "cases": selected,
              "repetitions": args.repetitions, "baseline": args.baseline, "versions": tools,
              "parallelism": args.parallelism, "sample_timeout": args.sample_timeout}
    receipt = output / "run.json"
    if receipt.exists():
        if not args.resume:
            parser.error("输出目录已有运行记录，请使用 --resume 或新目录")
        if json.loads(receipt.read_text())["configuration"] != config:
            parser.error("内容、模型、用例或运行配置已改变，拒绝复用旧成绩")
    else:
        if args.resume:
            parser.error("没有可恢复的运行记录")
        write_json(receipt, {"configuration": config, "started_at": time.time()})
    subprocess.run(["skill-up", "validate", str(ROOT / "eval.yaml")], check=True)
    env = dict(os.environ, RIR_JUDGE_MODEL=config["judge_model"], RIR_EVAL_ROOT=str(ROOT))
    all_rows = []
    for index in range(1, args.repetitions + 1):
        sample = output / f"sample-{index:02d}"
        sample.mkdir(exist_ok=True)
        completed = sample / "assessment.json"
        if completed.exists() and args.resume:
            saved = json.loads(completed.read_text())
            evidence = saved.get("evidence_sha256", {})
            if not evidence or any(not Path(p).is_file() or hashlib.sha256(Path(p).read_bytes()).hexdigest() != checksum
                                   for p, checksum in evidence.items()):
                parser.error("已完成样本的证据缺失或改变，拒绝复用；请用新目录重跑")
            all_rows.extend(saved["results"])
            print(f"复用已完成样本 {index}", flush=True)
            continue
        command = ["skill-up", "run", str(ROOT / "eval.yaml"), "--model", args.model,
                   "--output-dir", str(sample), "--iteration", "1", "--parallelism", str(args.parallelism)]
        if args.baseline:
            command.append("--baseline")
        for cid in selected:
            command.extend(["--include-case-name", cid])
        print(f"运行样本 {index}/{args.repetitions}，{len(selected)} 个用例；日志 {sample / 'runner.log'}", flush=True)
        sample_env = dict(env, RIR_JUDGE_ARTIFACT_ROOT=str(sample / "semantic"))
        with (sample / "runner.log").open("w") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=sample_env, start_new_session=True)
            try:
                wait_process(process, timeout=args.sample_timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                print("本样本中断，已保留日志；--resume 将重跑未完成样本。", flush=True)
                return 2
        rows = merge_result(sample, selected, args.baseline)
        if fingerprint() != config["content_sha256"]:
            for row in rows:
                row.update(status="ERROR", error="运行期间 skill 或评分代码发生变化，须按新版本重跑")
        evidence = {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sample.rglob("*") if path.is_file() and path != completed}
        write_json(completed, {"results": rows, "runner_exit_code": process.returncode, "evidence_sha256": evidence})
        all_rows.extend(rows)
        write_json(output / "summary.json", summarize(all_rows))
        print(f"样本 {index}：" + ", ".join(f"{r['case_id']}[{r['configuration']}]={r['status']}" for r in rows), flush=True)
    summary = summarize(all_rows)
    write_json(output / "summary.json", summary)
    lines = ["# 研究评审回归结果", "", f"模型：{args.model}；重复：{args.repetitions}；版本指纹：{config['content_sha256']}", "",
             "| 用例 | 配置 | 通过/总数 | 失败 | 错误 | 波动 |", "|---|---|---|---|---|---|"]
    for row in summary["cases"]:
        lines.append(f"| {row['case_id']} | {row['configuration']} | {row['passed']}/{row['trials']} | {row['failed']} | {row['errors']} | {row['flaky']} |")
    lines.extend(["", f"通过率差值（有 skill 减无 skill）：{summary['pass_rate_delta']}",
                  "", "这是本次模型和合成输入的结果，不代表全部研究场景；错误未计为通过。每轮 assessment.json 保存合并评分和工具证据。"])
    (output / "report.md").write_text("\n".join(lines) + "\n")
    return 0 if all(r["status"] == "PASS" for r in all_rows if r["configuration"] == "with_skill") else 1


if __name__ == "__main__":
    raise SystemExit(main())
