#!/usr/bin/env python3
"""Reusable slide geometry, comparison styles, Office math and exact teaching diagrams."""
import argparse
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import unicodedata
from xml.dom import minidom
from zipfile import ZipFile

# Each rectangle is (left, top, width, height) on a 1280 by 720 canvas.
LAYOUTS = {
    "figure": {"figure": (60, 174, 660, 474), "steps": (760, 174, 460, 474)},
    "comparison": {"evidence": (60, 174, 1160, 258),
                   "left": (60, 454, 556, 194), "right": (663, 454, 557, 194)},
    "theorem": {"theorem": (60, 174, 1160, 126),
                "proof": (60, 324, 556, 324), "example": (663, 324, 557, 324)},
    "visual": {"figure": (60, 156, 1160, 432), "caption": (60, 598, 1160, 56)},
    "three": {"left": (60, 174, 364, 474), "middle": (458, 174, 364, 474),
              "right": (856, 174, 364, 474)},
}


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError("输入必须是有限数值")
    return x


def layout(name, width=1280, height=720):
    """Return positions in the caller's units. Reflow other aspect ratios separately."""
    if (name not in LAYOUTS or finite(width) <= 0 or finite(height) <= 0
            or not math.isclose(width / height, 16 / 9, rel_tol=0.002)):
        raise ValueError("请选择已有版式及正数的 16∶9 画幅")
    boxes = dict(title=(60, 29, 860, 68), lead=(60, 113, 1160, 38),
                 source=(60, 674, 1060, 28), number=(1152, 670, 68, 34))
    boxes.update(LAYOUTS[name])
    factors = (width / 1280, height / 720) * 2
    return {key: dict(zip(("left", "top", "width", "height"),
                          (round(n * factor, 3) for n, factor in zip(box, factors))))
            for key, box in boxes.items()}


def delta_style(baseline, result, *, better, tolerance=0):
    """Return signed result minus baseline; better refers to the metric itself."""
    delta = finite(finite(result) - finite(baseline))
    if better not in ("lower", "higher") or finite(tolerance) < 0:
        raise ValueError("better 必须是 lower 或 higher，容差需非负")
    if abs(delta) <= tolerance:
        label, fg, fill = ("持平" if delta == 0 else "容差内"), "#253C49", "#FFFFFF"
    elif (delta < 0) == (better == "lower"):
        label, fg, fill = "改善", "#0D6E6E", "#EBF5F5"
    else:
        label, fg, fill = "退化", "#BC1D2C", "#FCEEEF"
    return dict(delta=delta, label=label, color=fg, fill=fill, bold=abs(delta) > tolerance)


def column_widths(rows, width=1160, minimum=110):
    """Allocate a native table's remaining width by its widest lines, in pixels."""
    if (not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows)
            or finite(minimum) <= 0 or finite(width) < len(rows[0]) * minimum):
        raise ValueError("检查表格行列数、总宽与最小列宽")
    def weight(value):
        return max([sum(2 if unicodedata.east_asian_width(c) in "WF" else 1
                        for c in line) for line in str(value).splitlines()] or [1])
    weights = [max(1, max(map(weight, col))) for col in zip(*rows)]
    spare = width - len(weights) * minimum
    return [minimum + spare * unit / sum(weights) for unit in weights]


