"""Check native chart caches against embedded OOXML sheets and visible PDF labels.

Only a chart's explainable, actually printed numbers count toward the PDF
allowance. Do not grant an exemption to an entire slide or chart rectangle.
No spreadsheet formulas are executed and no external targets are opened.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
import math
import posixpath
import re
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

if __package__:
    from .deck_geometry import shape_box
else:
    from deck_geometry import shape_box


@dataclass
class _Chart:
    box: tuple = ()
    labels: list = field(default_factory=list)
    label_order: tuple = ()
    optional: list = field(default_factory=list)
    axes: list = field(default_factory=list)
    issues: list = field(default_factory=list)


def _rid(element):
    return next((v for k, v in element.attrib.items() if k.endswith("}id")), "")


def _links(archive, part):
    folder, name = posixpath.split(part)
    path = posixpath.join(folder, "_rels", name + ".rels")
    if path not in archive.namelist():
        return {}
    return {r.get("Id"): posixpath.normpath(posixpath.join(folder, unquote(r.attrib["Target"]))).lstrip("/")
            for r in ET.fromstring(archive.read(path)) if r.get("TargetMode") != "External"}


def _cell(address):
    """Return numeric column and row, e.g. AA12 -> (27, 12)."""
    m = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?([1-9]\d{0,6})", address)
    if not m:
        raise ValueError("不支持的工作表坐标 " + address[:48])
    column = 0
    for ch in m[1].upper():
        column = column * 26 + ord(ch) - 64
    return column, int(m[2])


def _text(node):
    return "".join(t.text or "" for t in node.findall(".//{*}t"))


def _workbook(blob):
    with ZipFile(BytesIO(blob)) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = [_text(s) for s in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("{*}si")]
        links = _links(z, "xl/workbook.xml")
        sheets = {}
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).findall(".//{*}sheet"):
            cells = {}
            for c in ET.fromstring(z.read(links[_rid(sheet)])).findall(".//{*}sheetData/{*}row/{*}c"):
                v = c.findtext("{*}v", "")
                if c.get("t") == "s":
                    v = strings[int(v)]
                elif c.get("t") == "inlineStr":
                    v = _text(c)
                # Empty formula caches cannot be verified without recalculation.
                elif not v and c.find("{*}f") is not None:
                    v = None
                cells[_cell(c.attrib["r"])] = v
            sheets[sheet.attrib["name"].casefold()] = cells
    return sheets


def _points(node):
    if node is None:
        return {}
    points = {}
    # Multilevel category labels legitimately reuse an index across levels.
    level = node.find(".//{*}multiLvlStrCache/{*}lvl")
    for pt in (level if level is not None else node).findall(".//{*}pt"):
        idx = int(pt.get("idx"))
        if idx in points:
            raise ValueError(f"图表缓存索引 {idx} 重复")
        points[idx] = pt.findtext("{*}v", "")
    return points


def _check_reference(ref, sheets, chart):
    formula = ref.findtext("{*}f", "")
    name, _, coordinates = formula.rpartition("!")
    if not name or "[" in name or "," in coordinates:
        chart.issues.append(("请人工核对数据引用 " + formula[:64], False))
        return
    name = name.strip("'").replace("''", "'").casefold()
    try:
        endpoints = coordinates.split(":")
        x, y = _cell(endpoints[0])
        x2, y2 = _cell(endpoints[-1])
    except ValueError as exc:
        chart.issues.append((str(exc), False))
        return
    if x2 < x or y2 < y or (x2 != x and y2 != y) or len(endpoints) > 2:
        chart.issues.append(("需核对非单行或单列引用 " + formula[:64], False))
        return
    if name not in sheets:
        chart.issues.append(("嵌入工作簿缺少工作表 " + name, True))
        return
    points = _points(ref)
    if not points:
        chart.issues.append(("引用缺少可比对的缓存 " + formula[:64], False))
        return
    length = 1 + x2 - x + y2 - y
    if min(points) < 0 or max(points) >= length:
        chart.issues.append(("缓存索引超出引用范围 " + formula[:64], True))
        return
    cells = sheets[name]
    # A sparse cache may legitimately skip blanks. A populated, referenced
    # cell with no corresponding cache point is a different issue.
    if len(points) < length:
        for (cx, cy), source in cells.items():
            index = cx - x + cy - y
            if x <= cx <= x2 and y <= cy <= y2 and source and index not in points:
                chart.issues.append((f"{formula} 第 {index+1} 个值缺少缓存", True))
                break
    for index, value in points.items():
        source = cells.get((x + index * (x != x2), y + index * (y != y2)), "")
        label = f"{formula} 第 {index+1} 个值"
        if source is None:
            chart.issues.append((label + "缺少工作簿公式计算结果", False))
            continue
        if source == value:
            continue
        # Some exporters store a zero in the cache for a blank worksheet
        # cell. Its meaning depends on the chart's blank-display setting.
        if not source and value and ref.tag.endswith("}numRef") and float(value) == 0:
            chart.issues.append((label + "缓存为 0，工作簿为空，请核对空值显示方式", False))
            continue
        if ref.tag.endswith("}numRef") and source and value:
            if math.isclose(float(source), float(value), rel_tol=1e-12, abs_tol=1e-15):
                continue
        chart.issues.append((f"{label}缓存为 {value!r}，工作簿为 {source!r}", True))
        return


def _value(node, key, default=""):
    p = node.find("{*}" + key)
    return p.get("val", "1") if p is not None else default


def _show(node, key):
    return _value(node, key) in ("1", "true", "on")


def _format(value, fmt):
    """Support common fixed-decimal and percentage labels, not arbitrary Excel formats."""
    n = Decimal(value)
    if not n.is_finite() or abs(n.adjusted()) > 100:
        raise ValueError("图表数值超出检查范围")
    if fmt.lower() == "general":
        return format(n.normalize(), "f")
    if not re.fullmatch(r"(?:#,##)?0(?:\.0{1,12})?%?", fmt):
        return None
    places = len(fmt.rstrip("%").partition(".")[2])
    if fmt.endswith("%"):
        n *= 100
    return format(n.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), "f") + (
        "%" if fmt.endswith("%") else "")


def _series(group, series, chart, legend, category_axis):
    """Read which values should actually be visible, including point overrides."""
    if legend:
        chart.optional.extend(v.text or "" for v in series.findall("{*}tx//{*}v"))
    categories = _points(series.find("{*}cat"))
    if category_axis:
        chart.optional.extend(categories.values())
    data = series.find("{*}val")
    if data is None:
        data = series.find("{*}yVal")
    if data is None:
        return
    fmt = data.findtext(".//{*}formatCode", "General")
    base = {}
    per_point = {}
    for parent in (group, series):
        spec = parent.find("{*}dLbls")
        if spec is None:
            continue
        base.update({n.tag.split("}")[-1]: n for n in spec if not n.tag.endswith("}dLbl")})
        for override in spec.findall("{*}dLbl"):
            per_point.setdefault(int(_value(override, "idx")), {}).update(
                {n.tag.split("}")[-1]: n for n in override})
    for index, value in sorted(_points(data).items()):
        flags = {**base, **per_point.get(index, {})}
        if not value or flags.get("delete", {}).get("val", "0") in ("1", "true"):
            continue
        if "tx" in flags:
            chart.optional.append(_text(flags["tx"]))
            continue
        if "showCatName" in flags and flags["showCatName"].get("val", "1") in ("1", "true"):
            chart.optional.append(categories.get(index, ""))
        if "showVal" not in flags or flags["showVal"].get("val", "1") not in ("1", "true"):
            continue
        code = flags.get("numFmt", {}).get("formatCode", fmt)
        rendered = _format(value, code)
        if rendered is None:
            chart.issues.append(("数据标签使用自定义格式，请核对 " + code, False))
            continue
        chart.labels.append(rendered)


def _read(archive, path, chart):
    root = ET.fromstring(archive.read(path))
    refs = [e for e in root.iter() if e.tag.endswith(("}numRef", "}strRef"))]
    external = root.find("{*}externalData")
    if refs:
        links = _links(archive, path)
        book = links.get(_rid(external)) if external is not None else next(
            (v for v in links.values() if v.lower().endswith((".xlsx", ".xlsm"))), None)
        if not book or not book.lower().endswith((".xlsx", ".xlsm")):
            chart.issues.append(("缺少可核对的嵌入工作簿，需核对外部数据源", False))
        else:
            sheets = _workbook(archive.read(book))
            for ref in refs:
                _check_reference(ref, sheets, chart)
    plot = root.find(".//{*}plotArea")
    if plot is None:
        raise ValueError("缺少绘图区")
    chart.optional.extend(_text(n) for n in root.findall(".//{*}title"))
    legend = root.find(".//{*}legend") is not None
    cat = plot.find("{*}catAx")
    visible = cat is not None and not _show(cat, "delete") and _value(cat, "tickLblPos") != "none"
    series = [(g, s) for g in plot for s in g.findall("{*}ser")]
    for i, (group, s) in enumerate(series):
        # One category axis is shared by all series. Do not allow duplicate
        # numbers simply because the data are repeated in each series cache.
        _series(group, s, chart, legend, i == 0 and visible)
    if cat is not None and len(series) == 1 and len(chart.labels) > 1:
        direction = _value(series[0][0], "barDir")
        if direction in ("col", "bar"):
            scaling = cat.find("{*}scaling")
            reverse = scaling is not None and _value(scaling, "orientation") == "maxMin"
            # Horizontal bars normally start at the bottom of the PDF.
            chart.label_order = (int(direction == "bar"), reverse != (direction == "bar"))
    for axis in plot.findall("{*}valAx"):
        if _show(axis, "delete") or _value(axis, "tickLblPos") == "none":
            continue
        limits = axis.find("{*}scaling")
        low = _value(limits, "min") if limits is not None else ""
        high = _value(limits, "max") if limits is not None else ""
        code = axis.find("{*}numFmt")
        fmt = code.get("formatCode") if code is not None else None
        chart.axes.append((low, high, _value(axis, "majorUnit"), fmt, _value(axis, "axPos")))


def read_charts(archive, root, links, size):
    """Return one record per native chart, resolving chart and workbook relationships."""
    result = []
    grouped = set(root.findall(".//{*}grpSp//{*}graphicFrame"))
    for frame in root.findall(".//{*}graphicFrame"):
        ref = frame.find(".//{*}chart")
        meta = frame.find("./*/{*}cNvPr")
        if ref is None or (meta is not None and meta.get("hidden") in ("1", "true", "on")):
            continue
        chart = _Chart()
        result.append(chart)
        try:
            # A group uses its own coordinate system. Validate its workbook
            # without applying the wrong region to the PDF.
            if frame not in grouped:
                chart.box = shape_box(frame, size)
            kind, path = links[_rid(ref)]
            if kind != "chart":
                raise ValueError("原生图表关系错误")
            _read(archive, path, chart)
        except (ET.ParseError, BadZipFile, KeyError, IndexError, ValueError, TypeError,
                ArithmeticError, OSError, RuntimeError) as exc:
            chart.issues.append((f"图表或工作簿无法核验 {exc}", True))
    return result


def _ticks(axis, actual, page, box):
    """Use the explicit scale, or require a visibly aligned arithmetic progression."""
    low, high, step, fmt, pos = axis
    if low and high and step:
        start, end, unit = map(Decimal, (low, high, step))
        if unit <= 0 or end <= start or (end-start)/unit > 500:
            raise ValueError("坐标轴刻度范围无效")
        ticks = [_format(start+i*unit, fmt or "General") for i in range(1 + int((end-start)/unit))]
        return [v for v in ticks if v is not None]

    # PowerPoint often leaves one or both limits and/or majorUnit automatic.
    # A number between the lowest and highest data points is not evidence of a tick.
    groups = defaultdict(list)
    vertical = pos in ("l", "r")
    for x0, y0, x1, y1, word, *_ in page.get_text("words", clip=box):
        token = word.replace("−", "-").replace(",", "")
        if not actual[token] or not re.fullmatch(r"[+-]?\d+(?:\.\d+)?%?", token):
            continue
        value = Decimal(token.rstrip("%")) / (100 if token.endswith("%") else 1)
        if (low and value < Decimal(low)) or (high and value > Decimal(high)):
            continue
        if fmt and _format(value, fmt) != token:
            continue
        x, y = (x0+x1)/2, (y0+y1)/2
        for i, anchor in enumerate((x0, x, x1) if vertical else (y,)):
            groups[i, round(anchor/2)].append((y if vertical else x, value, token))
    best = []
    for group in groups.values():
        if len(group) < 3 or len(group) <= len(best):
            continue
        group.sort()
        gap = group[1][0] - group[0][0]
        delta = group[1][1] - group[0][1]
        if gap <= 2 or not delta or (step and abs(delta) != Decimal(step)):
            continue
        if all(abs(b[0]-a[0]-gap) <= 2 and b[1]-a[1] == delta for a, b in zip(group, group[1:])):
            best = [t[2] for t in group]
    return best


def _reordered(chart, page, box):
    """Only compare clear, nonoverlapping labels in a single bar series."""
    axis, reverse = chart.label_order
    expected = Counter(chart.labels)
    spans = [(w[axis], w[axis+2], w[4]) for w in page.get_text("words", clip=box)
             if w[4] in expected]
    if Counter(s[2] for s in spans) != expected:
        return False
    spans.sort()
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        return False
    if reverse:
        spans.reverse()
    return [s[2] for s in spans] != chart.labels


def check_charts(slide_number, data, report, page=None, tokenize=None):
    """Report cache/workbook mismatches and missing labels. Return a bounded Counter."""
    if page is not None and tokenize is None:
        if __package__:
            from .check_deck import numbers as tokenize
        else:
            from check_deck import numbers as tokenize
    allowed = Counter()
    for index, chart in enumerate(data, 1):
        tag = f"第 {slide_number} 页图表 {index} "
        for message, failure in dict.fromkeys(chart.issues):
            report.issue(tag + message, failure)
        if page is None:
            continue
        if not chart.box:
            report.issue(tag + "图表范围不明，无法核对标签")
            continue
        w, h = page.rect.width, page.rect.height
        box = tuple(v * (w if i % 2 == 0 else h) for i, v in enumerate(chart.box))
        text = page.get_text("text", clip=box)
        actual = tokenize(text)
        required = tokenize("\n".join(chart.labels))
        missing = required - actual
        if missing:
            report.issue(tag + "PDF 缺少预期数据标签 " + "、".join(list(missing)[:5]), bool(text.strip()))
        elif chart.label_order and _reordered(chart, page, box):
            report.issue(tag + "PDF 中数据标签与类别顺序不符", True)
        expected = required + tokenize("\n".join(chart.optional))
        for axis in chart.axes:
            try:
                expected.update(_ticks(axis, actual - expected, page, box))
            except (ValueError, ArithmeticError):
                report.issue(tag + "坐标轴数值或格式无法核对")
        allowed.update(expected & actual)
    return allowed
