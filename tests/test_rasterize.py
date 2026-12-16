"""Rasterizer checks: crop-frame exactness, rotation guard, page selection, determinism."""

from importlib.util import find_spec
from pathlib import Path
import struct
import unittest

from globalforms.rasterize import DEFAULT_MAX_EDGE_PX, RenderedPage, pdf_page_sizes, render_pdf

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "locker"


def synthetic_pdf(*, rotate=0):
    """One page: MediaBox 400x300, CropBox origin (100, 50) size 200x150, red 2pt-stroke
    rectangle at crop-relative top-left box [20, 60, 100, 60] (PDF coords 120 80 100 60)."""
    stream = b"q 1 0 0 1 0 0 cm 1 0 0 RG 2 w 120 80 100 60 re S Q"
    rotate_line = f"/Rotate {rotate} " if rotate else ""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 300]/CropBox[100 50 300 200] "
        b"/Contents 4 0 R" + rotate_line.encode() + b">>endobj\n"
        + b"4 0 obj<</Length " + str(len(stream)).encode() + b">>stream\n" + stream + b"\nendstream\nendobj\n"
        b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF"
    )


def two_page_pdf():
    """A valid two-page document reusing one page dictionary shape."""
    page_obj = (b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>")
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R 4 0 R]/Count 2>>endobj\n"
        b"3 0 obj" + page_obj + b"endobj\n"
        b"4 0 obj" + page_obj + b"endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF"
    )


def png_size(png):
    """IHDR width and height of a PNG without a decoding dependency."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR"
    return struct.unpack(">II", png[16:24])


requires_raster = unittest.skipUnless(find_spec("pypdfium2") and find_spec("PIL"), "Install the raster extra")


class RasterizeTests(unittest.TestCase):
    @requires_raster
    def test_cropbox_frame_maps_drawn_rect_to_expected_points(self):
        (page,) = render_pdf(synthetic_pdf())
        self.assertEqual(page.size_pts, (200.0, 150.0))  # CropBox, not the 400x300 MediaBox
        self.assertEqual(page.image_size, (1200, 900))  # longest edge capped at 1200 px
        raster = page.png
        from PIL import Image
        from io import BytesIO
        pixels = Image.open(BytesIO(raster)).convert("RGB").load()
        reds = [(x, y) for y in range(page.image_size[1]) for x in range(page.image_size[0])
                if pixels[x, y][0] > 180 and pixels[x, y][1] < 80 and pixels[x, y][2] < 80]
        xs, ys = [p[0] for p in reds], [p[1] for p in reds]
        measured = [min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1]
        # The 2pt stroke is centered on the path, so the ink extends 1pt past the
        # [20, 60, 100, 60] path box on every side; pixel edges add <=1px (~0.17pt).
        mapped = page.to_pdf_points(measured)
        for got, want in zip(mapped, [19.0, 59.0, 102.0, 62.0]):
            self.assertAlmostEqual(got, want, delta=0.5)

    def test_transforms_round_trip_to_float_precision_and_normalize(self):
        page = RenderedPage(1, b"", (440.0, 300.0), (1200, 819))
        box = [12.5, 37.25, 100.0, 24.5]
        for got, want in zip(page.to_pdf_points(page.to_image_points(box)), box):
            self.assertAlmostEqual(got, want, delta=1e-9)
        normalized = [v / s * 1000 for v, s in zip(box, (440.0, 300.0, 440.0, 300.0))]
        for got, want in zip(page.normalized_to_points(normalized), box):
            self.assertAlmostEqual(got, want, delta=1e-9)

    @requires_raster
    def test_pdf_metadata_matches_the_raster_frame(self):
        self.assertEqual(pdf_page_sizes(synthetic_pdf()), [(200.0, 150.0)])
        self.assertEqual(pdf_page_sizes(two_page_pdf()), [p.size_pts for p in render_pdf(two_page_pdf())])
        with self.assertRaisesRegex(ValueError, "unrotated page 1"):
            pdf_page_sizes(synthetic_pdf(rotate=90))

    @requires_raster
    def test_rotation_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unrotated page 1 .* /Rotate 90"):
            render_pdf(synthetic_pdf(rotate=90))

    @requires_raster
    def test_page_selection_and_bounds(self):
        self.assertEqual([p.page for p in render_pdf(two_page_pdf())], [1, 2])
        self.assertEqual([p.page for p in render_pdf(two_page_pdf(), pages=[2])], [2])
        with self.assertRaisesRegex(ValueError, "outside 1..2"):
            render_pdf(two_page_pdf(), pages=[3])

    @requires_raster
    def test_max_edge_caps_longest_side(self):
        (page,) = render_pdf(synthetic_pdf(), max_edge_px=600)
        self.assertEqual(page.image_size, (600, 450))
        with self.assertRaisesRegex(ValueError, "positive"):
            render_pdf(synthetic_pdf(), max_edge_px=0)

    @requires_raster
    def test_dpi_renders_exact_resolution_and_overrides_max_edge(self):
        (page,) = render_pdf(synthetic_pdf(), dpi=144)  # 200x150 pt crop -> 400x300 px
        self.assertEqual(page.image_size, (400, 300))
        self.assertEqual(page.scale, (2.0, 2.0))
        (page2,) = render_pdf(synthetic_pdf(), dpi=144, max_edge_px=100)  # dpi wins
        self.assertEqual(page2.image_size, (400, 300))
        with self.assertRaisesRegex(ValueError, "positive"):
            render_pdf(synthetic_pdf(), dpi=0)

    @requires_raster
    def test_bytes_and_path_agree_and_locker_fixture_renders(self):
        path = FIXTURE / "locker.pdf"
        from_bytes = render_pdf(path.read_bytes())
        self.assertEqual([p.png for p in from_bytes], [p.png for p in render_pdf(path)])
        self.assertGreaterEqual(len(from_bytes), 1)
        for page in from_bytes:
            self.assertEqual(png_size(page.png), page.image_size)
            self.assertGreater(min(page.size_pts), 0)
            self.assertTrue(page.data_url().startswith("data:image/png;base64,"))

    def test_default_max_edge_matches_fixtures_convention(self):
        self.assertEqual(DEFAULT_MAX_EDGE_PX, 1200)


if __name__ == "__main__":
    unittest.main()