"""Offline checks for the Python starter, using the SDK's HTTP transport."""

import base64
from concurrent.futures import ThreadPoolExecutor, TimeoutError
import hashlib
from importlib.util import find_spec
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if find_spec("openai") is None:
    raise unittest.SkipTest("Install the gateway extra to run the Gateway transport tests")

import httpx
from openai import OpenAI
from pydantic import ValidationError

from contract import completion_contract, prediction_contract, validate_completion
import gateway
from gateway import GATEWAY_URL, MissingCredentialsError, predict_completion, predict_form_spec
from typer.testing import CliRunner

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "locker"
MODEL = "test/mock"


def read_json(path):
    return json.loads((FIXTURE / path).read_text(encoding="utf-8"))


def mock_gateway(handler):
    def respond(request):
        assert str(request.url) == f"{GATEWAY_URL}/responses"
        assert request.headers["Authorization"] == "Bearer mock"
        payload = handler(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "resp_mock", "object": "response", "created_at": 0, "model": MODEL,
            "status": "completed", "output": [{
                "id": "msg_mock", "role": "assistant", "type": "message", "status": "completed",
                "content": [{"type": "output_text", "annotations": [], "text": json.dumps(payload)}],
            }],
        })

    return OpenAI(api_key="mock", base_url=GATEWAY_URL, max_retries=0,
                  http_client=httpx.Client(transport=httpx.MockTransport(respond)))


