"""Independent spatial checks for exported slides. PyMuPDF is needed only at PDF time."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations
import re
import unicodedata

# The right boundary matters for e.g. 40 m vs 40 ms. Preserve the case of SI prefixes.
_QUANTITY = re.compile(
    r"(?<![\d.])(\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"([kKMGTP]?i?[bB](?:/s|ps)?|[munμkMGT]?(?:s|Hz|m|W|V|J)|"
    r"min|h|fps|dB|[kMGT]?FLOPS|毫秒|秒|分钟|小时|个百分点|%)(?![a-zA-Z])"
)


@dataclass
class Geometry:
    # Rectangles are fractions of the slide, independent of the PDF page size.
    anchors: list = field(default_factory=list)
    media: list = field(default_factory=list)
    inline: list = field(default_factory=list)
    quantities: Counter = field(default_factory=Counter)
    has_text: bool = False


def _compact(text):
    return "".join(unicodedata.normalize("NFKC", text).split()).replace("−", "-")


def shape_box(obj, size):
    """Return (left, top, right, bottom) in slide fractions for unrotated objects."""
    if obj is None or not size or not all(size):
        return
    transform = obj.find("./{*}spPr/{*}xfrm")
    if transform is None:
        transform = obj.find("./{*}xfrm")
    if transform is None or transform.get("rot", "0") != "0":
        return
    off, ext = transform.find("{*}off"), transform.find("{*}ext")
    if off is None or ext is None:
        return
    x, y = int(off.get("x", 0)) / size[0], int(off.get("y", 0)) / size[1]
    w, h = int(ext.get("cx", 0)) / size[0], int(ext.get("cy", 0)) / size[1]
    if w > 0 and h > 0 and 0 <= x < 1 and 0 <= y < 1:
        return x, y, x + w, y + h


def _objects(tree):
    for obj in tree:
        if obj.tag.endswith("AlternateContent"):
            choice = obj.find("{*}Choice")
            if choice is not None:
                yield from _objects(choice)
        elif obj.tag.rsplit("}", 1)[-1] in {"sp", "pic", "graphicFrame"}:
            # Nested groups have their own coordinate system.
            yield obj


def _text(obj):
    # Keep the prose on both sides of inline math. A separator prevents
    # pairing a number on one side with an unrelated unit on the other.
    def plain(run):
        if run.tag.rsplit("}", 1)[-1] in {"r", "fld"}:
            return run.findtext("{*}t", "")
        return "\ufffc" if run.find(".//{*}oMath") is not None or run.tag.endswith("oMath") else " "
    return "\n".join("".join(map(plain, p)) for p in obj.findall("./{*}txBody/{*}p"))


def _cells(table, box):
    widths = [int(c.get("w", 0)) for c in table.findall("./{*}tblGrid/{*}gridCol")]
    rows = table.findall("./{*}tr")
    heights = [int(r.get("h", 0)) for r in rows]
    usable = box and sum(widths) and sum(heights)
    if usable:
        dx = (box[2] - box[0]) / sum(widths)
        dy = (box[3] - box[1]) / sum(heights)
    for i, row in enumerate(rows):
        for j, cell in enumerate(row.findall("./{*}tc")):
            rect = None
            if (usable and j < len(widths) and not
                    any(k in cell.attrib for k in ("hMerge", "vMerge", "rowSpan", "gridSpan"))):
                x, y = box[0] + sum(widths[:j])*dx, box[1] + sum(heights[:i])*dy
                rect = x, y, x + widths[j]*dx, y + heights[i]*dy
            yield cell, rect, f"第{i+1}行第{j+1}列"


def collect_geometry(root, layout, size):
    data = Geometry()
    tree = root.find("./{*}cSld/{*}spTree")
    if tree is None or not size or not all(size):
        return data
    inherited = {}
    if layout is not None:
        for obj in layout.findall(".//{*}sp"):
            ph = obj.find(".//{*}ph")
            if ph is not None:
                inherited[ph.get("idx", "0")] = obj
    for index, obj in enumerate(_objects(tree), 1):
        meta = obj.find("./*/{*}cNvPr")
        if meta is not None and meta.get("hidden", "").lower() in {"1", "true", "on"}:
            continue
        ph = obj.find(".//{*}ph")
        if ph is not None and ph.get("type") in {"ftr", "hdr", "sldNum", "dt"}:
            continue
        box = shape_box(obj, size)
        if not box and ph is not None and obj.find("./{*}spPr/{*}xfrm") is None:
            box = shape_box(inherited.get(ph.get("idx", "0")), size)
        if obj.tag.endswith("pic") and box and (box[2]-box[0])*(box[3]-box[1]) >= .005:
            data.media.append(("图片", box, ""))
        table = obj.find(".//{*}tbl")
        parts = _cells(table, box) if table is not None else [(obj, box, "文本框")]
        for part, rect, label in parts:
            raw = unicodedata.normalize("NFKC", _text(part))
            text = _compact(raw.replace("\ufffc", ""))
            math = part.find(".//{*}oMath")
            if math is not None and not text and rect and table is None:
                formula = _compact("".join(t.text or "" for t in math.findall(".//{*}t")))
                data.media.append(("独立公式", rect, formula))
            if math is not None and text and rect:
                equations = [_compact("".join(t.text or "" for t in eq.findall(".//{*}t")))
                             for eq in part.findall(".//{*}oMath")]
                data.inline.append((rect, text, equations))
            if text:
                data.has_text = True
                data.quantities.update(_QUANTITY.findall(raw))
                if rect and math is None:
                    data.anchors.append((index if table is not None else 0, label, text, rect))
    return data


def _swaps(anchors, lines, rect):
    """Require positive evidence of a reversal, not just a failed text search."""
    hits = defaultdict(list)
    for text, box in lines:
        hits[text].append(box)
    centered = [(s, (b.tl + b.br)*.5) for s, b in lines]
    placed = {}
    reported = set()
    moved = defaultdict(list)
    for group, label, text, box in anchors:
        expected = rect(box)
        # A direct exchange is conclusive even for wrapped labels, repeated
        # numbers, or two cells in different rows AND different columns.
        local = "".join(s for s, p in centered if expected.contains(p))
        if group in reported or local == text:
            continue
        if local and (group, local, text) in placed:
            other = placed[group, local, text]
            yield ("表格" if group else "") + f"{other}“{local[:24]}”与{label}“{text[:24]}”位置互换"
            reported.add(group)
        placed[group, text, local] = label
        if not hits[text] or any(expected.contains((p.tl + p.br)*.5) for p in hits[text]):
            continue
        if len(hits[text]) == 1:
            moved[group].append((label, text, expected, hits[text][0]))
    for group, values in moved.items():
        if group in reported:
            continue
        for (la, a, ra, pa), (lb, b, rb, pb) in combinations(values, 2):
            if a == b:
                continue
            # Some converters reflow a row into separate lines. Use reading
            # order only if the two original cells were unambiguously aligned.
            same_row = min(ra.y1, rb.y1) > max(ra.y0, rb.y0) + .1
            same_col = min(ra.x1, rb.x1) > max(ra.x0, rb.x0) + .1
            flipped = False
            if same_row and not same_col:
                if min(pa.y1, pb.y1) > max(pa.y0, pb.y0):
                    flipped = (ra.x0 - rb.x0) * (pa.x0 - pb.x0) < 0
                elif abs(pa.x0 - pb.x0) < 1:
                    flipped = (ra.x0 - rb.x0) * (pa.y0 - pb.y0) < 0
            elif same_col and not same_row:
                flipped = (ra.y0 - rb.y0) * (pa.y0 - pb.y0) < 0
            if flipped:
                yield ("表格" if group else "") + f"{la}“{a[:24]}”与{lb}“{b[:24]}”顺序颠倒"
                break


def _flat(page, rect, preview):
    # Inspect the final composite too, so an opaque overlay cannot hide a loss.
    if preview is not None and preview.n == 1:
        sx, sy = preview.width / page.rect.width, preview.height / page.rect.height
        x, y = int(rect.x0 * sx), int(rect.y0 * sy)
        right, bottom = int(rect.x1 * sx), int(rect.y1 * sy)
        if right > x + 2 and bottom > y + 2:
            samples, stride = preview.samples, preview.stride
            crop = b"".join(samples[i*stride+x:i*stride+right] for i in range(y, bottom))
            return max(crop) - min(crop) < 8
    pixels = page.get_pixmap(clip=rect, alpha=False)
    samples = pixels.samples
    return all(max(channel, default=0) - min(channel, default=0) < 8
               for channel in (samples[k::pixels.n] for k in range(pixels.n)))


def check_geometry(number, data, report, page, pix=None):
    if not data:
        return
    bounds = page.rect
    def rect(box):
        return type(bounds)(*(x*m for x, m in zip(box, (bounds.width, bounds.height)*2)))

    lines = []
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            value = "".join(s["text"] for s in line["spans"])
            lines.append((value, type(bounds)(line["bbox"])))
    actual = "\n".join(value for value, _ in lines)
    if (data.has_text and not _compact(actual).strip("0123456789")
            and _flat(page, rect((.04, .22, .96, .92)), pix)):
        report.issue(f"第 {number} 页正文区域空白，仅余页边装饰或页码", failure=True)
        return
    units = Counter(_QUANTITY.findall(unicodedata.normalize("NFKC", actual)))
    for value, old in data.quantities - units:
        for amount, new in units - data.quantities:
            if value == amount:
                report.issue(f"第 {number} 页单位改变，{value} {old} → {amount} {new}", failure=True)
                break
    for issue in _swaps(data.anchors, [(_compact(s), b) for s, b in lines], rect):
        report.issue(f"第 {number} 页{issue}", failure=True)
    if not data.media and not data.inline:
        return
    drawings = [(kind, type(bounds)(bbox)) for kind, bbox in page.get_bboxlog()
                if kind in ("fill-image", "stroke-path", "fill-path", "fill-shade")]
    for box, prose, equations in data.inline:
        area = rect(box) & bounds
        local = _compact("".join(s for s, b in lines if area.contains(b.tl + (b.br - b.tl)*.5)))
        # Some exporters silently omit all a14:m runs in mixed paragraphs.
        # Check character counts, since subscript order varies between readers.
        if not local or Counter(prose) - Counter(local):
            continue
        expected = Counter(ch for eq in equations for ch in eq if ch.isalnum())
        if not expected or not (expected - (Counter(local) - Counter(prose))):
            continue
        outlined = any(b.intersects(area) and (t == "fill-image" or not b.contains(area))
                       for t, b in drawings)
        missing = local == prose and not outlined
        issue = "仅保留了公式前后的文字，行内公式缺失" if missing else "行内公式字符未完整匹配，检查投影"
        report.issue(f"第 {number} 页{issue}（{'、'.join(equations)[:40]}）", failure=missing)
    for kind, box, formula in data.media:
        area = rect(box) & bounds
        inset = area + (area.width*.03, area.height*.05, -area.width*.03, -area.height*.05)
        if inset.is_empty:
            continue
        visual = any(b.intersects(inset) and (t == "fill-image" or not b.contains(area))
                     for t, b in drawings)
        if not visual and kind == "独立公式":
            local = _compact("".join(s for s, b in lines if b.intersects(inset)))
            visual = (formula and formula in local) or re.search(r"[=+\-∑∫√≈×]", local)
        if not visual or _flat(page, inset, pix):
            report.issue(f"第 {number} 页{kind}缺失，预期位置为页面左上起"
                         f"（{box[0]:.0%}，{box[1]:.0%}）", failure=True)
