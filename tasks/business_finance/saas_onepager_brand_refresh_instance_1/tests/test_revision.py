"""Offline component regressions; no renderer, agent, or remote Judge."""

import json
import re
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

import cv2
import fitz
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE

import onepager
import verify


EXPECTED = json.loads((verify.HERE / "expected.json").read_text())
REGIONS = {row["label"]: tuple(row[key] for key in "xywh")
           for row in json.loads((verify.HERE / "regions.json").read_text())["regions"]}
CARDS = [[item["label"], item["value"], EXPECTED["preserved_text"][f"kpi_footnote_{index}"]]
         for index, item in enumerate(EXPECTED["kpis"], 1)]
PLANS = [[item["plan"], item["price"].replace(" / ", "/"), EXPECTED["preserved_text"][f"includes_{index}"]]
         for index, item in enumerate(EXPECTED["pricing"], 1)]


def fixture(individual=False):
    presentation = Presentation()
    scale = 3360
    presentation.slide_width = 1530 * scale
    presentation.slide_height = 2721 * scale
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])

    def table(rows, box):
        grid = slide.shapes.add_table(len(rows), len(rows[0]), *(num * scale for num in box)).table
        for index, row in enumerate(rows):
            for column, content in enumerate(row):
                grid.cell(index, column).text = content

    if individual:
        for index, card in enumerate(CARDS):
            table([[value] for value in card], (92 + 434 * index, 1066, 376, 184))
    else:
        table(list(zip(*CARDS)), (92, 1066, 1244, 184))
    table(PLANS, (92, 2226, 1346, 244))
    data = CategoryChartData()
    data.categories = EXPECTED["chart"]["categories"]
    data.add_series("Throughput", EXPECTED["chart"]["values"])
    slide.shapes.add_chart(XL_CHART_TYPE.LINE, 92*scale, 1700*scale, 800*scale, 400*scale, data)
    stream = BytesIO()
    presentation.save(stream)
    return stream.getvalue()


def replace_part(package, name, transform):
    result = BytesIO()
    with zipfile.ZipFile(BytesIO(package)) as source, zipfile.ZipFile(result, "w") as target:
        for part in source.namelist():
            content = source.read(part)
            target.writestr(part, transform(content) if part == name else content)
    return result.getvalue()


