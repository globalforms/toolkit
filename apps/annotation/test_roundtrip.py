"""Exercise the built incident editor in Chromium against the real validator."""

from copy import deepcopy
import json
from threading import Thread
import unittest

from http.server import ThreadingHTTPServer
from playwright.sync_api import expect, sync_playwright

from globalforms.fixtures import load_review
from globalforms.spec import FormSpec
from serve import FIXTURE, handler_for


def exported_spec(page):
    with page.expect_download() as download:
        page.get_by_role("button", name="Export FormSpec").click()
    path = download.value.path()
    return path, FormSpec.model_validate_json(path.read_bytes())


def overlay_geometry(page, overlay):
    frame = page.locator(".source-page").bounding_box()
    box = overlay.bounding_box()
    return [box["x"] - frame["x"], box["y"] - frame["y"], box["width"], box["height"]]


class IncidentEditorTest(unittest.TestCase):
    def assert_overlay(self, page, overlay, points, zoom):
        for actual, expected in zip(overlay_geometry(page, overlay), points):
            self.assertAlmostEqual(actual, expected * zoom, delta=1)

    def test_roundtrip(self):
        bundle = load_review(FIXTURE)
        reference = bundle.reference
        region_id = reference.fields["incident"].options["Yes"]
        original_box = reference.regions[region_id].bbox

        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(bundle)) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch()
                    page = browser.new_page(viewport={"width": 1440, "height": 1100})
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    yes = page.get_by_role("button", name="Select region Incident? (select one) · Yes", exact=True)
                    expect(yes).to_be_visible()
                    self.assert_overlay(page, yes, original_box, 1)
                    self.assertEqual(exported_spec(page)[1], reference)

                    page.get_by_text("Show evidence", exact=True).uncheck()
                    expect(page.locator('[aria-label="Source evidence"]')).to_be_hidden()
                    page.get_by_label("Zoom").select_option("150")
                    expect(page.locator(".source-page")).to_have_css("width", "918px")
                    yes.click()
                    self.assert_overlay(page, yes, original_box, 1.5)
                    box = yes.bounding_box()
                    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move(x + 36, y + 18, steps=6)
                    page.mouse.up()

                    path, edited = exported_spec(page)
                    expected = deepcopy(reference.model_dump(mode="json"))
                    expected["regions"][region_id]["bbox"] = edited.regions[region_id].bbox
                    self.assertEqual(edited.model_dump(mode="json"), expected)
                    self.assertAlmostEqual(edited.regions[region_id].bbox[0], original_box[0] + 24, delta=0.1)
                    self.assertAlmostEqual(edited.regions[region_id].bbox[1], original_box[1] + 12, delta=0.1)
                    self.assertEqual(edited.regions[region_id].bbox[2:], original_box[2:])

                    page.reload()
                    expect(yes).to_be_visible()
                    self.assert_overlay(page, yes, original_box, 1)
                    page.get_by_label("Open FormSpec").set_input_files(path)
                    expect(page.get_by_role("status")).to_have_text("FormSpec opened.")
                    page.get_by_label("Zoom").select_option("75")
                    expect(page.locator(".source-page")).to_have_css("width", "459px")
                    self.assert_overlay(page, yes, edited.regions[region_id].bbox, .75)
                    self.assertEqual(exported_spec(page)[1], edited)

                    invalid = reference.model_dump(mode="json")
                    invalid["regions"][region_id]["page"] = 2
                    page.get_by_label("Open FormSpec").set_input_files({
                        "name": "invalid.json",
                        "mimeType": "application/json",
                        "buffer": json.dumps(invalid).encode(),
                    })
                    expect(page.get_by_role("alert")).to_contain_text("falls outside")
                    self.assert_overlay(page, yes, edited.regions[region_id].bbox, .75)
                    yes.click()
                    handle = yes.locator("[data-resize=true]").bounding_box()
                    x, y = handle["x"] + handle["width"] / 2, handle["y"] + handle["height"] / 2
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move(x + 6, y + 3, steps=4)
                    page.mouse.up()
                    resized = exported_spec(page)[1].regions[region_id].bbox
                    self.assertEqual(resized[:2], edited.regions[region_id].bbox[:2])
                    self.assertAlmostEqual(resized[2], edited.regions[region_id].bbox[2] + 8, delta=0.1)
                    self.assertAlmostEqual(resized[3], edited.regions[region_id].bbox[3] + 4, delta=0.1)
                    browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
