"""One-shot protocol checks with real fixture rasters and offline HTTP responses."""
import base64
from contextlib import nullcontext
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if any(find_spec(name) is None for name in ("httpx", "filelock", "pypdfium2", "PIL")):
    raise unittest.SkipTest("Install the predict extra")

import httpx
from typer.testing import CliRunner

from globalforms.predict import predict, run
from globalforms.predict.cli import app
from globalforms.predict.providers import resolve
from globalforms.rasterize import render_pdf

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "locker"
PDF = FIXTURE / "locker.pdf"


def response(payload):
    return httpx.Response(200, json=payload, request=httpx.Request("GET", "https://example.org"))


class PredictionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enter_patch(patch("globalforms.predict.paths.CHECKOUT", self.root))
        self.config = self.root / "config.toml"
        self.config.write_text("")
        self.spec = json.loads((FIXTURE / "reference.json").read_bytes())
        self.model = dict(id="test/vlm", modalities=dict(input=["pdf", "image"], output=["text"]),
                          tags=["structured-output"], pricing=dict(input="0.001", output="0.002"))
        self.get = self.enter_patch(patch("httpx.get", return_value=response({"data": [self.model]})))
        self.post = self.enter_patch(patch("httpx.post"))
        self.enter_patch(patch.dict("os.environ", {"AI_GATEWAY_API_KEY": "hosted"}, clear=True))

    def enter_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def chat(self, reason="stop"):
        self.post.return_value = response({"choices": [
            {"message": {"content": json.dumps(self.spec)}, "finish_reason": reason}]})

    def test_gateway_native_pdf(self):
        self.post.return_value = response(dict(
            status="completed", usage=dict(input_tokens=10, output_tokens=5),
            output=[dict(type="message", content=[dict(type="output_text", text=json.dumps(self.spec))])]))
        result = run(PDF, model="test/vlm", config=self.config)
        self.assertEqual(self.spec, result.spec)
        self.assertEqual("0.020", result.metrics["estimated_usd"])
        self.assertGreaterEqual(result.metrics["total_seconds"], result.metrics["request_seconds"])
        call = self.post.call_args
        self.assertEqual("Bearer hosted", call.kwargs["headers"]["Authorization"])
        part = call.kwargs["json"]["input"][0]["content"][0]
        self.assertEqual(PDF.read_bytes(), base64.b64decode(part["file_data"].split(",")[1]))

    def test_catalog_image_and_text_only(self):
        self.model["modalities"]["input"] = ["image"]
        self.get.return_value = response({"data": [self.model]})
        self.assertEqual("image", resolve("gateway:test/vlm", self.config).settings.input)
        self.model["modalities"]["input"] = ["text"]
        self.get.return_value = response({"data": [self.model]})
        with self.assertRaises(ValueError):
            predict(PDF, model="test/vlm", config=self.config)
        self.post.assert_not_called()

    def test_local_alias_and_cache(self):
        self.config.write_text('[providers.omlx]\nbase_url="http://localhost:9000/v1"\n'
                               '[models.local]\nprovider="omlx"\nmodel="qwen"\nprofile="qwen4-vl"')
        self.chat()
        kwargs = dict(model="local", config=self.config, cache_dir=self.root)
        result = run(PDF, **kwargs)
        replay = run(PDF, **kwargs)
        self.assertEqual(replay.spec, result.spec)
        self.assertTrue(replay.metrics["cache_hit"])
        self.assertIsNone(replay.metrics["request_seconds"])
        self.assertIsNone(result.metrics["estimated_usd"])
        self.get.assert_not_called()
        self.post.assert_called_once()
        call = self.post.call_args
        self.assertEqual("http://localhost:9000/v1/chat/completions", call.args[0])
        self.assertEqual({}, call.kwargs["headers"])
        system, user = call.kwargs["json"]["messages"]
        self.assertIn("0–1000", system["content"])
        self.assertNotIn("top-left PDF points", system["content"])
        pages = render_pdf(PDF)
        self.assertEqual(len(pages), sum(p["type"] == "image_url" for p in user["content"]))
        for group in ("evidence", "regions"):
            for key, anchor in self.spec[group].items():
                expected = pages[anchor["page"] - 1].normalized_to_points(anchor["bbox"])
                self.assertEqual(expected, result.spec[group][key]["bbox"])

    def test_cli_separates_metrics(self):
        self.chat()
        result = CliRunner().invoke(app, ["predict", str(PDF), "--model", "ollama:qwen:8b",
                                          "--config", str(self.config)])
        self.assertEqual(0, result.exit_code, result.output)
        self.assertEqual("pilot-2", json.loads(result.stdout)["schemaVersion"])
        self.assertIn("ollama:qwen:8b", result.stderr)
        self.assertIn("Request", result.stderr)
        self.assertIn("unavailable", result.stderr)
        for mode in ("json", "off"):
            result = CliRunner().invoke(app, ["predict", str(PDF), "--model", "ollama:qwen:8b",
                                              "--config", str(self.config), "--metrics", mode])
            self.assertEqual(0, result.exit_code, result.output)
            if mode == "json":
                self.assertEqual("qwen:8b", json.loads(result.stderr)["model"])
            else:
                self.assertEqual("", result.stderr)

    def test_stubs_are_offline(self):
        for strategy in ("multi-step", "per-page"):
            with self.assertRaises(NotImplementedError):
                predict(PDF, model="test/vlm", strategy=strategy)
        self.get.assert_not_called()
        self.post.assert_not_called()

    def test_no_retry_or_fallback(self):
        self.chat("length")
        with self.assertRaisesRegex(ValueError, "length"):
            predict(PDF, model="sglang:qwen", config=self.config)
        self.post.assert_called_once()
        self.get.assert_not_called()

    def test_reject_out_of_bounds(self):
        self.spec["regions"]["locker_box"]["bbox"][0] = 999
        self.chat()
        with self.assertRaisesRegex(ValueError, "outside"):
            predict(PDF, model="vllm:qwen", config=self.config)

    def test_gateway_key_cannot_be_redirected(self):
        self.config.write_text('[providers.gateway]\nbase_url="http://localhost:9000/v1"')
        with self.assertRaises(ValueError):
            predict(PDF, model="test/vlm", config=self.config)
        self.post.assert_not_called()

    def test_authenticated_local_uses_only_configured_key(self):
        self.config.write_text('[providers.omlx]\napi_key_env="LOCAL_TEST_KEY"')
        with self.assertRaisesRegex(ValueError, "LOCAL_TEST_KEY"):
            predict(PDF, model="omlx:test", config=self.config)
        self.post.assert_not_called()
        self.chat()
        with patch.dict("os.environ", {"LOCAL_TEST_KEY": "local"}):
            predict(PDF, model="omlx:test", config=self.config)
        self.assertEqual({"Authorization": "Bearer local"}, self.post.call_args.kwargs["headers"])

    def test_custom_responses_pixels(self):
        self.config.write_text('[providers.lab]\nbase_url="http://localhost:9000/v1"\n'
                               'protocol="responses"\ncoordinates="pixels"')
        self.post.return_value = response(dict(
            status="completed", output=[dict(type="message", content=[
                dict(type="output_text", text=json.dumps(self.spec))])]))
        spec = predict(PDF, model="lab:test", config=self.config)
        body = self.post.call_args.kwargs["json"]
        self.assertIn("image pixels", body["instructions"])
        self.assertEqual("input_image", body["input"][0]["content"][1]["type"])
        box = self.spec["regions"]["locker_box"]["bbox"]
        self.assertEqual(render_pdf(PDF)[1].to_pdf_points(box), spec["regions"]["locker_box"]["bbox"])

    def test_cli_url_hash_cache_and_refresh(self):
        self.chat()
        data = PDF.read_bytes()
        digest = sha256(data).hexdigest()
        url = "https://example.org/form?token=secret-sentinel"
        args = ["predict", url, "--model", "ollama:test", "--config", str(self.config),
                "--metrics", "json", "--cache-dir", str(self.root)]
        def pdf_response(*args, **kwargs):
            return nullcontext(httpx.Response(200, content=data, request=httpx.Request("GET", url)))
        with patch("httpx.stream", side_effect=pdf_response) as download:
            for extra, hit in [([], False), ([], True), (["--refresh-pdf"], False)]:
                result = CliRunner().invoke(app, args + extra)
                self.assertEqual(0, result.exit_code, result.output)
                metrics = json.loads(result.stderr)
                self.assertEqual(digest, metrics["pdf_sha256"])
                self.assertEqual(hit, metrics["pdf_cache_hit"])
                self.assertNotIn("secret-sentinel", result.stderr)
            self.assertEqual(2, download.call_count)
        self.post.assert_called_once()
        self.assertNotIn("secret-sentinel", str(self.post.call_args))
        path = self.root / "pdfs" / digest / "source.pdf"
        self.assertEqual(data, path.read_bytes())
        path.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            run(url, model="ollama:test", config=self.config, cache_dir=self.root)

    def test_reject_non_pdf_without_generation(self):
        url = "https://example.org/not-a-form"
        html = httpx.Response(200, content=b"<html>", request=httpx.Request("GET", url))
        with patch("httpx.stream", return_value=nullcontext(html)):
            with self.assertRaisesRegex(ValueError, "PDF header"):
                run(url, model="omlx:test", config=self.config, cache_dir=self.root)
        self.post.assert_not_called()
        self.assertEqual([], list(self.root.rglob("source.pdf")))

    def test_url_prediction_bypass_keeps_pdf_cache(self):
        self.chat()
        url = "https://example.org/form"
        response = httpx.Response(200, content=PDF.read_bytes(), request=httpx.Request("GET", url))
        with patch.dict("os.environ", {"GLOBALFORMS_CACHE_DIR": str(self.root)}), \
                patch("httpx.stream", return_value=nullcontext(response)) as download:
            for source in (url, url + "#page=2"):
                result = run(source, model="omlx:test", config=self.config, cache=False)
                self.assertFalse(result.metrics["cache_hit"])
            download.assert_called_once()
        self.assertEqual(2, self.post.call_count)

    def test_default_cache_and_cli_run_records(self):
        self.chat()
        args = ["predict", str(PDF), "--model", "ollama:qwen", "--config", str(self.config),
                "--metrics", "json"]
        folders = set()
        for flags, hit in [([], False), ([], True), (["--no-cache"], False)]:
            result = CliRunner().invoke(app, args + flags)
            self.assertEqual(0, result.exit_code, result.output)
            metrics = json.loads(result.stderr)
            folder = Path(metrics["run_dir"])
            folders.add(folder)
            self.assertEqual(folder.parent, (self.root / "output/runs").resolve())
            self.assertEqual(json.loads(result.stdout), json.loads((folder / "prediction.json").read_bytes()))
            self.assertEqual(metrics, json.loads((folder / "metrics.json").read_bytes()))
            self.assertIn("ollama:qwen", (folder / "run.log").read_text())
            self.assertEqual(hit, metrics["cache_hit"])
        self.assertEqual(3, len(folders))
        self.assertEqual(2, self.post.call_count)
        self.assertEqual(1, len(list((self.root / "output/cache").glob("*.json"))))

    def test_failure_retains_run_log_and_metrics(self):
        self.chat("length")
        result = CliRunner().invoke(app, ["predict", str(PDF), "--model", "ollama:test",
                                          "--config", str(self.config), "--output-dir", str(self.root / "runs")])
        self.assertEqual(1, result.exit_code)
        folder, = (self.root / "runs").iterdir()
        self.assertFalse((folder / "prediction.json").exists())
        self.assertIn("failed", (folder / "run.log").read_text())
        metrics = json.loads((folder / "metrics.json").read_bytes())
        self.assertEqual("failed", metrics["status"])
        self.assertIsNotNone(metrics["request_seconds"])

    def test_manifest_multiple_names_and_private_query(self):
        self.chat()
        for url, header in [("https://user:pw@example.org/form?token=secret-sentinel#page=1", 'attachment; filename="One.pdf"'),
                            ("https://example.org/Form%20Two.pdf", "")]:
            response = httpx.Response(200, content=PDF.read_bytes(), request=httpx.Request("GET", url),
                                      headers={"Content-Disposition": header})
            with patch("httpx.stream", return_value=nullcontext(response)):
                run(url, model="ollama:qwen", config=self.config)
        digest = sha256(PDF.read_bytes()).hexdigest()
        folder = self.root / "output/cache/pdfs" / digest
        info = json.loads((folder / "manifest.json").read_bytes())
        self.assertEqual(info["sha256"], digest)
        self.assertEqual(info["sources"], [
            {"url": "https://example.org/form", "original_filename": "One.pdf"},
            {"url": "https://example.org/Form%20Two.pdf", "original_filename": "Form Two.pdf"}])
        self.assertEqual(PDF.read_bytes(), (folder / "source.pdf").read_bytes())
        self.post.assert_called_once()

    def corner_spec(self, key):
        raw = json.loads(json.dumps(self.spec))
        del raw["schemaVersion"]
        for group in ("regions", "evidence"):
            for anchor in raw[group].values():
                del anchor["bbox"]
                anchor[key] = [100, 250, 400, 750] if key == "box_2d" else [250, 100, 750, 400]
        return raw

    def test_gemini_pdf_corners_without_rasterization(self):
        self.model["id"] = "google/gemini-4-neon"
        self.get.return_value = response({"data": [self.model]})
        raw = self.corner_spec("box_2d")
        self.post.return_value = response(dict(status="completed", output=[
            dict(type="message", content=[dict(type="output_text", text=json.dumps(raw))])]))
        kwargs = dict(model=self.model["id"], config=self.config)
        with patch("globalforms.predict.documents.render_pdf", side_effect=AssertionError):
            result = run(PDF, **kwargs)
            replay = run(PDF, **kwargs)
        self.assertEqual(result.spec, replay.spec)
        self.assertTrue(replay.metrics["cache_hit"])
        self.assertEqual(result.metrics["coordinates"], "box_2d")
        self.assertEqual(result.spec["schemaVersion"], "pilot-2")
        body = self.post.call_args.kwargs["json"]
        part, = body["input"][0]["content"]
        self.assertEqual(base64.b64decode(part["file_data"].split(",")[1]), PDF.read_bytes())
        self.assertIn("box_2d [ymin, xmin, ymax, xmax]", body["instructions"])
        schema = body["text"]["format"]["schema"]
        self.assertNotIn("schemaVersion", json.dumps(body))
        anchor = schema["$defs"]["Anchor"]
        self.assertEqual(set(anchor["properties"]), {"page", "box_2d"})
        self.assertEqual(anchor["required"], ["page", "box_2d"])
        self.assertIn(anchor["description"], body["instructions"])
        self.assertEqual(anchor["properties"]["box_2d"]["items"]["maximum"], 1000)
        pages = render_pdf(PDF)
        for group in ("regions", "evidence"):
            for item in result.spec[group].values():
                page = pages[item["page"] - 1]
                self.assertEqual(item["bbox"], page.normalized_to_points([250, 100, 500, 300]))

    def test_corner_conventions_and_per_page_dimensions(self):
        from globalforms.predict.documents import Frame, normalize, model_contract
        frames = [Frame((200, 400)), Frame((600, 800))]
        for key in ("box_2d", "bbox_2d"):
            raw = self.corner_spec(key)
            raw["schemaVersion"] = "1.0"
            raw["regions"]["locker_box"]["page"] = 1
            spec = normalize(raw, frames, key)
            self.assertEqual(spec["schemaVersion"], "pilot-2")
            self.assertEqual(spec["regions"]["locker_box"]["bbox"], [50, 40, 100, 120])
            self.assertEqual(spec["regions"]["date_box"]["bbox"], [150, 80, 300, 240])
            self.assertIn(key, raw["regions"]["locker_box"])
            self.assertNotIn("schemaVersion", model_contract(key)[0])
        from globalforms import PredictFormSpec
        self.assertIn("schemaVersion", PredictFormSpec.model_json_schema()["required"])

    def test_reject_malformed_corners(self):
        from globalforms.predict.documents import Frame, normalize
        for bad in ([100, 100, 0, 400], [0, 0, 0, 10], [0, 0, 10, 1001],
                    [-1, 0, 10, 20], [0, 0, 20], [False, 0, 10, 100], [0, 0, 1, float("nan")]):
            raw = self.corner_spec("box_2d")
            raw["regions"]["locker_box"]["box_2d"] = bad
            with self.subTest(box=bad), self.assertRaises(ValueError):
                normalize(raw, [Frame((200, 400))] * 2, "box_2d")
        with self.assertRaisesRegex(ValueError, "box_2d"):
            normalize(self.spec, [Frame((200, 400))] * 2, "box_2d")

    def test_gemini_raster_and_qwen_opt_in(self):
        from globalforms.predict.documents import prepare
        self.config.write_text('[providers.lab]\nbase_url="http://localhost:9000/v1"\n'
                               '[providers.ollama]\ncoordinates="bbox_2d"')
        for model, key, order in (("lab:gemini-3.8-flash", "box_2d", "ymin, xmin, ymax, xmax"),
                                  ("ollama:qwen4:35b-a3b", "bbox_2d", "xmin, ymin, xmax, ymax")):
            request, frames = prepare(PDF.read_bytes(), resolve(model, self.config))
            system, user = request["messages"]
            self.assertIn(f"{key} [{order}]", system["content"])
            self.assertNotIn("schemaVersion", system["content"])
            self.assertEqual(len(frames), len(render_pdf(PDF)))
            self.assertEqual(user["content"][1]["type"], "image_url")

    def test_gemini_override_and_cache_contract(self):
        self.model["id"] = "google/gemini-3.8-flash"
        self.get.return_value = response({"data": [self.model]})
        self.config.write_text('[providers.gateway]\ncoordinates="points"')
        self.spec["schemaVersion"] = "2.0.0"
        self.post.return_value = response(dict(status="completed", output=[
            dict(type="message", content=[dict(type="output_text", text=json.dumps(self.spec))])]))
        result = run(PDF, model=self.model["id"], config=self.config)
        self.assertEqual(result.metrics["coordinates"], "points")
        self.assertEqual(result.spec["schemaVersion"], "pilot-2")
        self.assertIn("PDF points", self.post.call_args.kwargs["json"]["instructions"])
        self.config.write_text("")
        with self.assertRaisesRegex(ValueError, "box_2d"):
            run(PDF, model=self.model["id"], config=self.config)
        self.assertEqual(self.post.call_count, 2)

    def test_long_local_reads_and_cache(self):
        self.chat()
        self.config.write_text('[providers.ollama]\nread_timeout_seconds=900')
        kwargs = dict(model="ollama:qwen4:35b-a3b", config=self.config)
        run(PDF, **kwargs)
        self.assertEqual(self.post.call_args.kwargs["timeout"].read, 900)
        self.config.write_text("")
        self.assertTrue(run(PDF, **kwargs).metrics["cache_hit"])
        self.assertEqual(resolve(kwargs["model"], self.config).settings.read_timeout_seconds, 600)
        self.config.write_text('[providers.ollama]\nread_timeout_seconds=0')
        with self.assertRaises(ValueError):
            run(PDF, **kwargs)
        self.post.assert_called_once()