class BusinessTests(unittest.TestCase):
    def check_bindings(self, deck):
        self.assertEqual(onepager.numeric_score(deck, EXPECTED)[0], 1)
        detail = onepager.text_score(deck, EXPECTED)[1]
        self.assertTrue(all(detail[key] for key in detail if key.startswith(("kpi_", "includes_"))))

    def test_tables(self):
        for individual in (True, False):
            deck = onepager.read_deck(fixture(individual))
            self.assertIsNone(onepager.structure_problem(deck))
            self.check_bindings(deck)
            for table in deck.tables:
                table.rows = list(map(list, zip(*table.rows)))
            self.check_bindings(deck)
            if individual:
                deck.tables.pop()
                self.assertIn("table", onepager.structure_problem(deck))

    def test_neighbor_swaps(self):
        deck = onepager.read_deck(fixture())
        for row in deck.tables[0].rows[1:]:
            row[0], row[1] = row[1], row[0]
        first, second, _ = deck.tables[1].rows
        first[1:], second[1:] = second[1:], first[1:]
        self.assertEqual(onepager.numeric_score(deck, EXPECTED)[0], 8/12)
        detail = onepager.text_score(deck, EXPECTED)[1]
        for prefix in ("includes_", "kpi_footnote_"):
            self.assertEqual([detail[prefix + str(num)] for num in (1, 2, 3)], [False, False, True])

    def test_complete_values_and_plan(self):
        deck = onepager.read_deck(fixture())
        deck.tables[0].rows[1][1] = "16.5 hrs"
        deck.tables[1].rows[1][0] = "Plus"
        deck.texts.append(onepager.TextBox(None, ["Growth snapshot"]))
        score, detail = onepager.numeric_score(deck, EXPECTED)
        self.assertEqual(score, 9/12)
        self.assertFalse(detail["plan_Growth"] or detail["kpi_2_value_in_card"])

    def test_live_boxes(self):
        deck = onepager.Deck(1, 1530, 2721, tables=[onepager.Table(None, PLANS)])
        deck.texts = [onepager.TextBox(None, card) for card in CARDS]
        self.check_bindings(deck)
        deck.texts = [onepager.TextBox((434*index, 1066+50*line, 376, 45), [content])
                      for index, (label, value, note) in enumerate(CARDS)
                      for line, content in enumerate((value, label, note))]
        self.check_bindings(deck)
        deck.texts[3].paragraphs = ["16.5 hrs"]
        deck.texts[2].box, deck.texts[5].box = deck.texts[5].box, deck.texts[2].box
        self.assertEqual(onepager.numeric_score(deck, EXPECTED)[0], 11/12)
        self.assertFalse(onepager.text_score(deck, EXPECTED)[1]["kpi_footnote_2"])

    def test_editable_chart(self):
        source = fixture()
        deck = onepager.read_deck(source)
        self.assertEqual(onepager.chart_score(deck, EXPECTED), (1, {"matched": True, "editing_data": "consistent"}))
        with zipfile.ZipFile(BytesIO(source)) as package:
            book = next(part for part in package.namelist() if part.endswith(".xlsx"))
        for name, before, after in (("worksheets/sheet1.xml", b">61<", b">55<"),
                                    ("sharedStrings.xml", b">Jan<", b">Dec<")):
            changed = replace_part(source, book, lambda data: replace_part(
                data, "xl/" + name, lambda xml: xml.replace(before, after)))
            self.assertEqual(onepager.chart_score(onepager.read_deck(changed), EXPECTED)[0], 0)
        chart = "ppt/charts/chart1.xml"
        native = replace_part(source, chart, lambda xml: re.sub(
            rb"<c:externalData\b.*?</c:externalData>", b"", xml, flags=re.S))
        self.assertEqual(onepager.chart_score(onepager.read_deck(native), EXPECTED),
                         (1, {"matched": True, "editing_data": "no linked workbook"}))
        broken = replace_part(source, chart, lambda xml: xml.replace(b'r:id="rId1"', b'r:id="missing"'))
        self.assertEqual(onepager.chart_score(onepager.read_deck(broken), EXPECTED)[0], 0)
        corrupt = replace_part(source, book, lambda data: b"incomplete workbook")
        self.assertEqual(onepager.chart_score(onepager.read_deck(corrupt), EXPECTED)[0], 0)

    def test_editable_cell_contents(self):
        source = fixture()
        with zipfile.ZipFile(BytesIO(source)) as package:
            book = next(part for part in package.namelist() if part.endswith(".xlsx"))
        cases = ((b"", 0), (b'<c r="B2" t="inlineStr"><is><t>pending</t></is></c>', 0),
                 (b'<c r="B2"><v>61.0</v></c>', 1), (b'<c r="B2"><f>60+1</f></c>', 1))
        for replacement, wanted in cases:
            def change(xml):
                updated, count = re.subn(rb'<c r="B2"[^>]*>.*?</c>', replacement, xml)
                self.assertEqual(count, 1)
                return updated

            changed = replace_part(source, book, lambda data: replace_part(data, "xl/worksheets/sheet1.xml", change))
            deck = onepager.read_deck(changed)
            self.assertEqual(onepager.chart_score(deck, EXPECTED)[0], wanted)
            self.check_bindings(deck)