def comparison_table(slide, entries, *, metric, better, unit, box=None,
                     labels=("条件", "基线", "对照"), places=2, font=None):
    """Add a native PowerPoint table. Input percentages are in percentage units.

    Uses a 1280 x 720 design grid. Call once per metric and direction.
    """
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt

    entries = list(entries)
    if (not entries or len(labels) != 3 or not metric or not unit
            or not isinstance(places, int) or not 0 <= places <= 8):
        raise ValueError("请指定指标、单位、三列表头、数据行与 0–8 位小数")
    area = layout("comparison")["evidence"] if box is None else box
    left, top, w, h = (finite(area[key]) for key in ("left", "top", "width", "height"))
    if left < 0 or top < 0 or left+w > 1280 or top+h > 720 or h/(1+len(entries)) < 30:
        raise ValueError("表格超出画布或行高不足，请拆表或扩大区域")
    delta_unit = "百分点" if unit == "%" else unit
    heading = f"{metric} {'↓' if better == 'lower' else '↑'}（{unit}）"
    rows = [[labels[0], labels[1], labels[2], f"差值（{delta_unit}）", "变化"]]
    colors = []
    quantum = Decimal(1).scaleb(-places)
    for label, a, b in entries:
        style = delta_style(a, b, better=better)
        start, end = Decimal(str(a)), Decimal(str(b))
        diff = (end-start).quantize(quantum, rounding=ROUND_HALF_UP)
        if start != end and not diff:
            raise ValueError("差值按当前精度将显示为零，请提高精度")
        rows.append([str(label), str(start.quantize(quantum, rounding=ROUND_HALF_UP)),
                     str(end.quantize(quantum, rounding=ROUND_HALF_UP)),
                     f"{diff:+f}" if diff else f"{abs(diff):f}", style["label"]])
        colors.append(style)
    rows[0][0] = f"{labels[0]} · {heading}"
    widths = column_widths(rows, w, minimum=90)
    # Validate all data before adding any shape. Convert design units to EMU.
    deck = slide.part.package.presentation_part.presentation
    if not math.isclose(deck.slide_width/deck.slide_height, 16/9, rel_tol=.002):
        raise ValueError("此版式适用于 16∶9 画布")
    scale = deck.slide_width / 12192000
    def emu(n):
        return round(n * 9525 * scale)
    frame = slide.shapes.add_table(len(rows), len(rows[0]), emu(left), emu(top), emu(w), emu(h))
    table = frame.table
    widths = list(map(emu, widths))
    widths[-1] += emu(w) - sum(widths)
    for col, size in zip(table.columns, widths):
        col.width = size
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            style = colors[i-1] if i and j >= 3 else {}
            bg = "095F8F" if not i else style.get("fill", "#FFFFFF").lstrip("#")
            fg = "FFFFFF" if not i else style.get("color", "#253C49").lstrip("#")
            cell = table.cell(i, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(bg)
            cell.margin_top = cell.margin_bottom = Pt(scale)
            cell.margin_left = cell.margin_right = Pt(4*scale)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT if j < 4 else PP_ALIGN.CENTER
            run = p.add_run()
            run.text = value
            run.font.size = Pt((15.5 if i else 16)*scale)
            run.font.bold = not i or style.get("bold", False)
            run.font.color.rgb = RGBColor.from_string(fg)
            if font:
                run.font.name = font
    return frame


A = "http://schemas.openxmlformats.org/drawingml/2006/main"
A14 = "http://schemas.microsoft.com/office/drawing/2010/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def omml(tex, *, display=False):
    """Return one standalone a14:m XML fragment from Pandoc's PPTX writer."""
    exe = shutil.which("pandoc")
    if not exe:
        raise RuntimeError("公式转换需要带 PPTX 输出的 Pandoc")
    if not tex.strip() or "$" in tex:
        raise ValueError("请输入一条不含美元定界符的 LaTeX 公式")
    mark = "$$" if display else "$"
    run = subprocess.run([exe, "--sandbox", "--fail-if-warnings", "-f", "latex",
                          "-t", "pptx", "-o", "-"], timeout=20, capture_output=True,
                         input=(mark + tex.strip() + mark + "\n").encode())
    if run.returncode:
        raise ValueError(run.stderr.decode(errors="replace").strip() or "Pandoc 转换失败")
    with ZipFile(BytesIO(run.stdout)) as archive:
        doc = minidom.parseString(archive.read("ppt/slides/slide1.xml"))
    math_nodes = doc.getElementsByTagNameNS(A14, "m")
    if len(math_nodes) != 1 or len(doc.getElementsByTagNameNS(M, "oMath")) != 1:
        raise ValueError("未得到唯一的 Office 数学对象，请检查 LaTeX")
    node = math_nodes[0]
    for prefix, uri in (("a14", A14), ("m", M), ("a", A)):
        node.setAttribute("xmlns:" + prefix, uri)
    return node.toxml()


def insert_equation(slide_xml, marker, tex, *, display=False):
    """Replace exactly one complete marked DrawingML run in a slide XML part."""
    doc = minidom.parseString(slide_xml)
    targets = [t.parentNode for t in doc.getElementsByTagNameNS(A, "t")
               if marker and t.firstChild and t.firstChild.nodeValue == marker
               and t.parentNode.localName == "r"]
    if len(targets) != 1:
        raise ValueError("公式标记必须独占一个文字片段且在目标页只出现一次")
    run = targets[0]
    node = doc.importNode(minidom.parseString(omml(tex, display=display)).documentElement, True)
    props = run.getElementsByTagNameNS(A, "rPr")
    if props:
        for t in node.getElementsByTagNameNS(M, "t"):
            rp = doc.createElementNS(A, "a:rPr")
            for key in ("sz", "lang"):
                if props[0].hasAttribute(key):
                    rp.setAttribute(key, props[0].getAttribute(key))
            t.parentNode.insertBefore(rp, t)
    run.parentNode.replaceChild(node, run)
    return doc.toxml(encoding="utf-8")


def gram(vectors, expected=None):
    """Return X X^T for row vectors. Optionally check a supplied numeric matrix."""
    if not vectors or not vectors[0] or any(len(row) != len(vectors[0]) for row in vectors):
        raise ValueError("Gram 矩阵需要非空、等长的行向量")
    x = [list(map(finite, row)) for row in vectors]
    matrix = [[finite(math.fsum(a*b for a, b in zip(u, v))) for v in x] for u in x]
    if expected is not None and (len(expected) != len(x) or any(len(row) != len(x) for row in expected)):
        raise ValueError("待核对矩阵必须为样本数相同的方阵")
    for i, row in enumerate(matrix):
        for j, cell in enumerate(row):
            if cell != matrix[j][i]:
                raise ValueError("内积矩阵不对称")
            if expected is not None and not math.isclose(
                    cell, finite(expected[i][j]), rel_tol=1e-9, abs_tol=1e-12):
                raise ValueError(f"第 {i+1} 行第 {j+1} 列与向量内积不符")
    return matrix


PALETTE = ("#095F8F", "#C26726", "#0D8078", "#7658A6", "#BC1D2C", "#5B9BD5")


def ring_map(values):
    """Map strictly positive scalar values to proportional radii and categorical colors."""
    if not values or any(finite(x) <= 0 for x in values):
        raise ValueError("半径示例需要非空正数向量")
    radii = sorted(set(values))
    if len(radii) > len(PALETTE) or len(values) > 32:
        raise ValueError("请选用至多 32 个元素、6 种取值的教学片段")
    if any((b-a) / radii[-1] < 0.04 for a, b in zip([0] + radii, radii)):
        raise ValueError("按真实比例绘制会导致圆环重叠，请选择间距较大的样例")
    return dict(zip(radii, PALETTE))


def diagram(kind, values, fmt="png", *, limit=None):
    """Create a label-free diagram. Load the optional renderer only for graphics."""
    if kind not in ("rings", "gram") or fmt not in ("png", "svg"):
        raise ValueError("图型需为 rings 或 gram，格式需为 png 或 svg")
    from matplotlib import rc_context
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Circle, Rectangle
    fig = Figure(figsize=(6, 6), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1), ylim=(0, 1), frameon=False)
    ax.set_axis_off()
    if kind == "rings":
        colors = ring_map(values)
        step = min(0.12, 0.9 / len(values))
        for i, v in enumerate(values):
            x = 0.5 + (i - len(values)/2 + 0.04) * step
            ax.add_patch(Rectangle((x, .865), .92*step, .084,
                                   facecolor=colors[v], gid=f"element-{i}"))
        for i, (v, color) in enumerate(colors.items()):
            ax.add_patch(Circle((.5, .43), .373*(v / max(colors)), fill=False,
                                linewidth=3.5, edgecolor=color, gid=f"ring-{i}"))
    else:
        if len(values) > 64:
            raise ValueError("请选取不超过 64 行的局部矩阵，以保证格子清晰")
        matrix = gram(values)
        peak = max(abs(v) for row in matrix for v in row)
        scale = (peak or 1) if limit is None else finite(limit)
        if scale <= 0 or scale < peak:
            raise ValueError("统一色标上限须为正数且不小于最大绝对值")
        cmap = LinearSegmentedColormap.from_list("dot", ["#BC1D2C", "#F3F7FA", "#095F8F"], N=257)
        side = .9 / len(matrix)
        for i, row in enumerate(matrix):
            for j, v in enumerate(row):
                ax.add_patch(Rectangle((.05+j*side, .95-(i+1)*side), side, side,
                                       facecolor=cmap(.5+.5*(v/scale)), edgecolor="white",
                                       linewidth=min(1.3, 28*side), gid=f"dot-{i}-{j}"))
    out = BytesIO()
    with rc_context({"svg.hashsalt": "paper-talk-ppt"}):
        fig.savefig(out, format=fmt, dpi=300, facecolor="white",
                    metadata={"Date": None} if fmt == "svg" else {})
    return out.getvalue()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    parsers = cli.add_subparsers(dest="task", required=True)
    for kind in ("rings", "gram", "math", "layout"):
        p = parsers.add_parser(kind)
        p.add_argument("value", help="JSON 数组、LaTeX 公式或版式名")
        if kind in ("rings", "gram"):
            p.add_argument("output", type=Path, help="新建 .png 或 .svg")
        if kind == "gram":
            p.add_argument("--limit", type=float, help="对称色标上限")
        if kind == "math":
            p.add_argument("--display", action="store_true")
    args = cli.parse_args()
    if args.task == "layout":
        print(json.dumps(layout(args.value), indent=2))
    elif args.task == "math":
        print(omml(args.value, display=args.display))
    else:
        raw = diagram(args.task, json.loads(args.value), args.output.suffix[1:].lower(),
                      limit=getattr(args, "limit", None))
        with args.output.open("xb") as stream:
            stream.write(raw)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.TimeoutExpired, ImportError, RuntimeError,
            TypeError, ValueError, OverflowError) as exc:
        sys.exit(f"生成失败　{exc}")
