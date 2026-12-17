# Obsidian → AFFiNE 迁移手册

把一批带互链和图片的 Obsidian 笔记搬进 AFFiNE 的完整流程。以下每条都来自实际迁移
中踩到的问题。

## 两趟走，不要一趟

互链需要目标文档的 `docId`，而 `docId` 只有建完才知道。所以：

**第一趟** — 用 `create_doc` 把全部笔记按标题建成空文档，记下 `标题 → docId` 映射。

**第二趟** — 再逐篇灌正文，此时所有 docId 都已知，`[[X]]` 可以直接转成链接。

一趟做会导致先写的文档里链接指向还不存在的文档。

## Wikilink → 原生文档链接

写成这个形式，`append_markdown` 会把它转成 AFFiNE 原生 `reference`：

```markdown
[任意文字](LinkedPage:目标docId)
```

验证方式：`read_doc` 后检查 block 的 `deltas` 里有
`{"attributes": {"reference": {"type": "LinkedPage", "pageId": "..."}}}`，
而不是普通的 `link`。

### ⚠️ 自定义显示名保不住

AFFiNE 原生引用**永远渲染目标文档的当前标题**，你写的 label 会被丢弃
（delta 的 `insert` 是一个零宽空格 + reference 属性）。

所以 `[[skills|Skills 库]]` 无法既是原生链接又显示"Skills 库"。二选一：

- **改目标文档标题**（推荐）——若原笔记 H1/alias 本来就是那个显示名，直接用
  `update_doc_title` 把文档标题改成它，链接处自然显示正确；
- 或放弃原生链接，用普通 Markdown 链接保住 label（会失去反链和跳转）。

### 表格里的链接

表格单元格里的引用存在 `tableCellDeltas` 而不是 `deltas`，检查链接完整性时
两处都要扫（`verify_docs.py` 已经处理）。

## 图片

`append_markdown` 里的 `![](...)` **会被转成 bookmark 块而不是图片**——这是
affine-mcp 自己声明的 lossy 行为（`get_capabilities` 的 `markdownImport.knownLosses`）。
正确做法是分三步：

1. **正文里留占位段落**，位置就是图片原位：

   ```
   *（图片未迁移：codex-ssh-infographic.webp）*
   ```

2. **上传 blob**：`upload_blobs.py --dir ./images --glob '*.png' --glob '*.webp'`

3. **回填**：`attach_images.py --doc DOCID --dir ./images`
   （先 `--dry-run` 看一遍匹配结果）

占位标签按"精确匹配 → 唯一前缀"解析，歧义时报错跳过、绝不猜测。

### 外链图片必然降级成 bookmark

> **这是常态，不是边缘情况。** 本库的图片大多托管在图床、以 `![](https://...)`
> 形式内嵌，属于作者的有意选择（Obsidian 原生就能渲染）。所以每次迁移都要预期
> 会遇到一批外链图，按下面的流程逐个转换，不要当成异常。

`![](https://...)` 同样变成 bookmark，原因值得记住：

**AFFiNE 的 `affine:image` 块靠 `sourceId`（workspace blob 存储的 key）定位图片，
根本没有「用 URL 显示图片」这种块类型。** markdown 里只有 URL、没有 blob，importer
只能退到一个「装得下 URL」的块类型，就是 bookmark。这不是 bug。

修法是下载 → 上传 → 换块：

```bash
# 1. 下载（注意 URL 里的空格/@ 要保持编码，用引号包住）
curl -sSL --max-time 60 -o "./remote/图名.png" "https://img.example.com/...png"
file "./remote/图名.png"        # 确认真的是图片而不是 404 页面

# 2. 上传
python3 scripts/upload_blobs.py "./remote/图名.png"

# 3. 在 bookmark 块后插入 image 块，再删掉 bookmark
#    append_block(type="image", sourceId="<返回的 key>", size=<字节数>,
#                 placement={"afterBlockId": "<bookmark 块 id>"})
#    delete_block("<bookmark 块 id>")
```

### ⚠️ 降级的 bookmark 认不出来

`read_doc` 对 bookmark 块**只返回 `id`/`parentId`/`flavour`，不暴露 url**——所以
「降级产生的 bookmark」和「你从 cardlink 故意建的 bookmark」在 API 层面完全一样。

`verify_docs.py` 会报出每篇的 bookmark 数量，但**只能提示、无法判定**，必须人工核对：
数量对得上你有意创建的 cardlink 数就没问题，多出来的就是降级的图片。

迁移前先在源文件里数一遍：

```bash
grep -c '^```cardlink' *.md          # 有意的书签
grep -o '!\[[^]]*\](http[^)]*)' *.md  # 会降级的外链图
```

## callout / frontmatter / dataviewjs

| Obsidian 语法 | 处理方式 |
|---|---|
| `> [!warning] 标题` | 降级成普通引用块，**标题文字保留**（加粗），不要把 `[!warning]` 标记留在正文 |
| frontmatter | 不进正文。`banner:` 之类只在 frontmatter 出现的图片默认不迁移 |
| ` ```dataviewjs ` | AFFiNE 无此功能，删掉并在原位写一句说明该查询原本做什么 |
| ` ```cardlink ` | 用 `append_block` 建 `bookmark` 块，URL 取 cardlink 的 `url` 字段 |
| 嵌套列表 | 会被拍平（affine-mcp 已知 lossy 行为） |

## 侧边栏归置

`create_doc` 的文档默认不在任何文件夹里。要归置：

```
list_organize_nodes            # 先看现有结构，拿到目标 folder 的 id
create_folder(name, parentId)  # 需要新建子文件夹时
add_organize_link(folderId, type="doc", targetId=docId)
```

顺序：`add_organize_link` 默认 append-after-last，**逐个串行调用**才能保证侧边栏
顺序符合预期；并行调用可能产生相同 index 导致顺序随机。

注意 AFFiNE 的 Organize 是**链接而非移动**，文档同时仍在 All docs 里，这是正常行为。

## 收尾校验

```bash
python3 scripts/verify_docs.py --doc D1 --doc D2 ...
```

检查三件事：占位是否清零、图片块数量是否对得上、文档链接有无悬空。
**把本批全部 docId 都传进去**，否则指向未列出文档的链接会被误报为 dangling。

验证不到的部分要如实说明：`read_doc` 对 image 块只返回 `id`/`parentId`/`flavour`，
**不暴露 `sourceId`**，所以「图片指向哪个 blob、该 blob 是否可解析」无法在这里确认，
SVG 能否渲染也只能在浏览器里看。
