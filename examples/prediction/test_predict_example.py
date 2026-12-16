"""Exercise the examples without credentials, network access or a model server."""
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if find_spec("pydantic_ai") is None:
    raise unittest.SkipTest("Install the predict extra")

from typer.testing import CliRunner

from globalforms.predict import predict
from globalforms.predict.cli import app

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "models.toml"
FIXTURE = HERE.parents[1] / "fixtures/locker"
PDF = FIXTURE / "locker.pdf"


class PredictionExamples(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch("globalforms.predict.paths.CHECKOUT", self.root))
        self.enterContext(patch.dict("os.environ", {"GLOBALFORMS_CACHE_DIR": str(self.root / "cache")}, clear=True))
        self.reference = json.loads((FIXTURE / "reference.json").read_bytes())
        self.send = self.enterContext(patch("globalforms.predict.api.dispatch", return_value=self.reference))

    def test_python_example_and_cache(self):
        for fresh, hit in [([], False), ([], True), (["--fresh"], False)]:
            argv = [str(HERE / "predict.py"), "local", "--config", str(CONFIG), *fresh]
            out, err = StringIO(), StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(out), redirect_stderr(err):
                with self.assertRaises(SystemExit) as exit_info:
                    runpy.run_path(argv[0], run_name="__main__")
            self.assertEqual(exit_info.exception.code, 0, err.getvalue())
            self.assertEqual(json.loads(out.getvalue())["schemaVersion"], "pilot-2")
            self.assertEqual(json.loads(err.getvalue())["cache_hit"], hit)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.send.call_args.args[1].content[1].media_type, "image/png")
        self.assertFalse((self.root / "output/runs").exists())

    def test_pdf_bytes_and_cli_artifacts(self):
        spec = predict(PDF.read_bytes(), model="lab:served-id", config=CONFIG)
        self.assertEqual(spec, self.reference)
        self.assertEqual(self.send.call_args.args[1].content[0].media_type, "application/pdf")
        result = CliRunner().invoke(app, ["predict", str(PDF), "--model", "local",
                                         "--config", str(CONFIG), "--metrics", "json", "--no-cache",
                                         "--output-dir", str(self.root / "runs")])
        self.assertEqual(result.exit_code, 0, result.output)
        metrics = json.loads(result.stderr)
        folder = Path(metrics["run_dir"])
        self.assertEqual(json.loads(result.stdout)["schemaVersion"], "pilot-2")
        self.assertEqual(json.loads((folder / "prediction.json").read_bytes()), json.loads(result.stdout))
        self.assertEqual(json.loads((folder / "metrics.json").read_bytes()), metrics)
        self.assertIn("ollama:qwen3-vl:8b", (folder / "run.log").read_text())
        self.assertEqual(self.send.call_count, 2)

    def test_inspect_example_routes(self):
        for model, expected in {
            "local": ("chat", "image", "normalized", "prompt"),
            "lab:served-id": ("responses", "pdf", "points", "prompt"),
            "gemini_png": ("google", "image", "box_2d", "schema"),
            "google:gemini-3.5-flash-lite": ("google", "pdf", "box_2d", "schema"),
            "openai:gpt-4.1": ("responses", "pdf", "points", "prompt"),
            "anthropic:claude-sonnet-4-6": ("anthropic", "image", "pixels", "prompt"),
            "vercel:google/gemini-3.5-flash-lite": ("chat", "pdf", "box_2d", "prompt"),
        }.items():
            with self.subTest(model=model):
                result = CliRunner().invoke(app, ["inspect", model, "--config", str(CONFIG)])
                self.assertEqual(result.exit_code, 0, result.output)
                settings = json.loads(result.stdout)["settings"]
                self.assertEqual(tuple(settings[k] for k in ("protocol", "input", "coordinates", "output")), expected)
        self.send.assert_not_called()
