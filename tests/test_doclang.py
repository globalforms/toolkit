"""Run with just the shared PDF extra, without a model download."""
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

if any(find_spec(name) is None for name in ("httpx2", "filelock", "pypdfium2", "PIL")):
    raise unittest.SkipTest("Install the pdf extra")

from typer.testing import CliRunner

from globalforms.cli import app
from globalforms.doclang import generate_doclang

PDF = Path(__file__).resolve().parents[1] / "fixtures/locker/locker.pdf"


class DocLangTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    @patch("globalforms.doclang._load_generator")
    def test_doclang_cache(self, load):
        def convert(image):
            self.assertTrue(image.read_bytes().startswith(b"\x89PNG"))
            return "<doclang>café</doclang>"

        load.return_value = convert
        result = CliRunner().invoke(app, ["doclang", str(PDF), "--cache-dir", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        manifest = Path(result.stdout.strip())
        info = json.loads(manifest.read_bytes())
        self.assertEqual(info["settings"]["pdf_sha256"], sha256(PDF.read_bytes()).hexdigest())
        xml = (manifest.parent / "document.dclg").read_bytes()
        root = ET.fromstring(xml)
        self.assertEqual(root.tag, "{https://www.doclang.ai/ns/v0}doclang")
        self.assertEqual(len(root.findall("{*}page_break")), 1)
        archive = manifest.parent / "document.dclx"
        with ZipFile(archive) as package:
            self.assertEqual(package.read("document.xml"), xml)
            for n in (1, 2):
                self.assertTrue(package.read(f"pages/{n}.png").startswith(b"\x89PNG"))
        archive.unlink()
        del info["exports"]
        manifest.write_text(json.dumps(info))
        generate_doclang(PDF, cache_dir=self.root)
        self.assertTrue(archive.exists())
        page = manifest.parent / info["pages"][0]["file"]
        self.assertEqual(page.read_text(encoding="utf-8"), "<doclang>café</doclang>")
        self.assertEqual(generate_doclang(PDF.read_bytes(), cache_dir=self.root), manifest)
        url = "https://example.org/form.pdf?token=secret"
        with patch("globalforms.sources._download", return_value=(PDF.read_bytes(), None)) as get:
            self.assertEqual(generate_doclang(url, cache_dir=self.root), manifest)
            self.assertEqual(generate_doclang(url, cache_dir=self.root), manifest)
            get.assert_called_once_with(url)
        self.assertNotIn("secret", manifest.read_text())
        load.assert_called_once()
        page.write_bytes(b"corrupt")
        load.return_value = lambda image: "<doclang>truncated"
        with self.assertRaisesRegex(ValueError, "page 1"):
            generate_doclang(PDF, cache_dir=self.root)
        self.assertFalse(manifest.exists())
        load.return_value = convert
        self.assertEqual(generate_doclang(PDF, cache_dir=self.root), manifest)
        self.assertTrue(manifest.exists())
