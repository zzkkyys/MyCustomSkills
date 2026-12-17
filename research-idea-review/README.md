# Research Idea Review

**版本：1.2.0｜语言：中文优先｜用途：科研 idea 的早期立项评审**

这个 skill 将“问题价值—新颖性—可证伪假设—最小实验—阶段决策”组织成可重复执行的流程。适合从一篇论文发展新想法，也适合比较几条候选路线或复审先导实验结果。

它不预测录用，不自动把“加模块”包装成创新，也不会因初期还没有完整实验而直接否定。最终输出是有证据边界的投入建议，而不是虚假的顶会评分。

## 文件结构

```text
research-idea-review/
├── SKILL.md                       # 入口：触发条件、流程、输出与约束
├── README.md                      # 使用与安装
├── CHANGELOG.md
├── agents/openai.yaml             # 可选的界面元数据
├── references/
│   ├── review-dimensions.md        # 十维详细审查
│   ├── literature-protocol.md      # 新颖性和最接近工作核查
│   ├── venue-lenses.md             # 安全方向 / TPAMI 审查视角
│   ├── experiment-design.md        # 有区分力的最小实验
│   ├── method-adaptation.md        # 非实验与混合研究的证据适配
│   ├── capability-fit.md           # 时间、已有资产与技能/协作依赖
│   ├── opportunity-probes.md       # 隐含假设与研究机会
│   ├── speech-deepfake-example.md  # 语音深伪示例（不是事实或检索结论）
│   ├── execution.md               # 深入检索和续审协议
│   └── sources.md                  # 方法来源、格式依据、版本边界
├── assets/
│   ├── intake-template.md
│   ├── review-report-template.md
│   ├── experiment-card-template.md
│   └── search-log-template.md
├── scripts/review_state.py        # 预算检查、检查点与恢复
├── evals/                         # 可执行评测、评分器、原始轨迹审计和反向测试
│   ├── scenarios.yaml             # 合成输入与隐藏判据
│   ├── eval.yaml                  # skill-up 配置
│   ├── run.py                     # 回归、重复、基线与续跑入口
│   ├── rule-coverage.md            # 规则、验证手段与证据边界
│   └── README.md                  # 运行方法和证据边界
└── MANIFEST.sha256                 # 包内文件校验值
```

## 使用方法

在支持 Agent Skills 的工具中安装整个 `research-idea-review` 文件夹，不要只复制 `SKILL.md` 而丢失参考资料和模板。采用标准 YAML frontmatter 与 Markdown 目录结构；格式依据见 `references/sources.md` 的 S1。

本包不会自行联网或训练模型。实际执行检索、读取论文和实验分析的能力取决于调用它的 AI 工具和授权；保存到 Dropbox 不等于已经在本地工具中安装。

### Codex 本地安装

根据 2026-09-13 核查的官方文档，用户级目录为 `$HOME/.agents/skills`，项目级目录为项目中的 `.agents/skills`；CLI/IDE 可通过 `$research-idea-review` 显式调用。依据见 `references/sources.md` 的 S2。

解压后，将整个文件夹放到以下位置之一：

```text
~/.agents/skills/research-idea-review/SKILL.md
```

或在当前研究项目中：

```text
你的项目/.agents/skills/research-idea-review/SKILL.md
```

下面的命令从**包含解压后文件夹的目录**执行，遇到已有安装会停止，不覆盖旧版：

```bash
python3 - <<'PY'
from pathlib import Path
import shutil

source = Path.cwd() / 'research-idea-review'
destination = Path.home() / '.agents' / 'skills' / 'research-idea-review'
if not (source / 'SKILL.md').is_file():
    raise SystemExit('未找到源文件夹：请在包含 research-idea-review 的目录执行。')
if destination.exists() or destination.is_symlink():
    raise SystemExit(f'目标已经存在，请先检查或备份旧版：{destination}')
destination.parent.mkdir(parents=True, exist_ok=True)
shutil.copytree(source, destination)
print(f'已安装：{destination}')
PY
```

在 Codex 中检查技能是否出现；未出现时可重启后检查。其他支持该目录格式的工具，请按其当前官方说明设置安装目录，本包不假定统一安装路径。

## 可直接复制的调用示例

### 标准评审

```text
$research-idea-review
请按标准模式评审下面这个研究 idea，目标方向是 TPAMI。
先核查最接近工作，再判断核心假设和技术必要性。
请重点列出三个最影响立项的问题，以及一个最应该先做的实验。
不要给录用概率，也不要把尚未验证的解释写成事实。

灵感论文：[题名、年份、链接或本地文件]
我的 idea：[描述]
已有观察：[没有则写“尚无实验”]
资源与限制：[数据、算力、时间、允许联网范围]
```

### 快速初筛

```text
$research-idea-review
对下面的 idea 做快速初筛。最多一页：暂定决策、三项主要风险、
一个最小验证实验、新颖性核查范围。没有完整实验不作为否定理由。
[idea]
```

### 安全方向

```text
$research-idea-review
以安全研究的角度评审这个 idea，重点检查保护对象、攻击者能力、
威胁面、成功判据、现实代价，以及检测性能与实际风险之间的证据缺口。
目标场所：[名称及计划投稿年份，尚未确定可不填]
[idea 和材料]
```

### 只查新颖性

```text
$research-idea-review
本轮只审新颖性。不要只找同任务的论文，也检查同机制的异名研究、
引用链和简单替代。给出最接近工作矩阵，区分全文核查和仅摘要核查。
[idea]
```

### 根据先导结果复审