class GatewayTests(unittest.TestCase):
    def test_track_a_payload_cache_and_cross_references(self):
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        prediction = read_json("reference.json")
        calls = []
        contract = prediction_contract()
        self.assertEqual(contract["schemaVersion"], "pilot-2")
        self.assertEqual(contract["schema"]["properties"]["schemaVersion"]["const"], "pilot-2")
        self.assertEqual(contract["promptSha256"], hashlib.sha256(contract["prompt"].encode()).hexdigest())

        def handler(request):
            calls.append(request)
            content, = request["input"][0]["content"]
            self.assertEqual(content["type"], "input_file")
            self.assertEqual(base64.b64decode(content["file_data"].split(",", 1)[1]), pdf)
            self.assertEqual(request["instructions"], contract["prompt"])
            self.assertEqual(request["text"]["format"]["schema"], contract["schema"])
            return prediction

        with TemporaryDirectory() as temp, mock_gateway(handler) as client:
            cache = Path(temp)
            self.assertEqual(predict_form_spec(MODEL, pdf, cache, client=client), prediction)
            self.assertEqual(predict_form_spec(MODEL, pdf, cache), prediction)
            self.assertEqual(len(calls), 1)
            next(iter(prediction["fields"].values()))["regions"] = ["absent"]
            with self.assertRaisesRegex(ValidationError, "Unknown or multiply owned region"):
                predict_form_spec(MODEL, pdf, cache / "invalid", client=client)
            # The failed dispatch retains the raw output for review; no replayable entry.
            artifact = next((cache / "invalid").glob("*.attempt.json"))
            saved = json.loads(artifact.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "completed")
            self.assertIn("Unknown or multiply owned region", saved["error"])
            self.assertIn("absent", saved["raw_output"])
            with self.assertRaisesRegex(RuntimeError, "Previous dispatch"):
                predict_form_spec(MODEL, pdf, cache / "invalid", client=client)
            self.assertEqual(len(calls), 2)

    def test_completion_value_contract_matches_local_validation(self):
        spec = read_json("reference.json")
        schema = completion_contract(spec)["schema"]
        string_schema = schema["$defs"]["entry"]["oneOf"][0]["properties"]["value"]["anyOf"][0]
        pattern = re.compile(string_schema["pattern"])
        for value in ("", " ", "\t\r\n", "\x1c", "\u0085", "\u2003", "\ufeff", " A "):
            with self.subTest(value=value):
                valid = bool(value.strip())
                self.assertEqual(bool(pattern.search(value)), valid)
                entry = {"locker": {"value": value}}
                if valid:
                    self.assertEqual(validate_completion(spec["fields"], entry), entry)
                else:
                    with self.assertRaises(ValueError):
                        validate_completion(spec["fields"], entry)
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                validate_completion(spec["fields"], {"locker": {"value": value}})
        for value in (False, 0, 0.25):
            entry = {"locker": {"value": value}}
            self.assertEqual(validate_completion(spec["fields"], entry), entry)

    def test_concurrent_misses_dispatch_once_for_each_track(self):
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        spec = read_json("reference.json")
        scenario = (FIXTURE / "scenarios/collection.txt").read_text(encoding="utf-8")
        cases = [
            (predict_form_spec, (MODEL, pdf), spec),
            (predict_completion, (MODEL, spec, scenario), {"locker": {"value": "B-14"}}),
        ]
        for predict, args, expected in cases:
            with self.subTest(track=predict.__name__):
                entered = Event()
                release = Event()
                second_started = Event()
                calls = []

                def create_response(**request):
                    calls.append(request)
                    if len(calls) == 1:
                        entered.set()
                        self.assertTrue(release.wait(10))
                    return SimpleNamespace(status="completed", output_text=json.dumps(expected))

                client = SimpleNamespace(responses=SimpleNamespace(create=create_response))
                with TemporaryDirectory() as temp:
                    cache = Path(temp)

                    def second_call():
                        second_started.set()
                        return predict(*args, cache, client=client)

                    with ThreadPoolExecutor(max_workers=2) as pool:
                        first = pool.submit(predict, *args, cache, client=client)
                        try:
                            if not entered.wait(10):
                                first.result(timeout=1)
                                self.fail('First request did not reach the mocked transport')
                            second = pool.submit(second_call)
                            self.assertTrue(second_started.wait(5))
                            with self.assertRaises(TimeoutError):
                                second.result(timeout=0.25)
                        finally:
                            release.set()
                        self.assertEqual(first.result(timeout=5), expected)
                        self.assertEqual(second.result(timeout=5), expected)
                    self.assertEqual(len(calls), 1)

    def test_track_b_uses_spec_ids_and_scenario(self):
        oracle = read_json("reference.json")
        recovered = read_json("predictions/receipt.json")
        scenario = (FIXTURE / "scenarios/collection.txt").read_text(encoding="utf-8")
        calls = []

        def handler(request):
            content, = request["input"][0]["content"]
            self.assertEqual(content["type"], "input_text")
            case = json.loads(content["text"])
            calls.append(case)
            field = "slot" if "slot" in case["spec"]["fields"] else "locker"
            self.assertIn(field, request["text"]["format"]["schema"]["properties"])
            return {field: {"value": "B-14"}}

        with TemporaryDirectory() as temp, mock_gateway(handler) as client:
            cache = Path(temp)
            self.assertEqual(predict_completion(MODEL, oracle, scenario, cache, client=client),
                             {"locker": {"value": "B-14"}})
            self.assertEqual(predict_completion(MODEL, oracle, scenario, cache),
                             {"locker": {"value": "B-14"}})
            self.assertEqual(predict_completion(MODEL, recovered, scenario, cache, client=client),
                             {"slot": {"value": "B-14"}})
            predict_completion(MODEL, oracle, scenario + " Additional facts.", cache, client=client)
            self.assertEqual(calls, [
                {"spec": oracle, "scenario": scenario},
                {"spec": recovered, "scenario": scenario},
                {"spec": oracle, "scenario": scenario + " Additional facts."},
            ])


class CacheDirResolutionTests(unittest.TestCase):
    def test_explicit_argument_wins(self):
        self.assertEqual(gateway.resolve_cache_dir(Path("/tmp/explicit")), Path("/tmp/explicit"))

    def test_exported_env_var_beats_dotenv_and_default(self):
        with patch.dict(os.environ, {"GLOBALFORMS_CACHE_DIR": "/tmp/env-cache"}, clear=True), \
             patch.object(gateway, "dotenv_values", return_value={"GLOBALFORMS_CACHE_DIR": "/tmp/dotenv"}):
            self.assertEqual(gateway.resolve_cache_dir(None), Path("/tmp/env-cache"))

    def test_dotenv_override_and_repo_default(self):
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(gateway, "dotenv_values", return_value={"GLOBALFORMS_CACHE_DIR": "/tmp/dotenv"}):
            self.assertEqual(gateway.resolve_cache_dir(None), Path("/tmp/dotenv"))
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(gateway, "dotenv_values", return_value={}):
            self.assertEqual(gateway.resolve_cache_dir(None),
                             gateway.REPO_ROOT / "output" / "gateway" / "cache")


