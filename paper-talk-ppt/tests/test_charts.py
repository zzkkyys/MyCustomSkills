"""Synthetic PPTX → native chart → XLSX and PDF tests. No external decks needed."""
from collections import Counter
from io import BytesIO
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_deck import numbers
from deck_charts import check_charts, read_charts

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None


def package(parts):
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        for path, data in parts.items():
            z.writestr(path, data)
    return buf.getvalue()


def chart(cache="0.055", cell="0.0550", category="Layer 4", labels=True, external=False, auto=False):
    # The embedded workbook uses a quoted sheet name, shared strings,
    # an inline string, a horizontal range and columns beyond Z.
    book = package({
        "xl/workbook.xml": '<workbook xmlns:r="rel"><sheets><sheet name="Chart Data" r:id="w"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="w" Target="worksheets/s.xml"/></Relationships>',
        "xl/sharedStrings.xml": f"<sst><si><t>{category}</t></si></sst>",
        "xl/worksheets/s.xml": f"""<worksheet><sheetData>
          <row r="2"><c r="AA2" t="s"><v>0</v></c><c r="AB2" t="inlineStr"><is><t>Layer 8</t></is></c></row>
          <row r="3"><c r="AA3"><v>{cell}</v></c><c r="AB3"><v>0.10005</v></c></row>
          </sheetData></worksheet>"""
    })
    slide = ET.fromstring("""<sld xmlns:r="rel"><graphicFrame>
        <xfrm><off x="50" y="50"/><ext cx="300" cy="200"/></xfrm>
        <graphic><graphicData><chart r:id="c"/></graphicData></graphic></graphicFrame></sld>""")
    link = ('TargetMode="External" Target="https://example.invalid/data.xlsx"' if external
            else 'Target="../embeddings/data.xlsx"')
    first = f'<pt idx="0"><v>{cache}</v></pt>' if cache is not None else ""
    scaling = '<scaling/>' if auto else (
        '<scaling><min val="0"/><max val="0.2"/></scaling><majorUnit val="0.1"/>')
    data = package({
        "ppt/embeddings/data.xlsx": book,
        "ppt/charts/_rels/c.xml.rels": f'<Relationships><Relationship Id="x" {link}/></Relationships>',
        "ppt/charts/c.xml": f"""<chartSpace xmlns="chart" xmlns:r="rel">
          <chart><plotArea><barChart><barDir val="col"/><ser>
            <cat><strRef><f>'Chart Data'!$AA$2:$AB$2</f><strCache>
              <pt idx="0"><v>Layer 4</v></pt><pt idx="1"><v>Layer 8</v></pt>
            </strCache></strRef></cat>
            <val><numRef><f>'Chart Data'!$AA$3:$AB$3</f><numCache>
              <formatCode>0.00%</formatCode>{first}<pt idx="1"><v>0.10005</v></pt>
            </numCache></numRef></val>
          </ser><dLbls><showVal val="{int(labels)}"/></dLbls></barChart>
          <catAx><scaling><orientation val="minMax"/></scaling></catAx>
          <valAx>{scaling}<axPos val="l"/><numFmt formatCode="0%"/></valAx>
          </plotArea></chart><externalData r:id="x"/></chartSpace>"""
    })
    with ZipFile(BytesIO(data)) as z:
        return read_charts(z, slide, {"c": ("chart", "ppt/charts/c.xml")}, (400, 400))


class Charts(unittest.TestCase):
    def setUp(self):
        self.errors, self.warnings = [], []

    def issue(self, text, failure=False):
        (self.errors if failure else self.warnings).append(text)

    def test_cache_and_sheet(self):
        self.assertFalse(check_charts(1, chart(), self))
        self.assertEqual(self.errors + self.warnings, [])
        for change in (dict(cache="0.999"), dict(cell="0.999"), dict(category="Layer 9"), dict(cache=None)):
            with self.subTest(change=change):
                self.errors.clear()
                check_charts(1, chart(**change), self)
                self.assertTrue(self.errors)
                self.assertIn("Chart Data", self.errors[0])

    def test_external_data_is_not_opened(self):
        check_charts(1, chart(external=True), self)
        self.assertFalse(self.errors)
        self.assertIn("外部数据源", self.warnings[0])

    def test_zero_for_blank_is_flagged_for_review(self):
        check_charts(1, chart(cache="0", cell=""), self)
        self.assertFalse(self.errors)
        self.assertIn("工作簿为空", self.warnings[0])

    @unittest.skipUnless(fitz, "PyMuPDF not installed")
    def test_pdf_allowance_is_bounded_by_chart_and_count(self):
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=400)
            page.insert_text((60, 90), "Layer 4   Layer 8\n0%  10%  20%\n5.50%   10.01%")
            self.assertEqual(check_charts(1, chart(), self, page), numbers(page.get_text()))
            self.assertFalse(self.errors + self.warnings)
            page.insert_text((60, 180), "5.50%  99.99%  85")
            page.insert_text((60, 350), "5.50%  99.99%  85")
            allowed = check_charts(1, chart(), self, page, tokenize=numbers)
            self.assertEqual(numbers(page.get_text()) - allowed, Counter({"5.50%": 2, "99.99%": 2, "85": 2}))

    @unittest.skipUnless(fitz, "PyMuPDF not installed")
    def test_changed_label_cannot_be_masked_by_prose(self):
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=400)
            page.insert_text((60, 90), "99.90%   10.01%")
            page.insert_text((60, 350), "Original rate 5.50%")
            allowed = check_charts(7, chart(), self, page)
            self.assertIn("5.50%", self.errors[0])
            self.assertEqual(allowed, Counter({"10.01%": 1}))

    @unittest.skipUnless(fitz, "PyMuPDF not installed")
    def test_swapped_labels(self):
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=400)
            page.insert_text((60, 90), "10.01%")
            page.insert_text((240, 90), "5.50%")
            check_charts(1, chart(), self, page)
            self.assertIn("顺序", self.errors[0])

    @unittest.skipUnless(fitz, "PyMuPDF not installed")
    def test_automatic_axis_requires_aligned_regular_ticks(self):
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=400)
            for y, value in ((80, "20%"), (120, "10%"), (160, "0%")):
                page.insert_text((60, y), value)
            page.insert_text((190, 160), "15%")
            allowed = check_charts(1, chart(labels=False, auto=True), self, page)
            self.assertFalse(self.errors + self.warnings)
            self.assertEqual(numbers(page.get_text()) - allowed, Counter({"15%": 1}))

    @unittest.skipUnless(fitz, "PyMuPDF not installed")
    def test_unlabelled_series_cannot_consume_numbers(self):
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=400)
            page.insert_text((60, 90), "Layer 4   Layer 8\n0%   10%   20%\n5.50%")
            allowed = check_charts(1, chart(labels=False), self, page)
            self.assertFalse(self.errors + self.warnings)
            self.assertEqual(numbers(page.get_text()) - allowed, Counter({"5.50%": 1}))


if __name__ == "__main__":
    unittest.main()
