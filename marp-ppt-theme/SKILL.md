---
name: marp-ppt-theme
description: "使用内置 blue.css 学术蓝色主题创建、改写、检查并导出 Marp Markdown 幻灯片。适用于用户要求制作或更新 Marp 演示稿、套用通用蓝色主题、导出 PDF/PPTX/HTML/逐页 PNG、检查页面容量或执行视觉质量回归；不用于直接编辑非 Marp 来源的原生 PPTX。"
---

# Marp PPT 通用蓝色主题

生成品牌中性的 16:9 编辑式学术演示稿，并把内容、渲染、视觉检查和交付验证连成可复查的闭环。主题采用暖灰纸面、墨色文字和单一钴蓝强调；优先使用随附脚本，不凭记忆拼接 Marp 参数。

## 任务契约

开始前读取目标目录适用的 `AGENTS.md` 等项目规则，并把可机械判断的要求转换成校验参数。随后确定：

- 受众、演讲时长、核心结论与期望行动；
- 事实来源、数据口径和资料截止时间；
- 新建或改写、目标页数、输出格式和目标目录；
- 可以覆盖或删除哪些文件，以及完成标准。

非关键条件缺失时根据用户材料作保守假设并继续；会改变论证主线、事实真实性或覆盖范围的信息缺失时再询问。不要把内部审稿过程、旧稿差异或制作说明放进面向观众的页面，除非它们本身就是演讲主题。

## 渐进披露

每次先读 `references/quick-reference.md`。仅在需要时继续读取：

- 内容较多或出现拥挤风险：`references/content-limits.md`；
- 复杂组件与完整语法：`references/layouts.md`；
- 预览、导出、安全或故障恢复：`references/cli-and-export.md`；
- 需要理解状态门禁、失败恢复和交付证据：`references/harness-workflow.md`。

不要默认加载完整组件演示或所有参考文件。

## 执行闭环

1. 先写一句可以复述的讲述主线，再形成逐页结构。每页只承担一个结论，标题表达结论而非泛化栏目名。
2. 新项目使用轻量 starter：

   ```bash
   python3 scripts/init_deck.py <目标目录> --deck-name <演示稿.md>
   ```

   只有需要组件演示或压力测试时才加 `--include-demo`。已有文件默认不覆盖；用户明确授权后才使用 `--force`。
3. 写作和排版时遵守 `references/content-limits.md`。先删减、拆页或降低栏数，最后才考虑缩小字号。
4. 运行静态门禁：

   ```bash
   python3 scripts/validate_deck.py <演示稿.md> --strict
   ```

   若项目要求每页标题连续编号且标题最多三级，则运行：

   ```bash
   python3 scripts/validate_deck.py <演示稿.md> --require-numbered-titles --max-heading-level 3 --strict
   ```

5. 阅读 `references/cli-and-export.md` 后渲染目标格式。只对可信稿件开启 HTML，只在确需读取本地资源时增加 `--allow-local-files`：

   ```bash
   python3 scripts/render_deck.py <演示稿.md> --format pptx --trusted --allow-local-files
   ```

6. 重要交付必须另行渲染逐页 PNG 到新建的临时 QA 目录，运行 `scripts/validate_rendered_images.py`，并逐页查看全部页面。检查溢出、遮挡、裁剪、字体替换、表格可读性、来源和标题顺序。静态检查通过不等于视觉检查完成。
7. 任何内容或版式修改都会使旧渲染失效；修改后从静态门禁重新开始，并重新生成最终格式与 QA 图片。
8. 视觉检查通过后删除仅为 QA 生成的页面图片，再运行最终交付门禁：

   ```bash
   python3 scripts/validate_delivery.py <演示稿.md> --artifact <演示稿.pptx>
   ```

   需要执行项目标题规则时，同样增加 `--require-numbered-titles --max-heading-level 3 --strict`。

执行状态只能按“源稿完成 → 静态检查通过 → 目标格式已渲染 → 逐页视觉检查通过 → 临时图片已清理 → 交付门禁通过”前进。任一上游内容变化都会让下游状态失效。

## 内容与版式选择

- 用 `title`、`toc`、`section-divider`、`thanks` 组织整体结构。
- 用默认无卡片的 `columns-2/3/4`、`columns-2x2` 表达并列、对比与流程；只有边界承担分组意义时才叠加 `cards`。
- 用 `img-left/right` 处理图文混排；图片页使用 `image-slide` 和 Marp 原生 `![bg contain](...)`。
- 用 `timeline` 或 `timeline-horizontal` 表达时间演进。
- 用 `big-number` 突出少量同口径指标，用 `quote` 展示有来源的引文或核心判断。
- 用标准 Markdown 表格和 KaTeX 公式；不要用图片代替可编辑文字与公式。

## 不可变约束

- 保持 `theme: blue` 和 `size: 16:9`，并确保项目中的 `themes/blue.css` 可访问。
- HTML 容器的开始标签之后和闭合标签之前保留空行，使内部 Markdown 正确解析。
- 使用相对于演示稿文件的本地资源路径；离线交付不依赖远程占位图片。
- 普通图片填写有意义的替代文本；背景全图页增加 `.sr-only` 文字说明。
- 不虚构数字、引文、机构、作者或来源；模板示例必须替换或删除。
- 不自动安装 Marp CLI，不擅自覆盖用户文件或修改无关配置。
- `--trusted` 与 `--allow-local-files` 不是便利开关；不可信稿件不得同时放宽 HTML 和本地文件访问。
- 删除操作只针对本轮明确生成且路径已核实的 QA 图片；最终源稿和交付物不得作为清理目标。

## 交付证据

最终回复应给出源稿和交付物路径，并简要报告：页数、静态门禁结果、视觉检查范围、最终交付门禁结果、QA 图片是否已删除，以及仍存在的假设或警告。不要只说“已完成”。

## 资源路由

- `assets/project-template/slides.md`：六页轻量 starter。
- `assets/project-template/demo.md`：完整组件演示，按需查看或通过 `--include-demo` 复制。
- `assets/project-template/visual-regression.md`：长标题、高密度组件、图片页和脚注的压力测试稿。
- `assets/project-template/themes/blue.css`：品牌中性的编辑式学术主题。
- `scripts/init_deck.py`：安全复制模板并合并 VS Code 设置。
- `scripts/validate_deck.py`：静态检查内容、资源和可选项目规则。
- `scripts/render_deck.py`：用明确参数调用 Marp CLI，并在明确 `--force` 时清理旧页面序列。
- `scripts/validate_rendered_images.py`：核对逐页 PNG 数量、编号和画布尺寸。
- `scripts/validate_delivery.py`：核对源稿、最终产物页数与临时页面清理状态。