class CredentialResolutionTests(unittest.TestCase):
    def test_base_url_override_and_gateway_default(self):
        with patch.dict(os.environ, {"OPENAI_BASE_URL": "https://example.test/v1"}, clear=True):
            self.assertEqual(gateway.resolve_base_url(), "https://example.test/v1")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(gateway.resolve_base_url(), GATEWAY_URL)

    def test_api_key_precedence_and_fallback(self):
        with patch.dict(os.environ, {
            "AI_GATEWAY_API_KEY": "gateway-key",
            "VERCEL_OIDC_TOKEN": "oidc-token",
            "OPENAI_API_KEY": "openai-key",
        }, clear=True):
            self.assertEqual(gateway.resolve_api_key(), "gateway-key")
        with patch.dict(os.environ, {"VERCEL_OIDC_TOKEN": "oidc-token",
                                     "OPENAI_API_KEY": "openai-key"}, clear=True):
            self.assertEqual(gateway.resolve_api_key(), "oidc-token")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "openai-key"}, clear=True):
            self.assertEqual(gateway.resolve_api_key(), "openai-key")

    def test_missing_credentials_raise_with_guidance(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(MissingCredentialsError) as ctx:
                gateway.resolve_api_key()
        message = str(ctx.exception)
        for fragment in ("AI_GATEWAY_API_KEY", "VERCEL_OIDC_TOKEN", "OPENAI_BASE_URL",
                         "OPENAI_API_KEY", "contract.py validate"):
            self.assertIn(fragment, message)

    def test_missing_credentials_leave_no_marker_or_json(self):
        with TemporaryDirectory() as temp:
            cache = Path(temp)
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(MissingCredentialsError):
                    gateway.generate_cached(
                        model="test/mock", name="form_spec",
                        contract={"prompt": "p", "schema": {}},
                        content=[{"type": "input_text", "text": "x"}],
                        validate=lambda value: value,
                        cache_dir=cache,
                    )
            self.assertEqual(list(cache.glob("*.attempt")), [])
            self.assertEqual(list(cache.glob("*.json")), [])

    def test_cli_missing_credentials_exit_cleanly(self):
        from gateway import app
        with TemporaryDirectory() as temp:
            with patch.dict(os.environ, {}, clear=True):
                result = CliRunner().invoke(app, ["predict", "test/mock",
                                                  str(FIXTURE / "locker.pdf"), temp])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("AI_GATEWAY_API_KEY", result.output)
        self.assertNotIn("Traceback", result.output)


class RasterizeTests(unittest.TestCase):
    """The --rasterize path: page images out, boxes remapped back to PDF points."""

    @unittest.skipUnless(find_spec("pypdfium2"), "Install the raster extra to run rasterize tests")
    def test_rasterize_sends_page_images_and_remaps_pixel_boxes(self):
        from globalforms.rasterize import render_pdf
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        prediction = read_json("reference.json")
        pages = render_pdf(pdf)
        self.assertGreaterEqual(len(pages), 1)
        calls = []

        def handler(request):
            calls.append(request)
            content = request["input"][0]["content"]
            self.assertEqual([part["type"] for part in content], ["input_image"] * len(pages))
            for part in content:
                self.assertTrue(part["image_url"].startswith("data:image/png;base64,"))
            return prediction

        expected = json.loads(json.dumps(prediction))
        for group in ("regions", "evidence"):
            for anchor in expected[group].values():
                anchor["bbox"] = pages[anchor["page"] - 1].to_pdf_points(anchor["bbox"])

        with TemporaryDirectory() as temp, mock_gateway(handler) as client:
            cache = Path(temp)
            self.assertEqual(
                predict_form_spec(MODEL, pdf, cache, client=client, rasterize=True,
                                  image_box_space="pixels"),
                expected)
            # The cache stores the model's raw pixel-space output; replay remaps again.
            self.assertEqual(
                predict_form_spec(MODEL, pdf, cache, rasterize=True, image_box_space="pixels"),
                expected)
            self.assertEqual(len(calls), 1)

    @unittest.skipUnless(find_spec("pypdfium2"), "Install the raster extra to run rasterize tests")
    def test_normalized_boxes_round_trip_to_points(self):
        from globalforms.rasterize import render_pdf
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        prediction = read_json("reference.json")
        pages = render_pdf(pdf)

        def handler(request):
            normalized = json.loads(json.dumps(prediction))
            for group in ("regions", "evidence"):
                for anchor in normalized[group].values():
                    width, height = pages[anchor["page"] - 1].size_pts
                    anchor["bbox"] = [value / extent * 1000
                                      for value, extent in zip(anchor["bbox"], (width, height, width, height))]
            return normalized

        with TemporaryDirectory() as temp, mock_gateway(handler) as client:
            result = predict_form_spec(MODEL, pdf, Path(temp), client=client, rasterize=True,
                                       image_box_space="normalized")
        for group in ("regions", "evidence"):
            for key, anchor in result[group].items():
                for got, want in zip(anchor["bbox"], prediction[group][key]["bbox"]):
                    self.assertAlmostEqual(got, want, delta=1e-6)

    @unittest.skipUnless(find_spec("pypdfium2"), "Install the raster extra to run rasterize tests")
    def test_points_space_passes_through_and_unknown_page_fails(self):
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        prediction = read_json("reference.json")
        with TemporaryDirectory() as temp, mock_gateway(lambda request: prediction) as client:
            self.assertEqual(
                predict_form_spec(MODEL, pdf, Path(temp), client=client, rasterize=True,
                                  image_box_space="points"),
                prediction)
        stray = json.loads(json.dumps(prediction))
        stray["regions"][next(iter(stray["regions"]))]["page"] = 99
        with TemporaryDirectory() as temp, mock_gateway(lambda request: stray) as client:
            with self.assertRaisesRegex(ValueError, "unknown page 99"):
                predict_form_spec(MODEL, pdf, Path(temp), client=client, rasterize=True,
                                  image_box_space="points")

    @unittest.skipUnless(find_spec("pypdfium2"), "Install the raster extra to run rasterize tests")
    def test_raster_dpi_flows_to_the_raster(self):
        import struct
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        prediction = read_json("reference.json")
        seen = []

        def handler(request):
            for part in request["input"][0]["content"]:
                raw = base64.b64decode(part["image_url"].split(",", 1)[1])
                seen.append(struct.unpack(">II", raw[16:24]))
            return prediction

        with TemporaryDirectory() as temp, mock_gateway(handler) as client:
            predict_form_spec(MODEL, pdf, Path(temp), client=client, rasterize=True,
                              image_box_space="pixels", raster_dpi=144)
        # The locker page is 440x300 pt -> 880x600 px at 144 dpi.
        self.assertTrue(seen)
        for size in seen:
            self.assertEqual(size, (880, 600))

    def test_remapped_boxes_outside_the_page_are_rejected(self):
        from globalforms.rasterize import RenderedPage
        page = RenderedPage(1, b"", (612.0, 792.0), (1581, 2046))
        prediction = {"regions": {"r1": {"page": 1, "bbox": [50, 1128, 900, 30]}}, "evidence": {}}
        # Pixel-scale values read as normalized land far below a 792pt page.
        with self.assertRaisesRegex(ValueError, "outside the 612x792"):
            gateway.remap_image_boxes(json.loads(json.dumps(prediction)), [page],
                                      gateway.ImageBoxSpace.normalized)
        # The same values as pixels land on-page and are accepted.
        accepted = gateway.remap_image_boxes(json.loads(json.dumps(prediction)), [page],
                                             gateway.ImageBoxSpace.pixels)
        x, y, width, height = accepted["regions"]["r1"]["bbox"]
        self.assertLess(x + width, 612)
        self.assertLess(y + height, 792)

    def test_missing_or_unknown_image_box_space_fails_before_dispatch(self):
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        with TemporaryDirectory() as temp:
            for bad in (None, "furlongs"):
                with self.subTest(space=bad):
                    with self.assertRaisesRegex(ValueError, "explicit image box space"):
                        predict_form_spec(MODEL, pdf, temp, client=object(), rasterize=True,
                                          image_box_space=bad)
            self.assertEqual(list(Path(temp).glob("*")), [])

    def test_cli_rasterize_without_box_space_exits_cleanly(self):
        from gateway import app
        with TemporaryDirectory() as temp:
            result = CliRunner().invoke(app, ["predict", "test/mock",
                                              str(FIXTURE / "locker.pdf"), temp, "--rasterize"])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("--image-box-space", result.output)
        self.assertIn("normalized", result.output)
        self.assertNotIn("Traceback", result.output)


class GroundingTests(unittest.TestCase):
    """The native bbox_2d grounding path: grid corners in, PDF points out."""

    @unittest.skipUnless(find_spec("pypdfium2"), "Install the raster extra to run rasterize tests")
    def test_ground_page_converts_grid_corners_to_points_and_caches(self):
        pdf = (FIXTURE / "locker.pdf").read_bytes()
        calls = []

        def handler(request):
            calls.append(request)
            content = request["input"][0]["content"]
            self.assertEqual([part["type"] for part in content], ["input_image", "input_text"])
            self.assertEqual(request["instructions"], gateway.GROUNDING_INSTRUCTIONS)
            # Native bbox_2d grid corners: top-left (100, 200), bottom-right (600, 500).
            return [{"bbox_2d": [100, 200, 600, 500], "label": "Locker identifier"}]

        with TemporaryDirectory() as temp, mock_gateway(handler) as client:
            cache = Path(temp)
            grounded = gateway.ground_page("test/mock", pdf, 1, cache, client=client)
            # The locker page is 440x300 pt: 100->44, 200->60, span 500->220, span 300->90.
            self.assertEqual(grounded, [{"page": 1, "label": "Locker identifier",
                                         "bbox": [44.0, 60.0, 220.0, 90.0]}])
            # Cache hit on replay: no second dispatch, identical result.
            again = gateway.ground_page("test/mock", pdf, 1, cache)
            self.assertEqual(again, grounded)
            self.assertEqual(len(calls), 1)

    @unittest.skipUnless(find_spec("pypdfium2"), "Install the raster extra to run rasterize tests")
    def test_ground_page_clamps_grid_and_drops_degenerate_boxes(self):
        from globalforms.rasterize import RenderedPage
        page = RenderedPage(2, b"", (612.0, 792.0), (928, 1200))
        grounded = gateway.grounding_to_points([
            {"bbox_2d": [-50, 200, 1050, 500], "label": "overshoot clamps to the page"},
            {"bbox_2d": [300, 400, 300, 600], "label": "zero width is dropped"},
            {"bbox_2d": [500, 100, 700, 300], "label": "normal"},
        ], page)
        self.assertEqual([item["label"] for item in grounded],
                         ["overshoot clamps to the page", "normal"])
        self.assertEqual(grounded[0]["bbox"], [0.0, 158.4, 612.0, 237.6])
        self.assertEqual(grounded[1]["bbox"], [306.0, 79.2, 122.4, 158.4])
        for item in grounded:
            x, y, w, h = item["bbox"]
            self.assertGreaterEqual(x, 0.0)
            self.assertLessEqual(x + w, 612.0 + 1e-9)
            self.assertLessEqual(y + h, 792.0 + 1e-9)

    def test_validate_grounding_rejects_malformed_items(self):
        good = [{"bbox_2d": [0, 0, 100, 100], "label": "ok"}]
        self.assertEqual(gateway.validate_grounding(good),
                         [{"bbox_2d": [0.0, 0.0, 100.0, 100.0], "label": "ok"}])
        for bad, pattern in (
            ({"bbox_2d": [0, 0, 100]}, "must be a JSON list"),
            ([{"bbox_2d": [0, 0, 100], "label": "x"}], "bbox_2d must be"),
            ([{"bbox_2d": [0, 0, 100, 100], "label": " "}], "nonblank string"),
            ([{"bbox_2d": [0, 0, True, 100], "label": "x"}], "bbox_2d must be"),
        ):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, pattern):
                    gateway.validate_grounding(bad)


