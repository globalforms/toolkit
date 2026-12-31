import unittest
from importlib.util import find_spec

if any(find_spec(name) is None for name in ("pymupdf", "cv2", "numpy")):
    raise unittest.SkipTest(
        "Install pilot/recovery/requirements.txt for geometry tests"
    )

import pymupdf as pdf
from refine import controls, ordered_matches, refine_page


class RefinementTests(unittest.TestCase):
    def test_column_preserves_order_when_nearest_row_is_wrong(self):
        targets = [pdf.Rect(50, y, 60, y + 10) for y in (50, 70, 90)]
        boxes = {i: pdf.Rect(50, y, 60, y + 10) for i, y in enumerate((33, 51, 74))}
        self.assertEqual(
            dict(ordered_matches(boxes, targets[::-1])), dict(enumerate(targets))
        )

    def test_unequal_column_abstains(self):
        boxes = {"a": pdf.Rect(50, 50, 60, 60)}
        self.assertEqual(
            list(
                ordered_matches(boxes, [pdf.Rect(50, y, 60, y + 10) for y in (40, 60)])
            ),
            [],
        )

    def test_digit_run(self):
        with pdf.open() as doc:
            page = doc.new_page()
            for x in (20, 35, 55):
                widget = pdf.Widget()
                widget.field_type = pdf.PDF_WIDGET_TYPE_TEXT
                widget.field_name = str(x)
                widget.rect = pdf.Rect(x, 20, x + 10, 35)
                page.add_widget(widget)
            self.assertEqual(
                list(controls(page)), [("entry", pdf.Rect(20, 20, 65, 35))]
            )

    def test_blank_cell_only(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.draw_rect((20, 30, 100, 50))
            page.draw_rect((120, 30, 200, 50))
            page.insert_text((125, 44), "Caption")
            spec = {
                "fields": {"f": {"type": "text", "regions": ["a", "b"]}},
                "regions": {
                    "a": {"page": 1, "bbox": [20, 37, 80, 20]},
                    "b": {"page": 1, "bbox": [120, 37, 80, 20]},
                },
            }
            result, changes = refine_page(spec, page)
            self.assertEqual(set(changes), {"a"})
            self.assertAlmostEqual(result["regions"]["a"]["bbox"][1], 30, delta=1)
            self.assertEqual(spec["regions"]["a"]["bbox"][1], 37)
            self.assertEqual(result["fields"], spec["fields"])

    def test_prediction_run_requires_matching_pdf(self):
        import hashlib
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from probes import example
        from refine import main

        with TemporaryDirectory() as folder:
            run = Path(folder)
            source = run / "form.pdf"
            with pdf.open() as doc:
                doc.new_page()
                doc.save(source)
            key = hashlib.sha256(source.read_bytes()).hexdigest()
            (run / "metrics.json").write_text(json.dumps({"pdf_sha256": key}))
            (run / "prediction.json").write_text(example("text").model_dump_json())
            args = [str(source), folder, str(run / "out"), "1"]
            main(args)
            self.assertTrue((run / "out" / f"{key}-page-1.json").exists())
            source.write_bytes(b"wrong document")
            with self.assertRaisesRegex(ValueError, "Source mismatch"):
                main(args)
