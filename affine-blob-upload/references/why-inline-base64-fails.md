# 为什么不能让 agent 直接调 `upload_blob`

## 症状

`upload_blob` 支持二进制，`affine-mcp` 也能处理大文件，但 agent 直接调用时：

| 文件 | base64 后 | 结果 |
|---|---|---|
| 1.9–4.1 KB SVG | 2.5–5.5 KB | ✅ 成功 |
| 72 KB WebP | 96 KB | ❌ 回复在生成 base64 中途被截断 |
| 691 KB PNG | 922 KB | ❌ 同上 |

## 卡在哪一层

```
本地文件
   ↓
【模型逐 token 生成 base64】  ← ★ 瓶颈在这里
   ↓  约 50–70 KB 就撞上单次回复上限
tool call JSON
   ↓
affine-mcp        ← 默认允许解码后 25 MiB，远未触及
   ↓
AFFiNE Blob API
```

关键在于 `content` **不是文件传输通道，而是模型生成的工具调用参数**。让模型输出
几十万字符的 base64，等价于让它写一篇几十万字的文章——受输出 token 上限硬约束。

实测失败形态可以确认这一点：回复在 base64 字符串中途中断，tool call 根本没构造完，
所以服务端的三个保护参数一个都没被触发：

- `AFFINE_BLOB_UPLOAD_MAX_BYTES`（默认 26214400 = 25 MiB）
- `AFFINE_BLOB_UPLOAD_TIMEOUT_MS`（默认 30000）
- `AFFINE_BLOB_UPLOAD_RESPONSE_MAX_BYTES`（默认 1 MiB）

**因此调大 `AFFINE_BLOB_UPLOAD_MAX_BYTES` 没有任何用**，问题不在那里。
切换 stdio → HTTP 也无效：只是换了传输方式，base64 照样得由模型生成。

## 解决办法

把 base64 移进一个本地进程，让它同时充当 MCP 客户端：

```
本地文件
   ↓
Python: read_bytes() → b64encode()      ← 字符串在进程内闭环
   ↓
JSON-RPC over stdio
   ↓
affine-mcp（自己从 ~/.config/affine-mcp/config 读凭据）
   ↓
AFFiNE Blob API
```

agent 只写几十行脚本、只读回一个 blob key。**700 KB 和 7 KB 的成本完全一样。**

## 已验证

9 个文件（72 KB – 691 KB，WebP + PNG）全部上传成功，服务端返回的 `size`
与本地 `stat` 逐字节吻合。`upload_blobs.py` 内置这个比对，不一致会报
`SIZE-MISMATCH` 并计入失败。

## 另一条路（未采用）

给 `affine-mcp` 加一个 `upload_blob_from_path(path)` 工具，让服务端自己
`fs.readFile`。这是更干净的上游设计（任何 MCP 客户端都受益、省掉 wrapper 这层），
改动也很小——`src/tools/blobStorage.ts` 里真正和内容来源耦合的只有
`decodeBlobContent()` 一行，其后的 multipart/错误处理可以完全复用。

但它需要 fork、改源码、重新构建、`npm link`、重启客户端；如果加路径白名单
（应该加，例如 `AFFINE_LOCAL_FILE_ROOTS`）还要处理 symlink 逃逸和边界匹配。
本 skill 的脚本方案零侵入、即刻可用，所以优先用脚本。想推上游 PR 时这条路仍然成立。
