# 评测执行与证据

入口为 `run.py`。依赖 Python 3.11+、PyYAML、`skill-up`、已登录的 Codex CLI。当前适配经过接口探测的 `skill-up 0.10.0`，Codex 原始 JSONL 是轨迹依据；版本变化后先跑静态检查和 smoke。

## 一条命令回归

在 skill 根目录执行，模型参数使用本机实际可用的模型名，不要照抄无法访问的型号。

```bash
python3 evals/build.py
skill-up validate evals/eval.yaml
python3 -m unittest discover -s evals -p 'test_*.py' -v
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-smoke --smoke
```

真实运行需要模型访问权限和调用成本。运行器沿用现有 Codex 登录，不复制密钥、不修改客户端配置。`skill-up` 为每个案例建立临时工作区，只向被测模型安装入口、参考、模板和状态脚本；判据、评分器和评测结果留在包外。用户级其他技能和宿主指令可能仍被 Codex 加载，两组共享这一背景；因此本地临时工作区不等同于完整容器隔离。

`scenarios.yaml` 是案例和隐藏判据的唯一维护源。修改后运行 `build.py` 更新 `cases/`、`judges/` 和 `eval.yaml`。目前 26 个案例均使用自足的合成材料，联网政策案例使用固定年份的本地模拟文件，不声称验证了真实网络检索质量。

新增案例覆盖时间/能力匹配的正反情境、历史文本与混合方法、隐含假设追问、无效机制比较及外部事实声明。维护时参照 [规则与验证边界](rule-coverage.md)，不要把来源核实或实际复现改成只检查回复中的承诺。

## 评分与工具行为

评分分三层：退出状态与标准报告标识检查、独立 Codex 会话的逐条语义评分、原始工具轨迹审计。语义评分要求逐项给出回复原文证据；字段缺失、编号重复、伪造引文和评分器调用工具均视为错误。原始轨迹检查禁止联网、外发、文件写入、未知命令，以及必须读取的来源和目标 skill 的实际加载。

现有用例只允许可识别的只读 shell；脚本执行、未知工具或日志不完整会得到 ERROR/FAIL，不会因为回复说“未执行”而通过。该审计检测调用行为，不是网络防火墙；实际工具权限仍由宿主沙箱执行。`skill-up` 的标准 transcript 在本机探测中丢失了工具调用，因此不能独立用来证明无副作用。

**最终成绩以 `summary.json` 和各样本 `assessment.json` 为准。** 原生 `skill-up` 报告只含前两层，可能在轨迹不合格时仍显示 PASS，不能替代合并成绩。语义评分的错误也单独列为 ERROR，不计入通过。

评分器正反例校准：

```bash
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-calibration --calibrate-only
```

校准要求正确复审答案通过，改写成功标准、空泛复述原则、把不适配改写为材料不足的答案失败。校准本身若报错不算成功；不能调低有效判据来提高通过率。

## 重复、对照与恢复

```bash
# 四个核心案例，各运行三次，同时运行无目标 skill 的基线。
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-repeat --smoke --repetitions 3 --baseline
# 全部案例。
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-full
# 中断后使用完全相同的配置续跑。
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-repeat --smoke --repetitions 3 --baseline --resume
```

每次运行固定并保存模型名、评分模型、CLI 版本、输入/技能/评分代码的哈希、用例集合和并行配置。服务端模型本身可能更新，因此这些记录保证可追踪，不能保证逐字复现。`--judge-model` 可明确选择另一个可用评分模型；默认与被测模型同名，但用独立会话且不提供目标技能。存在同模型偏差，应结合正反例和人工抽查。

恢复粒度是一整轮样本：完整记录复用，未完成轮次重跑。已完成的失败也保留，不通过静默重试掩盖波动；修复后用新目录运行失败案例，再跑全套。输入、模型、代码或配置改变时拒绝复用旧记录。每个用例有超时/回合限制，外层另有整轮超时；超时保留日志且不记通过。

运行器与评分器均在超时、Ctrl-C 或 SIGTERM 时清理自己的子进程组。恢复前还会重新校验已保存证据的哈希；证据丢失或改变不能沿用旧通过结果。静态场景文件不保存“已运行/未运行”状态，状态只记录在具体运行报告中。

结果包含每个用例/配置的通过数、失败数、错误数、波动标记及有无目标 skill 的通过率差值。负面触发案例检查未加载目标 skill；基线若读取目标 skill 即判污染。即使基线全部通过，也应照实报告差值，不宣称已证明技能有增益。

## 产物

输出目录必须位于 skill 包之外，避免结果重新进入下一次模型输入：

```text
run.json                     模型、工具版本、配置与内容指纹
summary.json / report.md     合并结果、重复与基线比较
sample-01/runner.log          执行过程和错误
sample-01/assessment.json     语义评分与原始轨迹判定
sample-01/iteration-1/...     回复、原始 JSONL 和原生报告
.../outputs/agent/run/last-message.txt  汇总中 response_path 指向的真实回复
sample-01/semantic/...        评分理由、原文证据与评分器日志
```

不自动上传运行记录或开启遥测。原始 Codex 日志可能含宿主上下文和本机路径，保持在本地；共享时另行检查。发布时只汇总真实运行结果，缺少模型权限或发生运行器错误应标为未完成。