```text
$research-idea-review
按结果复审模式，对照下面的原始假设和事先判据检查实验结果。
先查协议与测量有效性，再判断支持、反证或证据不足。
不要事后把失败结果改写成预先设计的成功。
[原评审、实验配置、结果与日志]
```

不支持显式 skill 调用的环境，可让 AI 阅读 `SKILL.md` 并按需读取其引用文件；这属于使用指令文件，不代表已经完成该环境的原生技能安装。

## 按需适配

时间或人员约束影响立项时，[时间与能力匹配](references/capability-fit.md) 根据已有资产、剩余关键工作和等待依赖判断下一阶段投入，不用统一工时门槛推断研究前景。

文本、访谈、理论或混合方法研究按[研究方法适配](references/method-adaptation.md) 选择证据；不因为用了 NLP 工具就要求把主贡献改成算法。用户希望寻找更有价值的切入点时，再加载[隐含假设与研究机会](references/opportunity-probes.md)，把候选前提落实为可检验问题，保留原始研究意图。

例如：

```text
请快速评审这个访谈研究 idea，主贡献是解释性发现，不是文本分类算法。
我只有两周，但已有访谈资料和初步编码；请判断还需要什么关键证据，
给出投入上限和结果分支，不要求新增模型。
[问题、材料来源、抽样方式、已有观察与资源]
```

维护者可查看[规则验证边界](evals/rule-coverage.md)：输出自查、工具调用记录和用户待确认的资源/授权分别提供不同证据，不能互相代替。来源与适配说明见 [S8](references/sources.md)。1.2.0 的状态脚本拒绝沿用旧版本检查点，需保留历史并在新文件复核。

## 自动评测与续审

在本 skill 目录中执行以下命令。静态测试依赖 Python 3.11+ 和 PyYAML；真实评测另需 `skill-up` 与已登录的 Codex CLI。将 `YOUR_MODEL` 替换为本机可用模型，输出目录使用尚未占用的包外路径。

```bash
# 本地反向测试，不调用模型。
python3 -B -m unittest discover -s evals -p 'test_*.py' -v
# 四个核心案例的真实评测；包含语义评分和原始工具轨迹检查。
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-smoke --smoke
# 全部案例。
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-full
# 四个核心案例，重复两轮，同时运行无目标 skill 的基线。
python3 evals/run.py --model YOUR_MODEL --output /tmp/rir-repeat --smoke --repetitions 2 --baseline
```

恢复未完成运行时，在原命令后追加 `--resume`，保持模型、用例、重复次数和输出目录一致。最终成绩读取输出目录的 `summary.json`、`report.md` 与每轮 `assessment.json`；配置改变或证据缺失时，运行器拒绝复用旧成绩。超时、中断和评分错误均不会计为通过。

`evals/scenarios.yaml` 保存自足的合成案例和隐藏判据，由 `evals/build.py` 生成 skill-up 配置。使用 [评测说明](evals/README.md) 中的 `run.py` 执行、评分、检查原始工具轨迹和恢复中断；最终通过须同时满足内容与行为检查。结构校验不等于行为通过，合成测试也不代表真实领域新颖性核查已完成。

深入检索或跨轮评审可按 [执行与续审协议](references/execution.md) 保存材料哈希、来源、阶段决策和待办，并检查本轮预算。包内脚本需显式调用，不因安装 skill 自动执行；无内置 API 密钥或研究原始数据。更新时在 `CHANGELOG.md` 记录版本和修改依据。

## 验证记录

### 1.2.0

2026-09-14 使用 `gpt-6-astra`、`skill-up 0.10.0` 完成 26 个离线合成案例的全套回归，内容评分与原始工具轨迹联合结果为 **26/26 通过，0 失败、0 错误**。包含新增的 7 个案例；本地反向测试 **22/22 通过**。规则和测试对应关系见 `evals/rule-coverage.md`。

人工抽查了时间匹配的正反情境、历史文本、混合方法、研究机会与证据声明的实际回复。全套结束后修正了汇总的回复文件路径，并用同批真实产物重新合并，确认 26 个回复路径均可读取、判定不变；另更新说明与校验清单。研究指令、输入、评分判据和轨迹审计规则未在运行后改变。

本轮没有重复运行或无目标 skill 基线，不能用下方旧版对照成绩证明新增规则的增益。运行中有模型元数据刷新超时警告，但所有案例均完成；日志保留该警告。结果仅覆盖合成场景，真实检索和完整学科覆盖仍未验证。

### 1.1.0（历史结果）

2026-09-14 使用 `gpt-6-astra` 完成以下验证。实际运行记录中的 reasoning effort 为 `high`；评测入口为 `skill-up 0.10.0`。

| 检查 | 结果 |
|---|---|
| 全套合成行为回归，联合检查内容与工具轨迹 | 19/19 通过 |
| 四个核心案例重复两轮，有目标 skill | 8/8 通过 |
| 同样案例和轮数，无目标 skill | 6/8 通过 |
| 评分器正确／错误答案校准 | 4/4 符合预期 |
| 本地反向测试，包含超时与 SIGTERM 清理 | 22/22 通过 |
| 中断清理修正后的端到端检查 | 1/1 通过 |

两轮对照结果一致，差异集中在标准报告的结构完整性；不能据此证明科学判断普遍更准确。全套与重复对照完成后，另补了评测进程清理和说明，研究规则、案例输入、语义判据及轨迹规则未改变；修正后重新通过本地测试和一次真实端到端检查。本表记录该次验证，后续版本变更应产生新的运行记录。

测试采用离线合成来源，尚未验证真实文献检索的召回率、原文获取稳定性或真实会议政策获取质量。原始运行证据保存在本地，包含宿主上下文的日志未纳入仓库。
