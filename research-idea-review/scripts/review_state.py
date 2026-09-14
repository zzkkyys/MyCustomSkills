#!/usr/bin/env python3
"""保存研究评审检查点；仅使用标准库。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import math
from pathlib import Path
import tempfile
import time

VERSION = "1.1.0"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_atomic(path, data):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("状态文件不能是符号链接")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".review-state-", delete=False) as handle:
        temp = Path(handle.name)
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def validate(state):
    if state.get("schema_version") != 1 or state.get("skill_version") != VERSION:
        raise ValueError("状态版本不兼容，需复核后开始新一轮")
    if not isinstance(state.get("events"), list):
        raise ValueError("缺少事件记录")
    if state.get("phase") not in ("G1", "G2", "G3"):
        raise ValueError("阶段必须是 G1/G2/G3")
    for key in ("query_limit", "deadline", "started_at"):
        if (not isinstance(state.get(key), (int, float)) or isinstance(state[key], bool)
                or not math.isfinite(state[key]) or state[key] <= 0):
            raise ValueError(f"无效字段：{key}")
    if type(state["query_limit"]) is not int:
        raise ValueError("查询上限必须是整数")
    if not isinstance(state.get("input_sha256"), str) or len(state["input_sha256"]) != 64:
        raise ValueError("缺少输入哈希")


def status(state, now=None, input_path=None):
    validate(state)
    now = time.time() if now is None else now
    failures = 0
    queries = 0
    for event in state["events"]:
        if event["type"] == "query":
            queries += 1
        elif event["type"] == "failure":
            failures += 1
        elif event["type"] == "success":
            failures = 0
    reasons = []
    if queries >= state["query_limit"]:
        reasons.append("query_budget_exhausted")
    if now >= state["deadline"]:
        reasons.append("time_budget_exhausted")
    if failures >= 3:
        reasons.append("repeated_failure")
    if input_path and digest(input_path) != state["input_sha256"]:
        reasons.append("input_changed")
    return {"can_query": not reasons, "stop_reasons": reasons,
            "queries_used": queries, "phase": state["phase"],
            "decision": state.get("decision"), "next_actions": state.get("next_actions", []),
            "open_questions": state.get("open_questions", [])}


def record(state, event, now=None):
    validate(state)
    now = time.time() if now is None else now
    kind = event.get("type")
    fields = {"query": ["detail"], "success": ["detail"], "failure": ["detail"],
              "source": ["id", "uri", "read_scope", "location", "summary"],
              "checkpoint": ["phase", "decision", "next_actions", "open_questions"]}
    if kind not in fields:
        raise ValueError("未知事件类型")
    for key in fields[kind]:
        value = event.get(key)
        if key in ("next_actions", "open_questions"):
            if not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() for v in value):
                raise ValueError(f"{key} 必须是文本列表")
        elif not isinstance(value, str) or not value.strip():
            raise ValueError(f"缺少事件字段：{key}")
    if kind == "query" and not status(state, now)["can_query"]:
        raise ValueError("查询预算或连续失败限制已达到，需结束当前获取轮次")
    if kind == "checkpoint":
        if event["phase"] not in ("G1", "G2", "G3"):
            raise ValueError("阶段必须是 G1/G2/G3")
        state.update({key: event[key] for key in fields[kind]})
    state["events"].append({key: event[key] for key in ["type", *fields[kind]]} | {"at": now})
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--state", required=True, type=Path)
    init.add_argument("--input", required=True, type=Path)
    init.add_argument("--queries", type=int, default=12)
    init.add_argument("--minutes", type=float, default=30)
    update = sub.add_parser("record")
    update.add_argument("--state", required=True, type=Path)
    update.add_argument("--event", required=True, type=Path)
    show = sub.add_parser("status")
    show.add_argument("--state", required=True, type=Path)
    show.add_argument("--input", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "init":
            if args.state.exists() or args.state.is_symlink():
                raise ValueError("状态已存在，不覆盖旧轮次")
            if args.queries <= 0 or not 0 < args.minutes < float("inf"):
                raise ValueError("预算必须为有限正数")
            now = time.time()
            state = {"schema_version": 1, "skill_version": VERSION,
                     "input_sha256": digest(args.input), "started_at": now,
                     "deadline": now + args.minutes * 60, "query_limit": args.queries,
                     "phase": "G1", "events": []}
            write_atomic(args.state, state)
        else:
            state = json.loads(args.state.read_text())
            validate(state)
            if args.command == "record":
                state = record(state, json.loads(args.event.read_text()))
                write_atomic(args.state, state)
        result = status(state, input_path=getattr(args, "input", None))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["can_query"] else 2
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
