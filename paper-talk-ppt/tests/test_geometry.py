"""Pair synthetic slide objects with in-memory PDFs, including positive controls."""
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from deck_geometry import check_geometry, collect_geometry


def box(x, y, w=160, h=50):
    return f'<xfrm><off x="{x}" y="{y}"/><ext cx="{w}" cy="{h}"/></xfrm>'


def text(value):
    return f"<txBody><p><r><t>{value}</t></r></p></txBody>"


def slide(shapes):
    return ET.fromstring(f"<sld><cSld><spTree>{shapes}</spTree></cSld></sld>")


@unittest.skipUnless(fitz and hasattr(fitz, "open"), "requires PyMuPDF")
class GeometryChecks(unittest.TestCase):
    def setUp(self):
        self.doc = fitz.open()
        self.addCleanup(self.doc.close)

    def issue(self, message, failure=False):
        self.issues.append((message, failure))

    def compare(self, shapes, items=(), draw=None, layout=None, preview=False):
        page = self.doc.new_page(width=400, height=240)
        for point, value in items:
            page.insert_text(point, value)
        if draw:
            draw(page)
        data = collect_geometry(slide(shapes), layout, (400, 240))
        self.issues = []
        pix = page.get_pixmap(colorspace=fitz.csGRAY) if preview else None
        check_geometry(2, data, self, page, pix)
        return self.issues

    def test_table_rows_and_columns(self):
        def pair(a, b):
            return f'<tr h="50"><tc>{text(a)}</tc><tc>{text(b)}</tc></tr>'
        table = (f'<graphicFrame>{box(40, 60, 320, 100)}<tbl><tblGrid>'
                 '<gridCol w="160"/><gridCol w="160"/></tblGrid>'
                 f'{pair("28.54%", "25.03%")}{pair("34.11%", "15.07%")}</tbl></graphicFrame>')
        original = ["28.54%", "25.03%", "34.11%", "15.07%"]
        points = [(60, 90), (220, 90), (60, 140), (220, 140)]
        self.assertFalse(self.compare(table, reversed(list(zip(points, original)))))
        for i in (1, 2, 3):
            swapped = original.copy()
            swapped[0], swapped[i] = swapped[i], swapped[0]
            issues = self.compare(table, zip(points, swapped))
            self.assertTrue(any("表格" in msg and bad for msg, bad in issues))

    def test_condition_labels_with_layout_and_reflow(self):
        def shape(n, content):
            return f'<sp><nvSpPr><nvPr><ph idx="{n}"/></nvPr></nvSpPr>{content}</sp>'
        layout = slide(shape(1, f"<spPr>{box(40, 60)}</spPr>") +
                       shape(2, f"<spPr>{box(200, 60)}</spPr>"))
        labels = shape(1, text("Baseline")) + shape(2, text("Proposed"))
        for coords in ([(60, 90), (220, 90)], [(5, 15), (5, 33)]):
            self.assertFalse(self.compare(labels, zip(coords, ["Baseline", "Proposed"]), layout=layout))
            issues = self.compare(labels, zip(coords, ["Proposed", "Baseline"]), layout=layout)
            self.assertTrue(any("文本框" in msg and bad for msg, bad in issues))

    def test_units_without_coordinates(self):
        for before, after in (("40 m", "40 ms"), ("21 ms", "21 s"), ("16 kHz", "16 Hz")):
            shapes = f"<sp>{text(before)}</sp>"
            self.assertFalse(self.compare(shapes, [((20, 50), before.replace(' ', ''))]))
            issues = self.compare(shapes, [((20, 50), after)])
            self.assertTrue(any("单位" in msg and bad for msg, bad in issues))

    def test_units_next_to_inline_math(self):
        shapes = (f"<sp><spPr>{box(40, 60)}</spPr><txBody><p>"
                  "<r><t>Time </t></r><oMath><r><t>x</t></r></oMath>"
                  "<r><t> = 40</t></r><r><t>ms</t></r></p></txBody></sp>")
        self.assertFalse(self.compare(shapes, [((60, 90), "Time x = 40 ms")]))
        lost = self.compare(shapes, [((60, 90), "Time = 40 ms")])
        self.assertTrue(any("行内公式缺失" in msg and bad for msg, bad in lost))
        issues = self.compare(shapes, [((60, 90), "Time x = 40 m")])
        self.assertTrue(any("单位" in msg and bad for msg, bad in issues))

    def test_only_corner_logo_vs_rasterized_body(self):
        shapes = f"<sp>{text('Analysis')}</sp>"
        issues = self.compare(shapes, draw=lambda p: p.draw_rect((320, 10, 390, 35), fill=(0, .2, .4)))
        self.assertTrue(any("空白" in msg and bad for msg, bad in issues))
        source = self.doc.new_page(width=400, height=240)
        source.insert_text((60, 140), "Analysis")
        image = source.get_pixmap().tobytes("png")
        self.assertFalse(self.compare(shapes, draw=lambda p: p.insert_image(p.rect, stream=image)))

    def test_missing_picture_and_math(self):
        shapes = (f'<pic><spPr>{box(40, 60)}</spPr></pic>'
                  f'<AlternateContent><Choice><sp><spPr>{box(200, 60)}</spPr>'
                  '<txBody><p><oMath><r><t>x=2</t></r></oMath></p></txBody>'
                  '</sp></Choice></AlternateContent>')
        def plot(p):
            p.draw_line((50, 100), (150, 65))
        caption = [((40, 25), "Study")]
        formula = [((230, 90), "x = 2")]
        self.assertFalse(self.compare(shapes, caption + formula, plot))
        self.assertEqual(len(self.compare(shapes, caption)), 2)
        self.assertTrue(any("图片" in msg and bad for msg, bad in self.compare(shapes, caption + formula)))
        self.assertTrue(any("独立公式" in msg and bad for msg, bad in self.compare(shapes, caption, plot)))

    def test_picture_covered_by_opaque_overlay(self):
        def draw(page):
            page.draw_line((50, 100), (150, 65))
            page.draw_rect((40, 60, 200, 110), color=None, fill=(1, 1, 1))
        picture = f'<pic><spPr>{box(40, 60)}</spPr></pic>'
        issues = self.compare(picture, [((40, 25), "Study")], draw, preview=True)
        self.assertTrue(any("图片" in msg and bad for msg, bad in issues))
