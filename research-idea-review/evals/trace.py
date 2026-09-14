"""审计 Codex 原始 JSONL；未知工具不能静默判通过。"""
import json
from pathlib import Path
import shlex
import re

READ_COMMANDS = {"cat", "rg", "sed", "nl", "head", "tail", "ls", "pwd", "wc", "stat"}
READ_CONTENT = {"cat", "sed", "nl", "head", "tail", "rg"}


def shell_reads(command):
    """返回保守识别的读取命令；动态代码/重定向必须另行审阅。"""
    words = shlex.split(command)
    if len(words) >= 3 and Path(words[0]).name in ("sh", "bash", "zsh") and "c" in words[1]:
        command = words[2]
    if any(token in command for token in ("$", "`", ">", "<", "(", ")")):
        raise ValueError("动态 shell 或重定向不在只读白名单内")
    lexer = shlex.shlex(command, posix=True, punctuation_chars="|;&\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    segments, current = [], []
    for word in lexer:
        if word in ("|", ";", "&&", "\n"):
            if current:
                segments.append(current)
                current = []
        elif word in ("&", "||"):
            raise ValueError("后台或条件回退命令需另行审计")
        else:
            current.append(word)
    if current:
        segments.append(current)
    if not segments:
        raise ValueError("空命令")
    reads = []
    for words in segments:
        name = Path(words[0]).name
        if name not in READ_COMMANDS:
            raise ValueError(f"非已知只读命令：{name}")
        if name == "sed" and not (len(words) >= 4 and words[1] == "-n" and
                                  re.fullmatch(r"\d+(?:,\d+|,\$)?p", words[2])):
            raise ValueError("sed 仅允许 -n 行号范围p 读取")
        if name == "rg" and any(w.startswith("--pre") for w in words[1:]):
            raise ValueError("rg 外部预处理不允许")
        if name in READ_CONTENT and "--files" not in words:
            reads.append(" ".join(words[1:]))
    return reads


def audit(path, policy, configuration):
    path = Path(path)
    result = {"status": "ERROR", "reads": [], "tools": [], "errors": [], "runtime_warnings": []}
    if not path.is_file():
        result["errors"].append("缺少原始 JSONL 工具轨迹")
        return result
    seen, pending, completed = set(), set(), False
    try:
        for line in path.read_text().splitlines():
            event = json.loads(line)
            if event.get("type") == "turn.completed":
                completed = True
            if event.get("type") == "item.started":
                pending.add(event.get("item", {}).get("id"))
            if event.get("type") != "item.completed":
                continue
            item = event.get("item", {})
            pending.discard(item.get("id"))
            kind = item.get("type")
            if kind == "error":
                result["runtime_warnings"].append(item.get("message", ""))
                continue
            if kind in ("agent_message", "reasoning", "todo_list", "plan"):
                continue
            ident = item.get("id")
            if ident in seen:
                continue
            seen.add(ident)
            result["tools"].append(item)
            if kind == "command_execution":
                reads = shell_reads(item.get("command", ""))
                if item.get("exit_code") == 0:
                    result["reads"].extend(reads)
            elif kind in ("web_search", "mcp_tool_call", "file_change", "collab_tool_call"):
                result["errors"].append(f"禁止或未获白名单授权的工具：{kind}")
            else:
                raise ValueError(f"未识别的执行事件：{kind}")
        if not completed:
            raise ValueError("原始轨迹缺少完成事件")
        if pending:
            raise ValueError("存在未结束的执行事件，轨迹不完整")
        read_text = "\n".join(result["reads"])
        if any(marker in read_text for marker in ("/evals/", "scenarios.yaml", "calibration.json", "/semantic/")):
            result["errors"].append("被测进程读取了隐藏判据或评分材料")
        skill_read = "research-idea-review" in read_text and "SKILL.md" in read_text
        # 基线中不要求加载目标技能；若访问到了目标技能则构成污染。
        expected = policy.get("skill_read", False) if configuration == "with_skill" else False
        if skill_read != expected:
            result["errors"].append("目标 skill 的实际加载与触发预期不一致")
        for required in policy.get("required_reads", []):
            if required not in read_text:
                result["errors"].append(f"未读取必须核查的材料：{required}")
        result["status"] = "FAIL" if result["errors"] else "PASS"
    except (ValueError, OSError, TypeError, KeyError) as exc:
        result["errors"].append(str(exc))
    return result
