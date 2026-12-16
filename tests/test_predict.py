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
