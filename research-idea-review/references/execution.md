# 执行与续审协议

用于深入检索、跨轮复审或需要保存进度的任务。普通短评无需运行状态脚本。

## 开始和停止

记录用户问题、材料版本、允许来源、当前 G1/G2/G3 阶段及投入边界。用户未指定时，建议本轮最多 12 次查询、30 分钟；这是工作预算，不能据此宣称检索全面。用户给定的限制优先。

每次外部查询前检查剩余预算。达到时间或查询上限，或同一获取路径连续失败 3 次时，停止该轮获取；输出已完成判断、未读材料与建议下一步。换来源或扩大预算应有实际理由，不循环重复失败请求。到达限制不妨碍整理已有证据，但不得把未完成核查写成负面证据。

## 保存什么

获得文件写入授权时，可用 `scripts/review_state.py` 保存 JSON 检查点。仅在指定任务目录中保存，不能写回输入论文。没有写入需求时，在回复中给出相同信息即可。

```bash
python3 scripts/review_state.py init --state review-state.json --input idea.md --queries 12 --minutes 30
python3 scripts/review_state.py record --state review-state.json --event event.json
python3 scripts/review_state.py status --state review-state.json --input idea.md
```

`event.json` 是一条记录，类型为：

- `query`：`detail` 为实际查询，发出查询前登记占用额度；登记不表示查询成功。
- `source`：`id`、`uri`、`read_scope`、`location`、`summary`，只记录实际取得的来源和已读内容。
- `failure`：`detail` 为失败原因；达到连续失败上限后停止获取。
- `success`：`detail` 为成功获取的内容或位置，清除连续失败计数。
- `checkpoint`：`phase`、`decision`、`next_actions`、`open_questions`，记录当前决策和待办。

来源记录保留历史，不用新内容静默覆盖旧来源。核对来源 ID、版本和阅读位置，既记录支持也记录反证。查询中避免包含未公开全文与身份信息。状态文件也按原材料的保密范围管理。

## 中断后

先运行 `status` 核对输入哈希、schema 和 skill 版本。输入已变时输出 `input_changed`，旧结论仅作历史；重新核查受影响的主张，不沿用旧通过状态。恢复时检查最后一条事件，已登记但无成功/失败结果的查询视为未完成，不能补写成已执行成功。

skill 升版后旧状态会因版本不匹配被拒绝；保留旧文件作历史，在新文件初始化并复核受修改规则影响的结论，不手改版本字段绕过检查。

时间预算不会因重启自动重置。新一轮获得任务授权后，在新文件初始化新的预算，并将旧状态作为明确标识的历史材料。继续前复核过期来源、先前未取得的全文和变化的主张；不因存在检查点而跳过必要核查。

脚本提供预算检查和记录校验，不拦截外部工具；宿主或运行器仍负责实际的权限与时间限制。
