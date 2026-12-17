# 可复用的版式、表格和公式工具

从技能根目录运行 [build_assets.py](../scripts/build_assets.py)。几何、表格样式与向量计算仅用 Python 3.8+ 标准库。写入原生表格需要 python-pptx。公式转换需要支持 `--sandbox` 和 PPTX 写入的 Pandoc。PNG 和 SVG 渲染需要 Matplotlib。以下命令按实际环境选择解释器。

## 按页面任务分配空间

```bash
python3 -B scripts/build_assets.py layout comparison
```

返回可传给排版工具的 `left, top, width, height`。默认画布为 1280 × 720 像素，坐标原点在左上角。也可调用 `layout("figure", 1920, 1080)` 等比例换算。方班母版参数见[版式指南](fangban.md)。布局仅给出各对象的可用区域，标题、导语、出处、页码优先继承母版，导入后复核字体与换行。

| 版式名 | 推荐内容 | 正文区域 |
|---|---|---|
| `figure` | 架构、算法步骤 | `figure` 左图，`steps` 右文 |
| `comparison` | 受控比较、规律和例外 | `evidence` 上方证据，`left`、`right` 下方两栏 |
| `theorem` | 定理、证明与构造 | `theorem` 命题或公式，`proof` 证明，`example` 算例 |
| `visual` | 需读清细节的原图 | `figure` 大图，`caption` 底部读图说明 |
| `three` | 确有三种路线或贡献 | `left`、`middle`、`right` 并列 |

## 用指标方向决定差值样式

已有 16∶9 的 python-pptx 幻灯片 `slide` 时可直接写入可编辑的五列表格。以下是教学数据。使用 1280 × 720 网格，函数按页面实际宽度缩放。表头和颜色可在返回的 `frame.table` 中继续编辑。

```python
from scripts.build_assets import comparison_table

frame = comparison_table(
    slide, [("A", 12, 9), ("B", 7.03, 10.54), ("C", 5, 5)],
    metric="错误率", unit="%", better="lower",
    labels=("测试集", "基线", "对照"), places=2,
)
```

每行依次传入名称、基线值和对照值。12% 传入 12。默认写入 `comparison` 的通栏证据区。可以通过 `box` 传入同一网格上的其他矩形，通过 `font` 指定本机可用字体。行高不足时先拆表。微小差值若会被舍入为零，函数会提示增加小数位。对同一张表只指定一个指标方向。

其他排版工具可单独调用样式和列宽函数。

```python
from scripts.build_assets import layout, delta_style, column_widths

box = layout("comparison")["evidence"]
style = delta_style(28.54, 25.03, better="lower")
rows = [["网络深度", "验证集差值（百分点）"],
        ["34 层", f"{style['delta']:+.2f}（{style['label']}）"]]
widths = column_widths(rows, width=box["width"])
```

将 `rows`、`widths` 写入原生表格的单元格和列宽。把 `style` 的 `color`、`fill`、`bold` 赋给差值格的文字颜色、底色与字重。列宽按每列最长行估算，渲染后按实际字体调整。此例依据 He 等，CVPR 2016，表 2。始终使用“新值减基线”，输入按百分数计算，结果为 −3.51 个百分点，标记“改善”。错误率用 `lower`，吞吐量用 `higher`。默认仅相等时持平。预先定义了绝对容差时可传 `tolerance`，不得将容差解释为统计显著性。

## 将公式放入原生文本框

```bash
python3 -B scripts/build_assets.py math 'y=x+F(x)' --display
```

命令返回带命名空间的 `a14:m` 片段，包含 `m:oMath`。默认生成行内公式，独立公式加 `--display`。只传公式内容，不加美元定界符。先在目标文本框放置唯一标记 `EQ_MAIN`，让它独占一个 `a:r`。以下代码接收该页 XML 字节，保留相邻文字，返回同一页的新 XML。

```python
from scripts.build_assets import insert_equation

updated_xml = insert_equation(slide_xml, "EQ_MAIN", r"y=x+F(x)", display=True)
```

按文稿实际关系找到目标页，在副本中仅替换这个 XML 部件。函数从标记读取字号和语言。独立公式让标记独占一个文本框，使用 `display=True`。要在句中插入公式时用默认行内模式。无法转换或标记不唯一时会报错。保留 LaTeX 原式，检查导出的分数、上下标、投影位置和原生编辑能力。

**投影兼容性**　用目标软件试排一个带下标的行内变量和一个独立公式。实测 LibreOffice 导出某些混排段落时，前后文字仍在，行内变量消失。遇到这种情况，改用独立公式框并把定义写入相邻正文，或使用能完整导出的应用。重新渲染后对照原式。可用 [检查脚本](checks.md) 的 `--require-math` 发现原生公式数量降为零，仍需检查每一个关键公式。

## 按输入数据绘制无字科研图

```bash
PY=python3
OUT=$(mktemp -d)
"$PY" -B scripts/build_assets.py rings '[1,3,2,1,2,3]' "$OUT/rings.png"
"$PY" -B scripts/build_assets.py gram '[[1,0],[1,1],[0,1],[-1,0]]' "$OUT/gram.svg" --limit 2
```

两种图均支持白底 PNG（1800 × 1800，300 DPI）或 SVG。输入为教学算例，图中文字、色标、坐标含义和来源在幻灯片中另加可编辑标签。目标路径已存在时停止，避免覆盖。

- `rings` 按原向量顺序画色块，每个不同的正值对应一个等色圆环，半径与取值成正比。此例六个元素、三种颜色、三个圆环。极小半径、过近的圆环或超过配色容量时请换教学片段，不能擅自合并真实数据。
- `gram` 将样本按行排入 X，计算实向量内积矩阵 XXᵀ。以零为中心，蓝色为正，红色为负，颜色深浅表示绝对值。比较多组矩阵时用同一 `--limit`，覆盖全部绝对值。可调用 `gram(vectors, expected)` 核对给定矩阵的每一项。该对称性检查适用于此类内积矩阵，普通注意力矩阵没有这一普遍要求。
