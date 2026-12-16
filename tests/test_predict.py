"""One-shot protocol checks with real fixture rasters and offline HTTP responses."""
import asyncio
import base64
from contextlib import nullcontext
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import warnings
from unittest.mock import Mock, patch

if any(find_spec(name) is None for name in ("pydantic_ai", "httpx2", "filelock", "pypdfium2", "PIL")):
    raise unittest.SkipTest("Install the predict extra")

import httpx2
from typer.testing import CliRunner

from globalforms.predict import predict, run
from globalforms.predict.cli import app
from globalforms.predict.providers import resolve
from globalforms.rasterize import render_pdf

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "locker"
PDF = FIXTURE / "locker.pdf"


class PredictionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enter_patch(patch("globalforms.predict.paths.CHECKOUT", self.root))
        self.config = self.root / "config.toml"
        self.config.write_text("")
        self.spec = json.loads((FIXTURE / "reference.json").read_bytes())
        self.post = Mock()
        self.get = self.enter_patch(patch("httpx2.get", side_effect=AssertionError))

        async def respond(transport, request):
            return self.post(str(request.url), headers=request.headers, json=json.loads(request.content),
                             timeout=request.extensions["timeout"])

        self.enter_patch(patch.object(httpx2.AsyncHTTPTransport, "handle_async_request", respond))
        self.enter_patch(patch.dict("os.environ", {"AI_GATEWAY_API_KEY": "hosted", "GOOGLE_API_KEY": "google",
                                                  "OPENAI_API_KEY": "openai", "ANTHROPIC_API_KEY": "claude"},
                                    clear=True))

    def enter_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def chat(self, reason="stop"):
        self.post.return_value = httpx2.Response(200, json={
            "id": "test", "model": "qwen", "object": "chat.completion", "created": 1,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(self.spec)},
                         "finish_reason": reason}]})

    def google(self, spec):
        self.post.return_value = httpx2.Response(200, json={
            "candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(spec)}]},
                            "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "thoughtsTokenCount": 2}})

    def test_pdf_points_reject_invalid_geometry_before_caching(self):
        for change, message in [({"page": 999}, "unknown page"), ({"bbox": [9999, 0, 10, 10]}, "outside page")]:
            with self.subTest(change=change):
                self.spec["regions"]["locker_box"] = {"page": 1, "bbox": [1, 1, 10, 10], **change}
                self.chat()
                with self.assertRaisesRegex(ValueError, message):
                    run(PDF, model="vercel:test/vlm", config=self.config, cache_dir=self.root)
                self.assertFalse(list(self.root.glob("*.json")))

    def test_cached_geometry_is_checked_without_redispatch(self):
        self.chat()
        options = dict(model="vercel:test/vlm", config=self.config, cache_dir=self.root)
        run(PDF, **options)
        path, = self.root.glob("*.json")
        self.spec["regions"]["locker_box"]["page"] = 999
        path.write_text(json.dumps(self.spec))
        with self.assertRaisesRegex(ValueError, "unknown page"):
            run(PDF, **options)
        self.post.assert_called_once()

    def test_malformed_pdf_records_sanitized_failure_before_dispatch(self):
        broken = self.root / "private.pdf"
        broken.write_bytes(b"%PDF-broken-private")
        for model in ("google:gemini-test", "ollama:test", "vercel:test/vlm"):
            with self.subTest(model=model):
                runs = self.root / model.split(":")[0]
                result = CliRunner().invoke(app, ["predict", str(broken), "--model", model,
                                                  "--config", str(self.config), "--output-dir", str(runs)])
                self.assertEqual(result.exit_code, 1)
                self.assertIn("Could not read PDF", result.stderr)
                folder, = runs.iterdir()
                self.assertFalse((folder / "prediction.json").exists())
                metrics = (folder / "metrics.json").read_text()
                log = (folder / "run.log").read_text()
                self.assertEqual(json.loads(metrics)["status"], "failed")
                self.assertIn("failed", log)
                self.assertNotIn("private.pdf", metrics + log)
                self.assertNotIn("%PDF-broken-private", metrics + log)
        self.post.assert_not_called()

    def test_configuration_enums_round_trip(self):
        from globalforms.predict.options import Coordinates, InputMode, OutputMode, Protocol
        self.config.write_text('[models.test]\nprovider="ollama"\nmodel="local"\nprofile="qwen4-vl"\nprotocol="responses"')
        settings = resolve("test", self.config).settings
        self.assertIs(settings.protocol, Protocol.RESPONSES)
        self.assertIs(settings.input, InputMode.IMAGE)
        self.assertIs(settings.output, OutputMode.PROMPT)
        self.assertIs(settings.coordinates, Coordinates.NORMALIZED)
        self.assertEqual(settings.model_dump(mode="json")["protocol"], "responses")

    def test_vercel_is_optional(self):
        self.chat()
        result = run(PDF, model="vercel:test/vlm", config=self.config)
        self.assertEqual(self.spec, result.spec)
        self.assertIsNone(result.metrics["estimated_usd"])
        self.assertGreaterEqual(result.metrics["total_seconds"], result.metrics["request_seconds"])
        call = self.post.call_args
        self.assertEqual(call.args[0], "https://ai-gateway.vercel.sh/v1/chat/completions")
        self.assertEqual("Bearer hosted", call.kwargs["headers"]["Authorization"])
        self.assertIn("application/pdf", json.dumps(call.kwargs["json"]))
        self.get.assert_not_called()

    def test_hosted_errors_do_not_retry(self):
        for model in ["google:gemini-4-neon", "anthropic:claude-sonnet-4-6", "openai:gpt-6.1-sol"]:
            with self.subTest(model=model):
                self.post.reset_mock()
                self.post.return_value = httpx2.Response(429, json={"error": {"message": "slow", "code": 429}})
                with self.assertRaisesRegex(ValueError, "429"):
                    predict(PDF, model=model, config=self.config)
                self.post.assert_called_once()

    def test_anthropic_direct_and_vercel_share_image_defaults(self):
        # Pydantic AI consumes an SSE stream for large Anthropic output limits.
        events = [
            ("message_start", {"message": {"id": "test", "type": "message", "role": "assistant",
                                           "model": "claude-sonnet-4-6", "content": [],
                                           "usage": {"input_tokens": 10, "output_tokens": 0}}}),
            ("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}),
            ("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": json.dumps(self.spec)}}),
            ("content_block_stop", {"index": 0}),
            ("message_delta", {"delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 20}}),
            ("message_stop", {}),
        ]
        data = "".join(f"event: {kind}\ndata: {json.dumps(dict(type=kind, **body))}\n\n" for kind, body in events)
        self.post.return_value = httpx2.Response(200, text=data, headers={"content-type": "text/event-stream"})
        result = run(PDF, model="anthropic:claude-sonnet-4-6", config=self.config)
        call = self.post.call_args
        self.assertEqual(call.args[0], "https://api.anthropic.com/v1/messages")
        self.assertEqual(call.kwargs["headers"]["authorization"], "Bearer claude")
        self.assertEqual(result.metrics["coordinates"], "pixels")
        part = call.kwargs["json"]["messages"][0]["content"][1]
        self.assertEqual(base64.b64decode(part["source"]["data"]), render_pdf(PDF)[0].png)
        via_gateway = resolve("vercel:anthropic/claude-sonnet-4-6", self.config)
        self.assertEqual(via_gateway.settings.coordinates, "pixels")
        self.assertEqual(via_gateway.settings.input, "image")

    def test_no_catalog_or_inference_for_inspection(self):
        result = CliRunner().invoke(app, ["inspect", "google:gemini-4-neon", "--config", str(self.config)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(json.loads(result.stdout)["settings"]["input"], "pdf")
        self.get.assert_not_called()
        self.post.assert_not_called()

    def test_qwen_wire_and_model_cache_identity(self):
        self.config.write_text('[providers.ollama]\ncoordinates="bbox_2d"')
        self.spec = self.corner_spec("bbox_2d")
        self.chat()
        for name in ("qwen4:a", "qwen4:b"):
            run(PDF, model="ollama:" + name, config=self.config)
            call = self.post.call_args
            body = call.kwargs["json"]
            self.assertEqual(body["model"], name)
            self.assertNotIn("max_tokens", body)
            self.assertNotIn("response_format", body)
            system, user = body["messages"]
            self.assertIn("bbox_2d", system["content"])
            for index, page in enumerate(render_pdf(PDF)):
                data = user["content"][2 * index + 1]["image_url"]["url"]
                self.assertEqual(base64.b64decode(data.split(",")[1]), page.png)
        self.assertEqual(self.post.call_count, 2)

    def test_sync_prediction_inside_notebook_loop(self):
        self.chat()

        async def notebook():
            return run(PDF, model="ollama:qwen", config=self.config)

        result = asyncio.run(notebook())
        self.assertEqual(result.metrics["finish_reason"], "stop")
        self.post.assert_called_once()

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
        self.assertNotIn("authorization", call.kwargs["headers"])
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
        self.config.write_text('[providers.vercel]\nbase_url="http://localhost:9000/v1"')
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
        self.assertEqual("Bearer local", self.post.call_args.kwargs["headers"]["Authorization"])

    def test_custom_responses_pixels(self):
        self.config.write_text('[providers.lab]\nbase_url="http://localhost:9000/v1"\n'
                               'protocol="responses"\ncoordinates="pixels"')
        self.post.return_value = httpx2.Response(200, json=dict(
            id="resp", model="test", created_at=1, status="completed", output=[dict(type="message", role="assistant", id="msg", content=[
                dict(type="output_text", annotations=[], text=json.dumps(self.spec))])]))
        spec = predict(PDF, model="lab:test", config=self.config)
        body = self.post.call_args.kwargs["json"]
        self.assertIs(body["store"], False)
        self.assertIn("image pixels", json.dumps(body))
        self.assertEqual("input_image", body["input"][-1]["content"][1]["type"])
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
            return nullcontext(httpx2.Response(200, content=data, request=httpx2.Request("GET", url)))
        with patch("httpx2.stream", side_effect=pdf_response) as download:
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
        html = httpx2.Response(200, content=b"<html>", request=httpx2.Request("GET", url))
        with patch("httpx2.stream", return_value=nullcontext(html)):
            with self.assertRaisesRegex(ValueError, "PDF header"):
                run(url, model="omlx:test", config=self.config, cache_dir=self.root)
        self.post.assert_not_called()
        self.assertEqual([], list(self.root.rglob("source.pdf")))

    def test_url_prediction_bypass_keeps_pdf_cache(self):
        self.chat()
        url = "https://example.org/form"
        response = httpx2.Response(200, content=PDF.read_bytes(), request=httpx2.Request("GET", url))
        with patch.dict("os.environ", {"GLOBALFORMS_CACHE_DIR": str(self.root)}), \
                patch("httpx2.stream", return_value=nullcontext(response)) as download:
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

    def test_sdk_warnings_do_not_corrupt_json_metrics(self):
        self.google(self.corner_spec("box_2d"))
        from globalforms.predict.transport import dispatch

        def warn(*args):
            warnings.warn("private warning text", UserWarning)
            return dispatch(*args)

        with patch("globalforms.predict.api.dispatch", side_effect=warn):
            result = CliRunner().invoke(app, ["predict", str(PDF), "--model", "google:gemini-3.5-flash-lite",
                                              "--config", str(self.config), "--metrics", "json"])
        self.assertEqual(result.exit_code, 0, result.output)
        metrics = json.loads(result.stderr)
        self.assertIn("UserWarning", metrics["warnings"])
        self.assertNotIn("private warning text", result.stderr)
        self.assertEqual(metrics, json.loads((Path(metrics["run_dir"]) / "metrics.json").read_bytes()))

    def test_chat_reply_on_responses_endpoint_records_failure(self):
        self.config.write_text('[providers.lab]\nbase_url="http://localhost:9000/v1"\nprotocol="responses"')
        self.chat()
        result = CliRunner().invoke(app, ["predict", str(PDF), "--model", "lab:test",
                                          "--config", str(self.config), "--output-dir", str(self.root / "runs")])
        self.assertIsInstance(result.exception, SystemExit)
        self.assertEqual(result.exit_code, 1)
        self.post.assert_called_once()
        folder, = (self.root / "runs").iterdir()
        self.assertFalse((folder / "prediction.json").exists())
        metrics = json.loads((folder / "metrics.json").read_bytes())
        self.assertEqual(metrics["status"], "failed")
        log = (folder / "run.log").read_text()
        self.assertIn(metrics["error"], log)
        self.assertNotIn("locker_box", log + json.dumps(metrics))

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
            response = httpx2.Response(200, content=PDF.read_bytes(), request=httpx2.Request("GET", url),
                                      headers={"Content-Disposition": header})
            with patch("httpx2.stream", return_value=nullcontext(response)):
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
        self.google(self.corner_spec("box_2d"))
        kwargs = dict(model="google:gemini-4-neon", config=self.config)
        with patch("globalforms.predict.documents.render_pdf", side_effect=AssertionError):
            result = run(PDF, **kwargs)
            replay = run(PDF, **kwargs)
        self.assertEqual(result.spec, replay.spec)
        self.assertTrue(replay.metrics["cache_hit"])
        self.assertEqual(result.metrics["coordinates"], "box_2d")
        self.assertEqual(result.spec["schemaVersion"], "pilot-2")
        body = self.post.call_args.kwargs["json"]
        self.assertEqual(self.post.call_args.kwargs["headers"]["x-goog-api-key"], "google")
        self.assertEqual(result.metrics["output_tokens"], 7)
        self.assertIsNotNone(result.metrics["estimated_usd"])
        part, = body["contents"][0]["parts"]
        self.assertEqual(base64.urlsafe_b64decode(part["inlineData"]["data"]), PDF.read_bytes())
        instructions = body["systemInstruction"]["parts"][0]["text"]
        self.assertIn("box_2d [ymin, xmin, ymax, xmax]", instructions)
        schema = body["generationConfig"]["responseJsonSchema"]
        self.assertNotIn("schemaVersion", json.dumps(body))
        anchor = schema["$defs"]["Anchor"]
        self.assertEqual(set(anchor["properties"]), {"page", "box_2d"})
        self.assertEqual(anchor["required"], ["page", "box_2d"])
        self.assertIn(anchor["description"], instructions)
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
            self.assertIn(f"{key} [{order}]", request.prompt)
            self.assertNotIn("schemaVersion", request.prompt)
            self.assertEqual(len(frames), len(render_pdf(PDF)))
            self.assertEqual(request.content[1].data, render_pdf(PDF)[0].png)

    def test_gemini_override_and_cache_contract(self):
        model = "google:gemini-3.8-flash"
        self.config.write_text('[providers.google]\ncoordinates="points"')
        self.spec["schemaVersion"] = "2.0.0"
        self.google(self.spec)
        result = run(PDF, model=model, config=self.config)
        self.assertEqual(result.metrics["coordinates"], "points")
        self.assertEqual(result.spec["schemaVersion"], "pilot-2")
        self.assertIn("PDF points", json.dumps(self.post.call_args.kwargs["json"]))
        self.config.write_text("")
        with self.assertRaisesRegex(ValueError, "box_2d"):
            run(PDF, model=model, config=self.config)
        self.assertEqual(self.post.call_count, 2)

    def test_long_local_reads_and_cache(self):
        self.chat()
        self.config.write_text('[providers.ollama]\nread_timeout_seconds=900')
        kwargs = dict(model="ollama:qwen4:35b-a3b", config=self.config)
        run(PDF, **kwargs)
        self.assertEqual(self.post.call_args.kwargs["timeout"]["read"], 900)
        self.config.write_text("")
        self.assertTrue(run(PDF, **kwargs).metrics["cache_hit"])
        self.assertEqual(resolve(kwargs["model"], self.config).settings.read_timeout_seconds, 600)
        self.config.write_text('[providers.ollama]\nread_timeout_seconds=0')
        with self.assertRaises(ValueError):
            run(PDF, **kwargs)
        self.post.assert_called_once()
