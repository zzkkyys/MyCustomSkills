#!/usr/bin/env python3
"""Read the actual slide order, inspect notes and compare the projected PDF."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import posixpath
import re
import sys
import unicodedata
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

if __package__:
    from .deck_titles import find_title, paragraph_parts
    from .deck_charts import read_charts, check_charts
    from .deck_geometry import collect_geometry, check_geometry, shape_box
else:
    from deck_titles import find_title, paragraph_parts
    from deck_charts import read_charts, check_charts
    from deck_geometry import collect_geometry, check_geometry, shape_box


def relationships(archive, part):
    folder, name = posixpath.split(part)
    path = posixpath.join(folder, "_rels", name + ".rels")
    if path not in archive.namelist():
        return {}
    result = {}
    for rel in ET.fromstring(archive.read(path)):
        if rel.get("TargetMode") == "External":
            continue
        target = posixpath.normpath(posixpath.join(folder, unquote(rel.attrib["Target"])))
        result[rel.attrib["Id"]] = (rel.attrib["Type"].rsplit("/", 1)[-1], target.lstrip("/"))
    return result


def clean(text):
    return unicodedata.normalize("NFKC", text).translate(
        str.maketrans({"−": "-", "–": "-", "‐": "-", "\u200b": None, "\xad": None}))


def compact(text):
    return "".join(clean(text).split()).casefold()


def paragraphs(node):
    for p in node.findall(".//{*}p"):
        yield from paragraph_parts(p)


def shape_type(shape):
    ph = shape.find("./{*}nvSpPr/{*}nvPr/{*}ph")
    return ph.get("type", "") if ph is not None else ""


URL = re.compile(r"(?:https?://|www\.|doi:\s*|10\.\d{4,9}/)\S+", re.I)
SECTION = re.compile(
    r"^(讲解提示|讲解要点|演讲备注|演讲者备注|备注|(?:speaker\s*)?notes?|"
    r"资料来源|参考资料|参考文献|图源|来源|sources?|references?)(?:\s*[:：]\s*|$)", re.I)
SOURCE = re.compile(r"资料来源|参考资料|参考文献|图源|来源|sources?|references?", re.I)
PROMPT = re.compile(
    r"(?:(?:单击|点击|请)?(?:在?此处|以)?(?:添加|填写|输入|编辑)(?:演讲者?|讲解)?"
    r"(?:提示|备注|讲稿|内容|文本|资料来源)?|click(?:here)?to(?:add|edit)(?:speaker)?notes?|"
    r"tbd|todo|同上(?:页)?|(?:详?见|参见|参考)(?:上页|上一页|前页|原文|论文(?:原文)?|正文|附录))")
# Match the entire normalized line. For instance, “无监督学习” is a topic,
# while “无” under a source heading is an empty entry.
EMPTY_NOTE = re.compile(
    r"(?:(?:此页|本页|该页|本张幻灯片)?(?:目前|暂时|暂|尚)?"
    r"(?:无|没有|无需|无须|不需要|未(?:提供|填写|添加|注明)|待(?:补充|填写|添加|定))"
    r"(?:任何|相关|可用)?(?:讲解|讲稿|演讲|演讲者|备注|资料来源|参考资料|参考文献|来源|出处)?"
    r"(?:备注|提示|说明|内容|信息)?|不适用|略|n/?a|none|notapplicable|"
    r"no(?:(?:speaker)?notes?|sources?|references?)(?:forthisslide)?)")


@dataclass
class Notes:
    cue: str = ""
    source: bool = False
    raw: bool = False


def parse_notes(lines):
    cues = []
    notes = Notes()
    source_mode = False
    for raw in lines:
        for line in raw.splitlines():
            line = clean(line).strip(" \t•·-*")
            line = re.sub(r"^【([^】]+)】", r"\1:", line)
            if not line:
                continue
            notes.raw = True
            head = SECTION.match(line)
            if head:
                source_mode = bool(SOURCE.fullmatch(head[1]))
                line = line[head.end():].strip()
            if not line:
                continue
            if URL.search(line):
                notes.source = True
                line = URL.sub("", line).strip()
            key = compact(line).strip("()[]【】<>。.,:;!?…")
            if not re.search(r"[^\W\d_]", line) or EMPTY_NOTE.fullmatch(key) or PROMPT.fullmatch(key):
                continue
            if source_mode:
                notes.source = True
            else:
                cues.append(line)
    # Disregard punctuation and whitespace when finding duplicated cues.
    cue = re.sub(r"第[0-9一二三四五六七八九十]+(?=[组页轮项节])", "第", compact(" ".join(cues)))
    cue = re.sub(r"[\W_]", "", cue)
    if sum(ch.isalpha() for ch in cue) >= 4:
        notes.cue = cue
    return notes


def read_notes(root):
    if root is None:
        return Notes()
    return parse_notes(line for shape in root.findall(".//{*}sp")
                       if shape_type(shape) in ("body", "") for line in paragraphs(shape))


@dataclass
class Slide:
    number: int
    heading: str
    visible: bool
    counts: Counter
    notes: Notes
    lines: list
    extra_numbers: Counter = field(default_factory=Counter)
    charts: list = field(default_factory=list)
    geometry: object = None
    title_parts: list = field(default_factory=list)
    math_boxes: list = field(default_factory=list)
    red: bool = False


def optional_numbers(root, layout, master, page_number):
    """Allow values in non-body objects that may export as searchable text."""
    amounts = Counter()
    for layer in (root, layout, master):
        if layer is None:
            continue
        for shape in layer.findall(".//{*}sp"):
            kind = shape_type(shape)
            if kind == "sldNum" or shape.find(".//{*}fld[@type='slidenum']") is not None:
                amounts[str(page_number)] += 1
            if kind in ("dt", "ftr", "hdr") or (layer is not root and
                    shape.find("./{*}nvSpPr/{*}nvPr/{*}ph") is None):
                amounts.update(numbers("\n".join(paragraphs(shape))))
    # Only the formula itself is optional in the text layer, not the prose.
    for eq in root.findall(".//{*}oMath"):
        amounts.update(numbers("".join(t.text or "" for t in eq.findall(".//{*}t"))))
    return amounts


def red_text(obj):
    for run in obj.findall(".//{*}r"):
        rgb = run.find("./{*}rPr/{*}solidFill/{*}srgbClr")
        if rgb is None or not re.fullmatch("[0-9a-fA-F]{6}", rgb.get("val", "")):
            continue
        r, g, b = bytes.fromhex(rgb.get("val"))
        if r >= 140 and r - max(g, b) >= 60 and (run.findtext("{*}t") or "").strip():
            return True
    return False


def scan(path):
    rows = []
    with ZipFile(path) as archive:
        main = "ppt/presentation.xml"
        presentation = ET.fromstring(archive.read(main))
        size_tag = presentation.find("{*}sldSz")
        size = (int(size_tag.get("cx")), int(size_tag.get("cy"))) if size_tag is not None else (9144000, 6858000)
        if min(size) <= 0:
            raise ValueError("幻灯片尺寸无效")
        links = relationships(archive, main)
        layouts, masters = {}, {}
        for entry in presentation.findall("./{*}sldIdLst/{*}sldId"):
            rid = next((v for k, v in entry.attrib.items() if k.endswith("}id")), None)
            kind, part = links[rid]
            if kind != "slide":
                raise ValueError("幻灯片关系错误 " + part)
            root = ET.fromstring(archive.read(part))
            # Never count both representations of a compatibility object.
            for block in root.findall(".//{*}AlternateContent"):
                if block.find("{*}Choice") is not None:
                    for fallback in block.findall("{*}Fallback"):
                        block.remove(fallback)
            layout, master, notes = None, None, None
            page_links = relationships(archive, part)
            for role, target in page_links.values():
                if role == "slideLayout":
                    if target not in layouts:
                        parent = next((p for k, p in relationships(archive, target).values()
                                       if k == "slideMaster"), None)
                        if parent and parent not in masters:
                            masters[parent] = ET.fromstring(archive.read(parent))
                        layouts[target] = (ET.fromstring(archive.read(target)), masters.get(parent))
                    layout, master = layouts[target]
                elif role == "notesSlide":
                    notes = ET.fromstring(archive.read(target))
            counts = Counter(t.tag.rsplit("}", 1)[-1] for t in root.iter())
            title = find_title(root, layout, size, parts=True)
            lines, math_boxes = [], []
            red = False
            for shape in root.findall(".//{*}sp"):
                meta = shape.find("./{*}nvSpPr/{*}cNvPr")
                if meta is not None and meta.get("hidden", "").lower() in ("1", "true", "on"):
                    continue
                if shape_type(shape) not in ("dt", "ftr", "hdr", "sldNum"):
                    parts = list(paragraphs(shape))
                    lines.extend(parts)
                    if parts != title:
                        red |= red_text(shape)
                    if parts and shape.find(".//{*}oMath") is not None:
                        math_boxes.append((shape_box(shape, size), parts))
            for table in root.findall(".//{*}tbl"):
                lines.extend(paragraphs(table))
                red |= red_text(table)
            rows.append(Slide(len(rows)+1, " ".join(title),
                              root.get("show", "1").lower() not in {"false", "0", "off"},
                              counts, read_notes(notes), lines,
                              optional_numbers(root, layout, master, len(rows)+1),
                              read_charts(archive, root, page_links, size),
                              collect_geometry(root, layout, size), title, math_boxes, red))
    if not rows:
        raise ValueError("未找到幻灯片")
    return rows


class Report:
    def __init__(self):
        self.status = 0

    def issue(self, message, failure=False):
        self.status = max(self.status, 2 if failure else 1)
        print(("失败" if failure else "复核") + "　" + message)


def inventory(slides, report, *, require_math=False):
    groups = defaultdict(list)
    for slide in slides:
        if slide.visible and slide.notes.cue:
            groups[slide.notes.cue].append(slide.number)
    totals = Counter()
    body, red = [], []
    math_pages = set()
    print("页码\t图\t表\t图表\t公式\t讲解\t来源\t页题与提醒")
    for slide in slides:
        notes, counts = slide.notes, slide.counts
        flags = []
        if not notes.cue:
            flags.append("仅模板、来源、链接或讲解过短" if notes.raw else "未检出备注")
        if not notes.source:
            flags.append("未检出资料来源")
        if slide.visible and len(groups.get(notes.cue, [])) > 1:
            flags.append("讲解重复，涉及页 " + ",".join(map(str, groups[notes.cue])))
        if not slide.heading:
            flags.append("未识别标题")
        elif re.search(r"(?:真的有用吗|效果如何|有多强|真的有这么神奇吗|有什么用|还有什么问题)[?？]$", slide.heading):
            flags.append("泛泛的问句标题")
        if flags and slide.visible:
            report.status = max(report.status, 1)
        if not slide.visible:
            flags.append("隐藏页")
        totals.update(counts)
        if slide.visible and counts["oMath"]:
            math_pages.add(slide.number)
        elif slide.visible and any(re.search(r"[a-zA-Zα-ω]\s*=\s*[^=]*[+\-−×÷*/(]", t) for t in slide.lines):
            print(f"提示　第 {slide.number} 页可能含纯文本公式，检查是否需转为原生数学对象")
        print(slide.number, counts["pic"], counts["tbl"], counts["chart"], counts["oMath"],
              "有" if notes.cue else "无", "有" if notes.source else "无",
              "  ".join([slide.heading] + flags), sep="\t")
        if slide.visible and slide.number > 1 and not re.match(
                r"目录|提纲|谢谢|致谢|请.*指正|contents|agenda|thanks?", compact(slide.heading)):
            body.append(slide.number)
            if slide.red:
                red.append(slide.number)
            length = len(compact("".join(slide.lines))) - len(compact(slide.heading))
            if length > 320:
                print(f"提示　第 {slide.number} 页正文约 {length} 个非空白字符，投影检查字号与阅读时间")
    if body and len(red) > len(body) / 2:
        print(f"提示　正文红字页 {len(red)}/{len(body)}，超过一半，请复核差值方向和强调是否必要")
    if require_math and not math_pages:
        report.issue("要求原生公式，但全部可见页均未检出 Office 数学对象", True)
    if totals["grpSp"] or totals["svgBlip"]:
        print(f"提示　组合形状 {totals['grpSp']}，SVG {totals['svgBlip']}，需人工核对组内位置和图内数据")
    print(f"共 {len(slides)} 页，可见 {sum(s.visible for s in slides)} 页，"
          f"标题 {sum(bool(s.heading) for s in slides)} 页，"
          f"有效讲解 {sum(bool(s.notes.cue) for s in slides)} 页，"
          f"资料来源 {sum(s.notes.source for s in slides)} 页，"
          f"原生表格 {totals['tbl']}，图表 {totals['chart']}，Office 公式 {totals['oMath']}。")


# Use token counts, not substring presence. Keep signs, decimal precision and
# percentages. Do not join adjacent table cells across PDF line breaks.
NUMBER = re.compile(r"(?<![\d.])[+\-]?\d+(?:,\d{3})*(?:\.\d+)?(?:[ \t]*[%‰])?(?!\d)")
SCRIPTS = re.compile(r"[⁰¹²³⁴-₟]")


def numbers(text):
    return Counter(re.sub(r"[ \t,]", "", m.group())
                   for m in NUMBER.finditer(clean(text)))


def significant(v):
    return "%" in v or "‰" in v or "." in v or len(v.lstrip("+-")) >= 2 or v.startswith(("+", "-"))


def check_text(slide, text, report, chart_numbers=None, raster=()):
    actual = compact(text)
    where = f"第 {slide.number} 页"
    if not actual or (not slide.lines and not slide.charts):
        report.issue(where + "缺少可比对的文字层，需查看画面")
        return
    expected = "\n".join(slide.lines)
    left, right = numbers(expected), numbers(text)
    # Reserve the chart's own labels before comparing the remaining body.
    right -= chart_numbers or Counter()
    lost, added = left - right, right - left - slide.extra_numbers
    # NFKC turns subscripts into normal signed digits. Some exporters put
    # the subscript minus on a separate line. Never waive unrelated changes.
    moved = (SCRIPTS.search(expected) and
             Counter(SCRIPTS.findall(expected)) == Counter(SCRIPTS.findall(text)))
    for sub in re.findall(r"₋[₀-₉]+", expected) if moved else []:
        signed = clean(sub)
        if lost[signed] and added[signed[1:]]:
            lost.subtract({signed: 1})
            added.subtract({signed[1:]: 1})
    lost, added = +lost, +added
    changes = sorted(lost, key=significant, reverse=True)
    additions = [v for v in added if significant(v) or lost]
    if changes:
        message = where + "数值未匹配 " + "、".join(changes[:5])
        if additions:
            message += "，PDF 另有 " + "、".join(additions[:5])
        report.issue(message, failure=bool(additions))
    elif additions:
        report.issue(where + "仅 PDF 中新增重要数值 " + "、".join(additions[:5]), failure=True)
    # Catch drift in prose, short table cells, chapter labels and titles.
    snippets = [compact(t) for t in slide.lines if len(compact(t)) >= 2]
    missing = [s for s in snippets if s not in actual]
    if missing:
        unresolved = Counter(missing) - Counter(map(compact, raster))
        if moved:
            baseline = compact(SCRIPTS.sub("", text))
            for line in slide.lines:
                if SCRIPTS.search(line) and compact(SCRIPTS.sub("", line)) in baseline:
                    unresolved[compact(line)] -= 1
            unresolved = +unresolved
            report.issue(where + "核对上下标的显示顺序和符号")
        ratio = sum(len(s)*n for s, n in unresolved.items()) / max(1, sum(map(len, snippets)))
        report.issue(where + f"文字片段未匹配 {len(missing)}/{len(snippets)}，如“{missing[0][:36]}”",
                     failure=ratio >= .45 or any(len(s) >= 36 for s in unresolved))


def raster_parts(page, slide):
    """Only consider an equation text box when a bitmap occupies its location."""
    if not slide.math_boxes:
        return []
    bounds = page.rect
    images = [type(bounds)(image["bbox"]) for image in page.get_image_info()]
    parts = []
    for box, content in slide.math_boxes:
        if not box:
            continue
        area = type(bounds)(*(v*m for v, m in zip(box, (bounds.width, bounds.height)*2)))
        if any((area & img).get_area() >= .45 * area.get_area() for img in images):
            parts.extend(content)
    return parts


def title_matches(slide, text):
    remaining = compact(text)
    for part in slide.title_parts or [slide.heading]:
        _, matched, remaining = remaining.partition(compact(part))
        if not matched:
            return False
    return True


def inspect_pdf(path, folder, visible, strict, report):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    if not hasattr(fitz, "open") or not hasattr(fitz, "Matrix"):
        raise ImportError("请使用 PyMuPDF，当前 fitz 模块不兼容")
    with fitz.open(str(path)) as pdf:
        if not pdf.is_pdf or pdf.needs_pass:
            raise ValueError("请提供可读取的投影 PDF")
        print(f"投影 PDF 共 {len(pdf)} 页，PPTX 可见页共 {len(visible)} 页")
        if len(pdf) != len(visible):
            report.issue("页数不一致，请核对版本、隐藏页和导出范围", True)
            return
        if folder:
            folder.mkdir(parents=True, exist_ok=False)
        compared = matches = 0
        for page, slide in zip(pdf, visible):
            if folder:
                scale = min(2.0, 1600 / max(page.rect.width, page.rect.height))
                page.get_pixmap(matrix=fitz.Matrix(scale, scale)).save(
                    str(folder / f"slide-{slide.number:03d}.png"))
            text = page.get_text()
            scale = 360 / max(page.rect.width, page.rect.height)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False)
            if min(pix.samples) >= 250:
                report.issue(f"第 {slide.number} 页为空白页", True)
                continue
            check_geometry(slide.number, slide.geometry, report, page, pix)
            chart_numbers = check_charts(slide.number, slide.charts, report, page, numbers)
            raster = raster_parts(page, slide)
            if any(compact(part) not in compact(text) for part in raster):
                report.issue(f"第 {slide.number} 页含公式文本框可能被导出为图片，逐项核对图中文字")
            if slide.heading:
                compared += 1
                if title_matches(slide, text):
                    matches += 1
                else:
                    rendered = bool(slide.title_parts and all(p in raster for p in slide.title_parts))
                    report.issue(f"第 {slide.number} 页标题未匹配“{slide.heading}”",
                                 failure=bool(compact(text)) and not rendered)
            check_text(slide, text, report, chart_numbers, raster)
        if compared:
            print(f"可见页标题匹配 {matches}/{compared}（{matches/compared:.1%}），"
                  f"未识别标题 {len(visible)-compared} 页。")
        else:
            report.issue("没有可比对的页题")


def main():
    parser = argparse.ArgumentParser(description="检查论文讲解 PPT 的页序、备注和可编辑对象，按需比对 PDF。")
    parser.add_argument("pptx", type=Path)
    parser.add_argument("--pdf", type=Path, help="相应的投影 PDF")
    parser.add_argument("--preview-dir", type=Path, help="新建预览目录，按 PPTX 页码输出 PNG")
    parser.add_argument("--strict", action="store_true", help="需人工复核时也返回非零状态")
    parser.add_argument("--require-math", action="store_true", help="若可见页中没有原生 Office 公式则失败")
    args = parser.parse_args()
    if args.preview_dir and not args.pdf:
        parser.error("--preview-dir 需要 --pdf")
    report = Report()
    slides = scan(args.pptx)
    inventory(slides, report, require_math=args.require_math)
    visible = [s for s in slides if s.visible]
    if not visible:
        report.issue("文稿没有可见页", True)
    if args.pdf:
        inspect_pdf(args.pdf, args.preview_dir, visible, args.strict, report)
    else:
        for slide in visible:
            check_charts(slide.number, slide.charts, report)
        print("仅检查 PPTX，未比对投影 PDF。")
    print("检查结果　" + ("检查通过", "需要人工复核", "检查失败")[report.status])
    return report.status if args.strict or report.status == 2 else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ImportError, OSError, ValueError, RuntimeError, ET.ParseError, BadZipFile, KeyError) as exc:
        hint = "请使用包含 PyMuPDF 的解释器或省略 --pdf。" if isinstance(exc, ImportError) else ""
        print(f"检查失败　{exc}。{hint}", file=sys.stderr)
        sys.exit(2)
