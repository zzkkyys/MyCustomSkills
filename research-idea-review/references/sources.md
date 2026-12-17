# 来源与版本边界

本 skill 的十维框架、三阶段决策和输出模板基于本次用户对话整理，属于研究工作建议，不是任何机构认证的评价标准。下列一手来源用于格式、安装与少量研究实践/投稿范围依据。

**网页核查日期：2026-09-13。** 只使用已核查内容；未来执行时，涉及当前规则、范围或软件行为应重新核查。

## S1｜Agent Skills 格式

Agent Skills — Specification。
地址：`https://agentskills.io/specification`

支持：以包含 YAML frontmatter 的 SKILL.md 为入口，必填 name、description，以及按需加载参考文件的组织形式。本包使用该结构；结构符合规范不等于所有运行器都已实测兼容。

## S2｜本地使用与可选界面元数据

OpenAI — Build skills。
入口：`https://developers.openai.com/codex/skills`
核查时重定向：`https://learn.chatgpt.com/docs/build-skills`

支持：Codex 用户/项目级技能目录、CLI/IDE 显式引用形式、可选 agents/openai.yaml。README 的本地安装段按这些说明编写；未在用户设备实际安装或测试。

## S3｜学习型安全研究的设计和评估

Daniel Arp 等，Dos and Don'ts of Machine Learning in Computer Security，USENIX Security 2022，3971–3988。
地址：`https://www.usenix.org/conference/usenixsecurity22/presentation/arp`

已核查官方摘要与书目信息。该研究讨论学习型安全系统设计、实现和评估中的陷阱，以及它们导致不现实性能与错误解释的风险。这里未重新分析其 PDF，不把本 skill 的全部具体检查项归为该论文结论。

## S4｜研究立项的价值、风险与阶段检验

DARPA — The Heilmeier Catechism。
地址：`https://www.darpa.mil/about/heilmeier-catechism`

支持：立项时同时考虑研究目标、现有局限、新意、影响、风险、成本、时间与阶段检验。skill 将这些思想转化为早期研究投入建议，不照搬成资助评分。

## S5｜安全研究范围示例

USENIX Security '26 Call for Papers。
地址：`https://www.usenix.org/conference/usenixsecurity26/call-for-papers`

已核查 Symposium Topics、Submitting ML Work to USENIX Security 等段落。支持系统安全相关性和威胁模型的审查视角。**这是 2026 年页面，不代表以后年度的当前要求。**

## S6｜安全研究价值与创新示例

ACM CCS 2026 Call for Papers。
地址：`https://www.sigsac.org/ccs/CCS2026/call-for/call-for-papers.html`

支持对实际安全/隐私问题的重要性、新意与研究执行质量的关注。**仅作该年度说明参考，不外推为所有场所规则。**

## S7｜TPAMI 范围

IEEE Computer Society — Call for Papers: IEEE Transactions on Pattern Analysis and Machine Intelligence。
地址：`https://www.computer.org/digital-library/journals/tp/cfp-ieee-pattern-analysis-machine-intelligence`

已核查官方页面的 Scope/期刊范围说明，支持模式分析、识别、计算机视觉及相关机器学习这一范围表述。这里只使用范围说明，不使用页面中的排名、费用或其他投稿细节。

## S8｜研究者匹配、方法适配与机会追问

HKUSTDial — Supervisor-Skills / idea-evaluator，主文件标注 CC-BY-4.0。
[项目主文件](https://github.com/HKUSTDial/Supervisor-Skills/blob/main/skills/idea-evaluator/SKILL.md)；[许可说明](https://creativecommons.org/licenses/by/4.0/)。

2026-09-14 核查主文件及 `references/` 下的 `lifecycle-capability-matching.md`、`domain-evaluation-frameworks.md`、`paradigm-shift-probe.md` 和 `fatal-flaws.md`。

1.2.0 参考其研究者与任务匹配、按研究方法适配、隐含假设追问和区分检查可验证程度的思路，以独立表述改写。对应本包的 capability-fit、method-adaptation、opportunity-probes 与 evals/rule-coverage；这些规则是本包的适配，不代表原作者认可或实证验证。

未采用原文的五维数值评分、录用式裁决、固定研究生命周期/工时门槛，以及输给基线即否决的规则。本包保留证据有效性检查、非实验贡献适配和阶段投入决策。

## 内容使用说明

资源文件中的建议采用独立表述，不包含论文长篇摘录。语音示例为教学假设，既非检索发现，也非已验证规律。具体研究的事实必须重新回到该研究原文、数据或实际实验记录。
