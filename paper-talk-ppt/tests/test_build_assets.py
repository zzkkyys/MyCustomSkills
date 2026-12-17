"""Checks for the portable helpers. Optional renderers are tested if installed."""
from importlib.util import find_spec
from itertools import combinations
from pathlib import Path
import shutil
import sys
import unittest
from io import BytesIO
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_assets as assets


class Assets(unittest.TestCase):
    @unittest.skipUnless(find_spec("pptx"), "Native tables require python-pptx")
    def test_native_comparison_round_trip(self):
        from pptx import Presentation
        deck = Presentation()
        deck.slide_width, deck.slide_height = 12192000, 6858000
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        settings = dict(metric="错误率", unit="%", better="lower")
        for bad in ([("A", 12, 11.999)], [("A", 12, 10)]*10):
            with self.assertRaises(ValueError):
                assets.comparison_table(slide, bad, **settings)
        self.assertEqual(len(slide.shapes), 0)
        assets.comparison_table(slide, [("A", 12, 9), ("B", 7.03, 10.54), ("C", 5, 5)], **settings)
        buf = BytesIO()
        deck.save(buf)
        frame = Presentation(buf).slides[0].shapes[0]
        table = frame.table
        self.assertEqual(frame.width, 1160*9525)
        self.assertEqual(table.cell(0, 3).text, "差值（百分点）")
        for i, (diff, label, color) in enumerate([("-3.00", "改善", "0D6E6E"),
                                                 ("+3.51", "退化", "BC1D2C"),
                                                 ("0.00", "持平", "253C49")], 1):
            self.assertEqual(table.cell(i, 3).text, diff)
            self.assertEqual(table.cell(i, 4).text, label)
            self.assertEqual(str(table.cell(i, 3).text_frame.paragraphs[0].runs[0].font.color.rgb), color)

    def test_layout_regions(self):
        self.assertEqual(len(assets.LAYOUTS), 5)
        for name in assets.LAYOUTS:
            boxes = assets.layout(name, 1920, 1080)
            for region in boxes.values():
                self.assertGreater(region["width"], 0)
                self.assertGreater(region["height"], 0)
                self.assertGreaterEqual(min(region["left"], region["top"]), 0)
                self.assertLessEqual(region["left"] + region["width"], 1920)
                self.assertLessEqual(region["top"] + region["height"], 1080)
            for a, b in combinations(boxes.values(), 2):
                self.assertTrue(a["left"] + a["width"] <= b["left"]
                                or b["left"] + b["width"] <= a["left"]
                                or a["top"] + a["height"] <= b["top"]
                                or b["top"] + b["height"] <= a["top"])
        with self.assertRaises(ValueError):
            assets.layout("figure", 1024, 768)

    def test_table(self):
        rows = [["模型", "控制条件说明", "EER"], ["A", "固定训练集", "9.8%"]]
        widths = assets.column_widths(rows)
        self.assertAlmostEqual(sum(widths), 1160)
        self.assertGreater(widths[1], widths[0])
        up = assets.delta_style(10, 9, better="lower")
        down = assets.delta_style(10, 9, better="higher")
        self.assertEqual(up["delta"], down["delta"])
        self.assertEqual((up["label"], down["label"]), ("改善", "退化"))
        self.assertNotEqual(up["color"], down["color"])
        self.assertEqual(assets.delta_style(10, 10, better="higher")["label"], "持平")
        self.assertFalse(assets.delta_style(10, 9.99, better="lower", tolerance=.1)["bold"])
        with self.assertRaises(ValueError):
            assets.delta_style(10, 9, better="automatic")
        with self.assertRaises(ValueError):
            assets.column_widths([["a"], ["b", "c"]])

    def test_vectors(self):
        self.assertEqual(len(set(assets.ring_map([1, 3, 2, 1, 2, 3]).values())), 3)
        vectors = [[2, 0], [-1, 2], [0, 1]]
        expected = [[4, -2, 0], [-2, 5, 2], [0, 2, 1]]
        self.assertEqual(assets.gram(vectors, expected), expected)
        for bad in ([], [1, -2], [0, 3], [1, float("nan")], [1, 1.001]):
            with self.assertRaises(ValueError):
                assets.ring_map(bad)
        for bad in ([], [[0], [1, 2]], [[float("inf")]]):
            with self.assertRaises(ValueError):
                assets.gram(bad)
        expected[0][1] = 2
        with self.assertRaises(ValueError):
            assets.gram(vectors, expected)
        expected[1][0] = 2  # symmetric but still inconsistent with X X^T
        with self.assertRaises(ValueError):
            assets.gram(vectors, expected)

    @unittest.skipUnless(find_spec("matplotlib"), "Plot tests require Matplotlib")
    def test_reproducible_art(self):
        for kind, vectors, prefix, count in (("rings", [1, 2, 2, 3], "ring-", 3),
                                              ("gram", [[1, 1], [-1, 1]], "dot-", 4)):
            svg = assets.diagram(kind, vectors, "svg")
            self.assertEqual(svg, assets.diagram(kind, vectors, "svg"))
            root = ET.fromstring(svg)
            self.assertEqual(sum(t.get("id", "").startswith(prefix) for t in root.iter()), count)
            self.assertIsNone(root.find(".//{*}text"))
            png = assets.diagram(kind, vectors, "png")
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(int.from_bytes(png[16:20], "big"), 1800)
        with self.assertRaises(ValueError):
            assets.diagram("gram", [[2]], limit=1)

    @unittest.skipUnless(shutil.which("pandoc"), "OMML tests require Pandoc")
    def test_omml_in_textbox(self):
        slide = f'''<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
          xmlns:a="{assets.A}"><p:txBody><a:p>
          <a:r><a:t>保留前文</a:t></a:r>
          <a:r><a:rPr sz="2200"/><a:t>FORMULA</a:t></a:r>
          <a:r><a:t>保留后文</a:t></a:r></a:p></p:txBody></p:sp>'''
        root = ET.fromstring(assets.insert_equation(slide, "FORMULA", r"\frac{x_1}{y^2}"))
        ns = {"a": assets.A, "a14": assets.A14, "m": assets.M}
        self.assertIsNotNone(root.find(".//a:p/a14:m/m:oMath/m:f", ns))
        self.assertEqual(root.find(".//m:r/a:rPr", ns).get("sz"), "2200")
        self.assertEqual([x.text for x in root.findall(".//a:r/a:t", ns)], ["保留前文", "保留后文"])
        block = ET.fromstring(assets.omml("y=x+F(x)", display=True))
        self.assertIsNotNone(block.find("m:oMathPara/m:oMath", ns))
        with self.assertRaises(ValueError):
            assets.insert_equation(slide, "missing", "x")
        with self.assertRaises(ValueError):
            assets.omml(r"\unsupportedMathMacro{x}")


if __name__ == "__main__":
    unittest.main()
