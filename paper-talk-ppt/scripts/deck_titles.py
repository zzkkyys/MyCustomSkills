"""Locate an editable PPTX page title using only the Python standard library."""
import re
import unicodedata


_TITLE = {"title", "ctrTitle"}
_SKIP = {"dt", "ftr", "hdr", "sldNum", "subTitle"}
_TRUE = {"true", "1", "on"}
# Apply after NFKC normalization. A decimal followed by a unit is not a heading,
# even if it occupies a large, bold text box at the top of the slide.
_MEASURE = re.compile(
    r"[\s+−–—~/%‰×±=<>≤≥.,:()\[\]\d-]+|"
    r"hr?|min|sec|fps|flops|[kmgtnμu]?(?:hz|b/s|bps|s|b|w|v|m|j)|"
    r"pt|px|db|°c|x|倍|毫秒|秒|分钟|小时|次|个|百分点|年|月|日|"
    r"维|万|亿|条|层|张|组|加速|。", re.I)
_NUMBERED = re.compile(r"^(?:\d{1,2}\.){1,3}\d{1,2}\s*(?=[^\W\d_])")
_CHAPTER = re.compile(r"^(?:(?:part|chapter|section)\s*\d+|第[一二三四五六七八九十\d]+章)", re.I)
_NAMED = re.compile(r"^(?:(?:slide|page|main|cover)?title|headline|(?:幻灯片|页面|主|封面)?标题)\d*$")
_SPECIAL = re.compile(
    r"^(?:目录|提纲|谢谢(?:大家)?|致谢|请.{0,12}批评指正|contents|agenda|thankyou|thanks)[!。.]?$", re.I
)


def paragraph_parts(p):
    """Split at Office equations, retaining ordinary text on either side."""
    def tokens(node):
        tag = node.tag.rsplit("}", 1)[-1]
        if tag == "oMath":
            yield None
        elif tag in ("br", "t"):
            yield "\n" if tag == "br" else node.text or ""
        else:
            for child in node:
                yield from tokens(child)

    buf = []
    for item in tokens(p):
        if item is not None:
            buf.append(item)
        else:
            if "".join(buf).strip():
                yield "".join(buf).strip()
            buf.clear()
    if "".join(buf).strip():
        yield "".join(buf).strip()


def _content(shape):
    """Return text in paragraph order, keeping titles that span several runs."""
    return [s for p in shape.findall("./{*}txBody/{*}p") for s in paragraph_parts(p)]


def _placeholder(shape):
    ph = shape.find("./{*}nvSpPr/{*}nvPr/{*}ph")
    return (ph.get("type", ""), ph.get("idx", "0")) if ph is not None else ("", None)


def _font(shape, inherited):
    # Layout defaults apply only when a property was not set on the slide.
    size = bold = None
    for obj in (shape, inherited):
        if obj is None:
            continue
        for tag in ("rPr", "defRPr"):
            props = obj.findall(".//{*}" + tag)
            sizes = [int(p.get("sz")) for p in props if p.get("sz", "").isdigit()]
            weights = [p.get("b").lower() for p in props if p.get("b")]
            if size is None and sizes:
                size = max(sizes) / 100
            if bold is None and weights:
                bold = any(w in _TRUE for w in weights)
    return size or 0, bool(bold)


def _position(shape, inherited, size):
    for obj in (shape, inherited):
        if obj is None:
            continue
        off = obj.find("./{*}spPr/{*}xfrm/{*}off")
        ext = obj.find("./{*}spPr/{*}xfrm/{*}ext")
        if off is not None:
            width = int(ext.get("cx", "0")) if ext is not None else 0
            return int(off.get("y", "0")) / size[1], width / size[0]
    return None, 0


def _score(shape, inherited, field, value, size):
    """Weight semantic titles over guesses, and page headings over section tabs."""
    meta = shape.find("./{*}nvSpPr/{*}cNvPr")
    name = ""
    if meta is not None:
        if meta.get("hidden", "").lower() in _TRUE:
            return 0
        name = re.sub(r"[\s_-]", "", meta.get("name", "").casefold())
    text = unicodedata.normalize("NFKC", value).strip()
    if (field in _SKIP or not any(ch.isalpha() for ch in text)
            or (re.search(r"\d", text) and not _MEASURE.sub("", text))
            or re.match(r"^(?:https?://|www\.|单击此处|点击此处|click to add)", text, re.I)):
        return 0
    if _CHAPTER.match(text):
        return 8
    if field in _TITLE:
        return 100
    if len(text) > 200 or re.search(r"副标题|subtitle|footer|页脚|页码|图注", name):
        return 0

    y, width = _position(shape, inherited, size)
    pt, bold = _font(shape, inherited)
    named = bool(_NAMED.fullmatch(name))
    special = bool(_SPECIAL.fullmatch("".join(text.split())))
    numbered = bool(_NUMBERED.match(text))
    if y is None:
        return 9 if named or (numbered and pt >= 22) else 0
    if y < -.05 or y > .65 or (pt and pt < 17 and not named):
        return 0
    # A cover heading can be lower than a normal heading. Avoid mistaking a
    # centrally placed chart legend or column caption for a page title.
    if y > .24 and not (named or special or (width >= .55 and pt >= 26)):
        return 0
    score = 4 if y <= .16 else 2 if y <= .24 else 1
    score += 2 if width >= .55 else 1 if width >= .30 else 0
    score += 5 if pt >= 30 else 4 if pt >= 26 else 2 if pt >= 22 else 0
    score += int(bold) + 4 * special + 2 * numbered
    if named:
        score += 5
    return score


def find_title(root, layout, size, *, parts=False):
    """Return the best title, or '' if uncertain.

    root and optional layout are slide and layout ElementTree roots. size is
    the (width, height) in EMU. Match inherited placeholder properties by idx.
    Never read example title text from the layout.
    """
    slots = {}
    if layout is not None:
        for shape in layout.findall(".//{*}sp"):
            kind, idx = _placeholder(shape)
            if idx is not None:
                slots[idx] = (kind, shape)

    best, title = 7, []
    for shape in root.findall(".//{*}sp"):
        lines = _content(shape)
        text = " ".join(lines)
        if not text:
            continue
        field, idx = _placeholder(shape)
        kind, inherited = slots.get(idx, ("", None))
        score = _score(shape, inherited, field or kind, text, size)
        if score > best:
            best, title = score, lines
    return title if parts else " ".join(title)