class VisualTests(unittest.TestCase):
    def test_export_and_hero_evidence(self):
        product = Image.new("RGB", (1200, 760), "teal")
        reference = Image.new("RGB", verify.REF_SIZE, "white")
        reference.paste("teal", (108, 555, 1422, 1011))
        page = verify.fitted_reference(reference, product)
        self.assertEqual(page.getpixel((200, 700)), (255, 255, 255))
        self.assertEqual(page.getpixel((405, 700)), product.getpixel((0, 0)))
        font = ImageFont.load_default(size=25)
        draft = page.copy()
        for image, price in ((page, "$99"), (draft, "$79")):
            ImageDraw.Draw(image).text((400, 2300), price + " / store / month", font=font, fill="black")
            ImageDraw.Draw(image).text((565, 1150), "6.5 hrs", font=font, fill="black")
        stale_kpi = page.copy()
        stale_kpi.paste("white", (560, 1145, 810, 1200))
        ImageDraw.Draw(stale_kpi).text((565, 1150), "16.5 hrs", font=font, fill="black")
        wrong = page.copy()
        wrong.paste("maroon", (405, 555, 1125, 1011))
        with fitz.open() as document:
            pdf = document.new_page(width=page.width, height=page.height)
            stream = BytesIO()
            page.save(stream, format="PNG")
            pdf.insert_image(pdf.rect, stream=stream.getvalue())
            raster = pdf.get_pixmap(matrix=fitz.Matrix(0.75, 0.75))
            via_pdf = Image.frombytes("RGB", (raster.width, raster.height), raster.samples)
        deck = onepager.read_deck(fixture())
        stale_crops = {"onepager_export_" + label: verify.export_crops(label, deck, page, stale, REGIONS)[1]
                       for label, stale in (("pricing_table", draft), ("kpi_cards", stale_kpi))}
        self.assertFalse(verify.match(page.resize((1800, 2721)), page)["ok"])
        for render, export, lost in ((page, page, None), (page, page.resize((540, 960)), None), (page, via_pdf, None),
                                     (page, draft, "pricing_table"), (page, stale_kpi, "kpi_cards"),
                                     (wrong, wrong, "hero_render")):
            self.assertTrue(verify.match(export, render)["ok"])

            def ask(name, prompt, files, schema=None):
                if schema:
                    self.assertEqual(set(schema["required"]), {"headline_subheadline", "layout", "polish"})
                    return {key: {"answer": "YES", "reason": "fixture vote"} for key in schema["required"]}
                yes = True
                if name == "onepager_hero_render":
                    self.assertIn("side space", prompt)
                    with Image.open(files[0]) as whole, Image.open(files[3]) as asset:
                        self.assertEqual(asset.size, product.size)
                        yes = whole.getpixel((765, 700)) == asset.getpixel((0, 0))
                if name in stale_crops:
                    self.assertIn("checking digits and associations", prompt)
                    with Image.open(files[0]) as saved, Image.open(files[1]) as delivered:
                        self.assertNotEqual(saved.tobytes(), delivered.tobytes())
                        yes = delivered.tobytes() != stale_crops[name].tobytes()
                return {"answer": "YES" if yes else "NO", "reason": "fixture vote"}

            with tempfile.TemporaryDirectory() as work:
                result = verify.visual(ask, render, reference, reference, REGIONS, Path(work), export, product, deck)
            credited = result["detail"]["credited_regions"]
            self.assertEqual([key for key, value in credited.items() if not value], [lost] if lost else [])
            self.assertEqual(result["region_visual"], 0.9 if lost else 1)

    def test_shifted_price_table(self):
        deck = onepager.Deck(1, 500, 1000, tables=[onepager.Table((40, 590, 420, 65), PLANS)])
        page = Image.new("RGB", (500, 1000), "white")
        changed = page.copy()
        ImageDraw.Draw(changed).text((90, 615), "$79", fill="black")
        saved, delivered = verify.export_crops("pricing_table", deck, page, changed, REGIONS)
        self.assertNotEqual(saved.tobytes(), delivered.tobytes())

    def test_qr_payload(self):
        def page(message):
            image = Image.new("L", (450, 800), "white")
            code = Image.fromarray(cv2.QRCodeEncoder_create().encode(message))
            image.paste(code.resize((100, 100), Image.Resampling.NEAREST), (320, 690))
            return image

        self.assertEqual(verify.qr_agreement(page("one"), page("one")), "match")
        self.assertEqual(verify.qr_agreement(page("two"), page("one")), "mismatch")
        self.assertIn("visual", verify.qr_agreement(Image.new("L", (450, 800)), page("one")))


if __name__ == "__main__":
    unittest.main()
