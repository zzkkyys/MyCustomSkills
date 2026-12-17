# 故障排查

## 前置检查

```bash
command -v affine-mcp                 # 应输出可执行文件路径
ls -l ~/.config/affine-mcp/config     # 应存在且为 600
```

配置文件里需要 `AFFINE_BASE_URL`、认证项（`AFFINE_COOKIE` 或 `AFFINE_EMAIL`
+`AFFINE_PASSWORD`）、以及可选的 `AFFINE_WORKSPACE_ID`。**不要 cat 这个文件**——
脚本不需要你读它，`affine-mcp` 自己会读。要确认键名用：

```bash
sed 's/=.*/=<redacted>/' ~/.config/affine-mcp/config
```

## `affine-mcp closed the connection unexpectedly`

服务端启动即退出，通常是配置缺失或认证失败。单独跑一下看 stderr：

```bash
affine-mcp </dev/null
```

脚本默认吞掉 stderr（避免污染 JSON-RPC 通道），排查时才需要这样单独看。

## `timed out waiting for response id=N`

默认单次请求 180 秒。超大文件或慢网络可以调高：

```python
AffineMCP(timeout=600)
```

服务端另有 `AFFINE_BLOB_UPLOAD_TIMEOUT_MS`（默认 30000），单个 blob 上传超时受它约束。

## 偶发一次 read 失败，重跑就好

`read_doc` 返回超大响应时偶尔会读取失联。`AffineMCP.call()` 已内置 2 次重试
（指数退避），传输层抖动会自动恢复。若稳定复现而非偶发，多半是文档本身的问题
（例如响应超过 `AFFINE_BLOB_UPLOAD_RESPONSE_MAX_BYTES`），需要单独排查。

## `SIZE-MISMATCH`

服务端返回的 `size` 与本地文件字节数不一致，说明传输被截断或被改写。**不要忽略**，
该文件应重传；持续不一致要检查 `AFFINE_BLOB_UPLOAD_MAX_BYTES` 是否被调得过小。

## 图片上传成功但文档里不显示

- 确认插入的是 `image` 块且 `sourceId` **完全等于** `upload_blob` 返回的 key
  （key 可能含空格和 `@`，不要做任何转义或规范化）；
- 确认 workspace 一致——blob 是按 workspace 隔离的；
- SVG 能否渲染取决于 AFFiNE 客户端版本，无法在服务端侧验证，需在浏览器里确认。

`verify_docs.py` **帮不上这个忙**：`read_doc` 对 image 块只返回
`id`/`parentId`/`flavour`，`sourceId` 不在返回里。它只能告诉你图片块存在、位置对，
不能告诉你它指向哪个 blob。

## 占位没有被替换

用 `--dry-run` 看匹配结果。常见原因：

- 标签有歧义（多个文件同前缀）→ 报 `ambiguous`，把标签写得更完整；
- 正文里的占位被 Markdown 拆成了多个 block，正则匹配不到整段；
- 占位用了不同的括号（全角 `（）` vs 半角 `()`）→ 用 `--pattern` 指定实际写法。

## blob key 就是文件名

`upload_blob` 返回的 key 当前等于上传时的 `filename`。**不要依赖这个巧合**——
始终使用返回值，而不是自己拼文件名。同名文件重复上传会覆盖同一个 key。
