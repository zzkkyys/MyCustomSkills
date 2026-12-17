"""Run from the skill directory with python3 -B -m unittest discover -s tests."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from deck_titles import find_title
from check_deck import (Notes, Report, Slide, check_text, optional_numbers, inventory,
                        parse_notes, read_notes, paragraphs, title_matches, red_text)

BASE = "http://schemas.openxmlformats.org/"
REL = BASE + "officeDocument/2006/relationships"
NS = (f'xmlns:p="{BASE}presentationml/2006/main" '
      f'xmlns:a="{BASE}drawingml/2006/main" xmlns:r="{REL}"')
PAGES = (
    ("Cache policy study", "Performance analysis under a fixed memory budget"),
    ("Contents", "Cache misses and response times"),
    ("Miss rate", "The same request sequence was replayed under both policies.",
     "Observed rate: 10.27%"),
    ("Response time", "Median latency fell from 21 ms to 15 ms."),
    ("Thank you", "Questions and discussion"),
)
NOTES = (
    "介绍测试请求的来源和固定内存容量的原因，引出缓存淘汰策略。",
    "说明先比较缺失率，再观察请求延迟的实验顺序。",
    "解释分母包含全部查询，并比较更换策略前后的缺失率。",
    "区分中位延迟与尾延迟，避免将中位数的变化推广至所有请求。",
    "回顾此次比较的适用条件，邀请听众讨论实际部署时的内存限制。",
)


def shape(lines, ph='idx="41"', name="Text", pos="", ident=2):
    paras = "".join(f"<a:p><a:r><a:t>{s}</a:t></a:r></a:p>" for s in lines)
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{ident}" name="{name}"/><p:cNvSpPr/>'
            f'<p:nvPr><p:ph {ph}/></p:nvPr></p:nvSpPr><p:spPr>{pos}</p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>')


def xml(tag, contents):
    return f'<p:{tag} {NS}><p:cSld><p:spTree>{contents}</p:spTree></p:cSld></p:{tag}>'


def rels(pairs):
    data = "".join(f'<Relationship Id="rId{i}" Type="{REL}/{kind}" Target="{path}"/>'
                   for i, (kind, path) in enumerate(pairs, 1))
    return f'<Relationships xmlns="{BASE}package/2006/relationships">{data}</Relationships>'


LAYOUT = xml("sldLayout", shape(["Template"], 'type="title" idx="41"'))


def build_deck(path, notes=NOTES, source=True, hidden=()):
    """Minimal OOXML package containing the parts the checker reads."""
    with ZipFile(path, "w") as z:
        ids, links = [], []
        z.writestr("_rels/.rels", rels([("officeDocument", "ppt/presentation.xml")]))
        z.writestr("ppt/slideLayouts/layout.xml", LAYOUT)
        for i, (heading, *body) in enumerate(PAGES, 1):
            ids.append(f'<p:sldId id="{255+i}" r:id="rId{i}"/>')
            links.append(("slide", f"slides/slide{i}.xml"))
            contents = shape([heading]) + shape(body, 'type="body" idx="42"', ident=3)
            page = xml("sld", contents)
            if i in hidden:
                page = page.replace("<p:sld ", '<p:sld show="0" ', 1)
            z.writestr(f"ppt/slides/slide{i}.xml", page)
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", rels([
                ("slideLayout", "../slideLayouts/layout.xml"),
                ("notesSlide", f"../notesSlides/notesSlide{i}.xml")]))
            lines = ["讲解提示", notes[i-1], "资料来源"]
            if source or i != 3:
                lines.append(f"https://example.org/paper#page={i}")
            z.writestr(f"ppt/notesSlides/notesSlide{i}.xml", xml("notes", shape(lines, 'type="body"')))
        z.writestr("ppt/_rels/presentation.xml.rels", rels(links))
        z.writestr("ppt/presentation.xml",
                   f'<p:presentation {NS}><p:sldIdLst>{"".join(ids)}</p:sldIdLst>'
                   '<p:sldSz cx="12192000" cy="6858000"/></p:presentation>')
        content = "application/vnd.openxmlformats-officedocument.presentationml."
        overrides = []
        for part in z.namelist():
            if part.endswith(".xml"):
                kind = "presentation.main" if part == "ppt/presentation.xml" else part.split("/")[1][:-1]
                overrides.append(f'<Override PartName="/{part}" ContentType="{content}{kind}+xml"/>')
        z.writestr("[Content_Types].xml", f'<Types xmlns="{BASE}package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   + "".join(overrides) + '</Types>')


class TitleChecks(unittest.TestCase):
    def test_plain_textbox(self):
        high = '<a:xfrm><a:off x="70" y="86"/><a:ext cx="1200" cy="80"/></a:xfrm>'
        low = high.replace('y="86"', 'y="720"')
        markup = shape(["训练集与测试集的差异"], "", "TextBox 8", high)
        markup += shape(["参考资料"], "", "TextBox 9", low, ident=3)
        markup = markup.replace("<a:r>", '<a:r><a:rPr sz="2800" b="1"/>')
        root = ET.fromstring(xml("sld", markup))
        self.assertEqual(find_title(root, None, (1600, 900)), "训练集与测试集的差异")

    def test_inherited_placeholder(self):
        root = ET.fromstring(xml("sld", shape(["研究对象与任务"])))
        self.assertEqual(find_title(root, ET.fromstring(LAYOUT), (1600, 900)), "研究对象与任务")

    def test_measures_not_titles(self):
        for text in ("98.55%", "2.74 h", "85.86/98.33", "0.99 – 1.00", "８ GB",
                     "10 ms–20 ms", "25 ms / 20 ms", "16 kHz, 20 ms", "128 维",
                     "3.18 亿", "10,000 条", "2025年10月", "3.5× 加速"):
            with self.subTest(value=text):
                pos = '<a:xfrm><a:off x="10" y="50"/><a:ext cx="1200" cy="80"/></a:xfrm>'
                root = ET.fromstring(xml("sld", shape([text], name="Title", pos=pos)))
                self.assertEqual(find_title(root, None, (1600, 900)), "")

    def test_chapter_banner(self):
        pos = '<a:xfrm><a:off x="10" y="50"/><a:ext cx="1200" cy="80"/></a:xfrm>'
        for title in ("Part 02", "第二章 研究方法"):
            banner = shape([title])
            page = shape(["2.1 吞吐量与请求延迟"], 'idx="42"', "Title", pos)
            for content, correct in [(banner, title), (banner+page, "2.1 吞吐量与请求延迟")]:
                root = ET.fromstring(xml("sld", content))
                self.assertEqual(find_title(root, ET.fromstring(LAYOUT), (1600, 900)), correct)

    def test_research_question_and_nonblocking_advice(self):
        content = shape(["颜色"]).replace("<a:r>", '<a:r><a:rPr><a:solidFill>'
                            '<a:srgbClr val="BC1D2C"/></a:solidFill></a:rPr>')
        self.assertTrue(red_text(ET.fromstring(xml("sld", content))))
        title = "1.2 为什么深层普通网络会出现训练退化？"
        slide = Slide(2, title, True, Counter(), Notes("讲解详情", True), [title, "字"*321], red=True)
        report = Report()
        with redirect_stdout(StringIO()) as output:
            inventory([slide], report)
        self.assertEqual(report.status, 0)
        self.assertIn("红字页", output.getvalue())
        self.assertIn("321", output.getvalue())


class StrictChecks(unittest.TestCase):
    def test_native_equation_requirement(self):
        slide = Slide(1, "残差计算", True, Counter(), Notes("说明相加", True), ["y = x + F(x)"])
        hidden = Slide(2, "备用", False, Counter(oMath=1), Notes(), [])
        with redirect_stdout(StringIO()) as output:
            report = Report()
            inventory([slide, hidden], report)
            self.assertIn("纯文本公式", output.getvalue())
            self.assertEqual(report.status, 0)
            inventory([slide, hidden], report, require_math=True)
            self.assertEqual(report.status, 2)
            slide.counts["oMath"] = 1
            ok = Report()
            inventory([slide, hidden], ok, require_math=True)
            self.assertEqual(ok.status, 0)

    def test_placeholder_notes(self):
        for cue, source in (("此页暂无讲解", "无"), ("本页无须讲解。", "（暂无）"),
                            ("待填写讲解内容", "未提供"), ("No speaker notes", "N/A"),
                            ("单击此处添加备注", "同上"), ("详见论文原文", "见上页")):
            with self.subTest(cue=cue, source=source):
                result = parse_notes(["讲解提示：" + cue, "资料来源：" + source])
                self.assertFalse(result.cue)
                self.assertFalse(result.source)
        # Discard a placeholder by itself, not a real explanation with the
        # same prefix. A valid URL still counts as a source, never as a cue.
        valid = parse_notes(["讲解提示", "无监督学习不依赖类别标签。", "资料来源：无监督学习综述，图 2"])
        self.assertTrue(valid.cue)
        self.assertTrue(valid.source)
        self.assertTrue(parse_notes(["此处填写的超参数取值均固定为默认配置。"]).cue)
        self.check(1, notes=NOTES[:2] + ("此页暂无讲解",) + NOTES[3:])
        self.check(1, notes=NOTES[:2] + (NOTES[2] + "\n资料来源：无",) + NOTES[3:], source=False)

    def test_auxiliary_numbers(self):
        master = ET.fromstring(xml("sldMaster", shape(["CVPR 2016"], 'type="ftr"')))
        layout = ET.fromstring(xml("sldLayout", shape(["1"], 'type="sldNum"')))
        equation = '<a:p><m:oMath xmlns:m="urn:math"><m:r><m:t>2.4048</m:t></m:r></m:oMath></a:p>'
        root = ET.fromstring(xml("sld", equation))
        extra = optional_numbers(root, layout, master, 123)
        slide = Slide(123, "Result", True, Counter(), Notes(), ["Result"], extra)
        text = "Result\nCVPR 2016\n123\n2.4048"
        for chart, suffix, code in ((0, "", 0), (0, "\n99.99%", 2),
                                    (0, "\n2.4048", 2), (1, "\n50%\n100%", 2)):
            with self.subTest(chart=chart, suffix=suffix), redirect_stdout(StringIO()):
                slide.counts["chart"] = chart
                report = Report()
                check_text(slide, text + suffix, report)
                self.assertEqual(report.status, code)
        labels = Counter(["50%", "100%"])
        with redirect_stdout(StringIO()):
            report = Report()
            check_text(slide, text + "\n50%\n100%", report, labels)
            self.assertEqual(report.status, 0)
            check_text(slide, text + "\n50%\n100%\n100%", report, labels)
            self.assertEqual(report.status, 2)

    def test_inline_math_keeps_prose(self):
        eq = ('</a:t></a:r><a14:m xmlns:a14="urn:office" xmlns:m="urn:math">'
              '<m:oMath><m:r><m:t>x</m:t></m:r></m:oMath></a14:m><a:r><a:t>')
        node = ET.fromstring(xml("sld", shape(["变量@的定义", "固定@后记录 15 次"]).replace("@", eq)))
        parts = find_title(node, ET.fromstring(LAYOUT), (1600, 900), parts=True)
        slide = Slide(1, " ".join(parts), True, Counter(), Notes(), list(paragraphs(node)), title_parts=parts)
        self.assertEqual(slide.lines, ["变量", "的定义", "固定", "后记录 15 次"])
        text = "变量 x 的定义\n固定 x 后记录 15 次"
        self.assertTrue(title_matches(slide, text))
        self.assertFalse(title_matches(slide, "的定义 x 变量"))
        with redirect_stdout(StringIO()):
            report = Report()
            check_text(slide, text, report)
            self.assertEqual(report.status, 0)
            check_text(slide, text.replace("15", "85"), report)
            self.assertEqual(report.status, 2)

    def test_script_order_does_not_mask_changes(self):
        lines = ["保留上一轮的特征提取器 Φₜ₋₁ 进行对照", "测量值 21 ms"]
        slide = Slide(3, "观测", True, Counter(), Notes(), lines)
        for rendered, code in [("Φ₁\nₜ₋", 1), ("Φₜ₋₂", 2), ("Φₜ₊₁", 2)]:
            with self.subTest(rendered=rendered), redirect_stdout(StringIO()):
                report = Report()
                check_text(slide, "\n".join(lines).replace("Φₜ₋₁", rendered), report)
                self.assertEqual(report.status, code)

    def test_signed_deltas_and_short_counts(self):
        lines = ["实验组与基线的差值", "−3.51 个百分点", "34 层", "2 组"]
        slide = Slide(1, lines[0], True, Counter(), Notes(), lines)
        for before, after, status in (("−", "-", 0), ("−", "+", 2), ("−", "", 2),
                                      ("34", "50", 2), ("2 组", "3 组", 2)):
            with self.subTest(value=after), redirect_stdout(StringIO()):
                report = Report()
                check_text(slide, "\n".join(lines).replace(before, after), report)
                self.assertEqual(report.status, status)

    def test_loss_of_conclusion_in_dense_slide(self):
        lines = ["对照实验"*80, "比较模型时固定输入序列和请求率，仅改变批量大小，以排除不同负载下排队时间的影响。"]
        report = Report()
        with redirect_stdout(StringIO()):
            check_text(Slide(1, "实验", True, Counter(), Notes(), lines), lines[0], report)
        self.assertEqual(report.status, 2)

    def test_soft_breaks_in_notes(self):
        note = shape(["讲解提示", "资料来源", "https://example.org"], 'type="body"')
        note = note.replace("</a:p><a:p>", "<a:br/>")
        result = read_notes(ET.fromstring(xml("notes", note)))
        self.assertTrue(result.source)
        self.assertFalse(result.cue)

    def check(self, status, *, pages=None, strict=True, logo=False, **options):
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "test.pptx"
            build_deck(deck, **options)
            cmd = [sys.executable, "-B", str(SCRIPTS / "check_deck.py"), str(deck)]
            if strict:
                cmd.append("--strict")
            if pages is not None:
                pdf = deck.with_suffix(".pdf")
                with fitz.open() as doc:
                    for lines in pages:
                        page = doc.new_page(width=960, height=540)
                        if logo:
                            page.draw_rect((800, 20, 925, 64), fill=(.04, .37, .56))
                        for idx, text in enumerate(lines):
                            page.insert_text((60, 80 + idx * 96), text, fontsize=22)
                    doc.save(str(pdf))
                cmd.extend(["--pdf", str(pdf)])
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            output = run.stdout + run.stderr
            self.assertEqual(run.returncode, status, output)
            self.assertIn(("检查通过", "需要人工复核", "检查失败")[status], output, output)

    def test_notes(self):
        self.check(0)
        with self.subTest(case="link only"):
            self.check(1, notes=NOTES[:2] + ("",) + NOTES[3:])
        with self.subTest(case="missing source"):
            self.check(1, source=False)
        with self.subTest(case="same explanation, different links"):
            self.check(1, notes=NOTES[:3] + (NOTES[2],) + NOTES[4:])
        with self.subTest(case="only ordinals differ"):
            self.check(1, notes=NOTES[:2]+("本页介绍实验第 1 组的结果分析", "本页介绍实验第 2 组的结果分析")+NOTES[4:])
        self.assertNotEqual(parse_notes(["延迟为 10 毫秒"]).cue, parse_notes(["延迟为 12 毫秒"]).cue)

    @unittest.skipIf(fitz is None, "PDF cases require PyMuPDF")
    def test_pdf_only_additions(self):
        for extra in ("99.99%", "10.27%", "7.14", "73,728", "85"):
            with self.subTest(extra=extra):
                self.check(2, pages=PAGES[:2] + (PAGES[2] + (extra,),) + PAGES[3:])
        self.check(0, pages=PAGES[:2] + (PAGES[2] + ("3",),) + PAGES[3:])
        # A missing small count must not downgrade an unrelated added percentage.
        changed = ("Response time", "Median latency fell from 21 ms to 8 ms.", "99.99%")
        self.check(2, pages=PAGES[:3] + (changed,) + PAGES[4:])

    @unittest.skipIf(fitz is None, "PDF cases require PyMuPDF")
    def test_default_mode_and_logo_only(self):
        self.check(0, pages=PAGES, strict=False)
        self.check(2, pages=PAGES[:2] + (PAGES[3], PAGES[2], PAGES[4]), strict=False)
        data = tuple(s.replace("15 ms", "85 ms") for s in PAGES[3])
        self.check(2, pages=PAGES[:3]+(data,)+PAGES[4:], strict=False)
        for strict in (False, True):
            for i in (0, 1, 4):
                self.check(2, pages=PAGES[:i]+((),)+PAGES[i+1:], logo=True, strict=strict)

    @unittest.skipIf(fitz is None, "PDF cases require PyMuPDF")
    def test_projected_pdf(self):
        self.check(0, pages=PAGES)
        self.check(0, pages=PAGES[:2] + PAGES[3:], hidden=(3,))
        changed_text = (PAGES[2][0], "A different workload was tested.", PAGES[2][2])
        self.check(2, pages=PAGES[:2] + (changed_text,) + PAGES[3:])
        small_change = PAGES[2][:2] + ("Estimated rate: 10.27%",)
        self.check(1, pages=PAGES[:2] + (small_change,) + PAGES[3:])
        # A changed short value must fail even when the rest of the slide matches.
        bad_data = tuple(s.replace("10.27%", "99.99%") for s in PAGES[2])
        cases = {
            "page count": PAGES[:-1],
            "swapped pages": PAGES[:2] + (PAGES[3], PAGES[2], PAGES[4]),
            "blank cover": ((),) + PAGES[1:],
            "blank contents": (PAGES[0], ()) + PAGES[2:],
            "blank closing": PAGES[:-1] + ((),),
            "wrong percentage": PAGES[:2] + (bad_data,) + PAGES[3:],
        }
        for name, pages in cases.items():
            with self.subTest(case=name):
                self.check(2, pages=pages)


if __name__ == "__main__":
    unittest.main()
