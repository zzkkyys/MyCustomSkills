---
name: affine-blob-upload
description: "把本地图片、附件等二进制文件上传到 AFFiNE 并插入文档，绕开『agent 直接调 upload_blob 会因 base64 撑爆单次回复』的限制——base64 在 Python 进程内闭环，700 KB 与 7 KB 成本相同。也覆盖 Obsidian→AFFiNE 批量迁移：两趟建档、[[wikilink]] 转原生文档链接、callout/frontmatter/dataviewjs 降级、图片占位回填与收尾校验。当用户说『把图片传到 AFFiNE』『upload_blob 失败/被截断』『AFFiNE 图片显示不出来』『把 Obsidian 笔记搬到 AFFiNE』『笔记互链要保留』时适用。不用于 AFFiNE 纯文本编辑或 affine-mcp 的安装配置。"
---

# AFFiNE 本地文件上传与笔记迁移

## 核心约束（先读这条）

`upload_blob` 的 `content` 是**模型生成的工具调用参数**，不是文件传输通道。让 agent
直接调用意味着要逐 token 生成整个 base64，约 50–70 KB 就会撞上单次回复上限、
在字符串中途被截断。

**不要尝试自己拼 base64 传大文件，也不要去调 `AFFINE_BLOB_UPLOAD_MAX_BYTES`**
（默认 25 MiB，根本没碰到）。改用本 skill 的脚本：base64 在 Python 进程内产生和消费，
文件大小不再消耗上下文。详见 `references/why-inline-base64-fails.md`。

## 前置条件

```bash
command -v affine-mcp                 # 可执行
ls -l ~/.config/affine-mcp/config     # 存在，600
```

凭据由 `affine-mcp` 自己读取。**脚本和 agent 都不需要、也不应读取或打印这个文件。**
确认键名用 `sed 's/=.*/=<redacted>/' ~/.config/affine-mcp/config`。

## 只传几个文件

```bash
python3 scripts/upload_blobs.py FILE... [--workspace WS] [--json keys.json]
python3 scripts/upload_blobs.py --dir ./images --glob '*.png' --glob '*.webp'
```

`--workspace` 省略时取 `AFFINE_WORKSPACE_ID` 或配置文件里的值。输出每个文件的
blob key，并比对本地字节数与服务端返回的 `size`，不一致报 `SIZE-MISMATCH` 并计失败。

拿到 key 后插入文档（可以直接用 MCP 工具，不涉及大 payload）：

```
append_block(docId, type="image", sourceId="<返回的 key>", size=<字节数>,
             placement={"afterBlockId": "<某个块 id>"})
```

`sourceId` 必须与返回的 key **完全一致**（可能含空格和 `@`，不要转义）。

## 批量迁移笔记

完整流程见 `references/obsidian-to-affine.md`。骨架：

1. **第一趟**：`create_doc` 把全部笔记建成空文档，记下 `标题 → docId`。
   （互链需要 docId，一趟做会指向尚不存在的文档。）
2. **第二趟**：逐篇灌正文。`[[X]]` 写成 `[文字](LinkedPage:目标docId)`；
   图片位置留占位段落 `*（图片未迁移：文件名）*`。
3. **上传图片**：`upload_blobs.py --dir ./images`
4. **回填占位**：

   ```bash
   python3 scripts/attach_images.py --doc DOCID --dir ./images --dry-run   # 先看
   python3 scripts/attach_images.py --doc DOCID --dir ./images             # 再做
   ```

5. **校验**：

   ```bash
   python3 scripts/verify_docs.py --doc D1 --doc D2 ...
   ```

   把本批**全部** docId 都传进去，否则指向未列出文档的链接会被误报为 dangling。

   **这一步验证不了图片指向哪个 blob**：`read_doc` 对 image 块只返回
   `id`/`parentId`/`flavour`，不暴露 `sourceId`。能确认图片块在正确位置，
   不能确认它指向的 blob 存在。渲染要在浏览器里看。

## 容易踩的三个坑

- **原生链接不保留自定义显示名**。AFFiNE 引用永远渲染目标文档的当前标题，
  `[[X|显示名]]` 的显示名会被丢弃。若显示名才是真标题，用 `update_doc_title`
  改目标文档，而不是退回普通链接。
- **Markdown 里的 `![]()` 会变成 bookmark 块而非图片**，本地图和外链图都一样。
  根因是 `affine:image` 只认 `sourceId`（blob key），**AFFiNE 没有 URL 图片块**。
  本地图走"占位 → 上传 → 回填"；外链图要先 `curl` 下来再走同一条路。
  且 `read_doc` 不暴露 bookmark 的 url，**降级的和有意建的书签分辨不出来**，
  `verify_docs.py` 只能报数量供人工核对。
- **`add_organize_link` 要串行调用**。它默认 append-after-last，并行会产生相同
  index、侧边栏顺序随机。

## 文档正文纪律

- **不要在文档开头加任何说明性文字。** 迁移后的文档第一个块必须是原笔记自己的
  开头（首个标题 / callout / 图片 / 段落），不加"本文迁移自 Obsidian"之类的前言、
  不加迁移摘要、不加自我说明。文件是交付物本身，不是关于交付物的报告。
- 需要交代的迁移损耗一律写在**对话回复里**，不写进文档。
- 例外只有两种：用户明确要求写在文档里；或者内容被丢弃后正文会不连贯——
  这时把说明放在**丢失发生的那一处**，仍然不放开头。
- 占位标记（`（图片未迁移：X）`）是流程中转物，回填完必须清零，
  `verify_docs.py` 的 `markers` 列就是用来兜这个的。

## 报告纪律

- 上传后必须核对字节数，不要仅凭"没报错"就宣称成功；
- 校验脚本报出的 dangling / marker / unknown blob key 要如实转述，不要淡化；
- 无法在服务端验证的事情（例如 SVG 在浏览器里能否渲染）要说明是未验证项，
  不要断言。

其他症状见 `references/troubleshooting.md`。