class ConsolidationTests(unittest.TestCase):
    """The consolidation step: boxes come from grounding, semantics from the model."""

    GROUNDED = [
        {"page": 1, "label": "1. Nombre del empleador", "bbox": [32.0, 83.0, 412.0, 26.0]},
        {"page": 1, "label": "Masculino", "bbox": [364.0, 198.0, 38.0, 7.0]},
        {"page": 1, "label": "Femenino", "bbox": [408.0, 198.0, 36.0, 7.0]},
    ]

    def test_assembly_keeps_grounded_boxes_and_validates(self):
        semantics = {
            "sections": [{"id": "s1", "title": "PARA EL EMPLEADO"}],
            "fields": [
                {"id": "f1", "label": "Nombre del empleador", "type": "text",
                 "regionIds": ["g1"], "evidenceIds": [], "section": "s1", "role": None},
                {"id": "f2", "label": "Sexo del paciente", "type": "choice", "section": "s1",
                 "optionRegions": {"Masculino": "g2", "Femenino": "g3"}, "evidenceIds": []},
            ],
        }
        spec = gateway.assemble_form_spec(self.GROUNDED, semantics)
        self.assertEqual(spec["regions"]["g1"]["bbox"], [32.0, 83.0, 412.0, 26.0])
        self.assertEqual(spec["fields"]["f2"]["options"], {"Masculino": "g2", "Femenino": "g3"})
        self.assertEqual(sorted(spec["fields"]["f2"]["regions"]), ["g2", "g3"])
        self.assertEqual(spec["sections"]["s1"]["title"], "PARA EL EMPLEADO")
        self.assertEqual(spec["fields"]["f1"]["section"], "s1")

    def test_unknown_and_multiply_owned_regions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "'fields' and 'sections' lists"):
            gateway.validate_semantics({"fields": "nope"})
        with self.assertRaisesRegex(ValueError, "unknown grounded regions"):
            gateway.assemble_form_spec(
                self.GROUNDED,
                {"sections": [], "fields": [{"id": "f1", "label": "x", "type": "text",
                                             "regionIds": ["g9"]}]})
        with self.assertRaisesRegex(ValidationError, "multiply owned region"):
            gateway.assemble_form_spec(
                self.GROUNDED,
                {"sections": [], "fields": [
                    {"id": "f1", "label": "x", "type": "text", "regionIds": ["g1"]},
                    {"id": "f2", "label": "y", "type": "text", "regionIds": ["g1"]}]})

    def test_consolidate_form_spec_sends_listing_and_caches(self):
        semantics = {
            "sections": [{"id": "s1", "title": "PARA EL EMPLEADO"}],
            "fields": [{"id": "f1", "label": "Nombre del empleador", "type": "text",
                        "regionIds": ["g1"], "evidenceIds": ["g1"], "section": "s1", "role": None}],
        }
        calls = []

        def handler(request):
            calls.append(request)
            content, = request["input"][0]["content"]
            self.assertEqual(content["type"], "input_text")
            listing = json.loads(content["text"])
            self.assertEqual([item["id"] for item in listing], ["g1", "g2", "g3"])
            self.assertEqual(request["instructions"], gateway.CONSOLIDATION_INSTRUCTIONS)
            return semantics

        with TemporaryDirectory() as temp, mock_gateway(handler) as client:
            cache = Path(temp)
            spec = gateway.consolidate_form_spec("test/mock", self.GROUNDED, cache, client=client)
            self.assertEqual(spec["regions"]["g3"]["bbox"], [408.0, 198.0, 36.0, 7.0])
            self.assertEqual(spec["fields"]["f1"]["evidenceIds"], ["g1"])
            self.assertEqual(spec["evidence"]["g1"]["bbox"], [32.0, 83.0, 412.0, 26.0])
            self.assertEqual(gateway.consolidate_form_spec("test/mock", self.GROUNDED, cache), spec)
            self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
