from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from typer.testing import CliRunner

from globalforms.cli import app

if find_spec("pydantic_ai") is None:
    raise unittest.SkipTest("Install the translate extra")

from globalforms.translate import translate_document

XML = b"""<doclang xmlns="https://www.doclang.ai/ns/v0" version="0.12">
<heading level="2"><location value="15"/> Nombre </heading>
<text>123</text><picture><label value="logo"/></picture><page_break/>
<table><fcel/>Fecha<nl/>Hora</table><text>https://example.org</text></doclang>"""


def respond(deployment, request, metrics):
    names = {"Nombre": "Name & <ID>", "Fecha": "Date", "Hora": "Time"}
    rows = json.loads(request.content[0])
    return {"translations": [dict(id=row["id"], text=names[row["text"]]) for row in reversed(rows)]}


class TranslateTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "document.dclx"
        with ZipFile(self.source, "w") as package:
            package.writestr("document.xml", XML)
            package.writestr("pages/1.png", b"original")
            package.writestr("pages/2.png", b"second")
        self.options = dict(to="en", model="ollama:test", output_dir=self.root, cache_dir=self.root)

    @patch("globalforms.translate.dispatch", side_effect=respond)
    def test_package_and_manifest(self, send):
        original = self.source.read_bytes()
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps({"exports": {"document.dclx": sha256(original).hexdigest()}}))
        result = CliRunner().invoke(app, ["translate", str(manifest), "--to", "en", "--model",
                                          "ollama:test", "--output-dir", str(self.root),
                                          "--cache-dir", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        output = Path(result.stdout.strip())
        expected = XML.replace(b"Nombre", b"Name &amp; &lt;ID&gt;").replace(b"Fecha", b"Date").replace(b"Hora", b"Time")
        with ZipFile(output) as package:
            self.assertEqual(package.read("document.xml"), expected)
            self.assertEqual(package.read("pages/1.png"), b"original")
            self.assertEqual(package.read("pages/2.png"), b"second")
        self.assertEqual(output.with_suffix(".dclg").read_bytes(), expected)
        self.assertEqual(self.source.read_bytes(), original)
        replay = translate_document(self.source, **self.options)
        report = json.loads(replay.with_name("translations.json").read_bytes())
        self.assertTrue(all(page["batches"][0]["cache_hit"] for page in report["pages"]))
        self.assertEqual(send.call_count, 2)
        self.source.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "stale"):
            translate_document(manifest, **self.options)

    @patch("globalforms.translate.dispatch", side_effect=respond)
    def test_xml_only(self, send):
        source = self.root / "form.dclg"
        source.write_bytes(XML)
        result = translate_document(source, **self.options)
        self.assertEqual(result.name, "form.en.dclg")
        self.assertFalse(result.with_suffix(".dclx").exists())
        translate_document(source, cache=False, **self.options)
        self.assertEqual(send.call_count, 4)

    @patch("globalforms.translate.dispatch")
    def test_invalid_responses(self, send):
        valid = dict(id="p1.1", text="Name")
        for rows in ([], [valid, valid], [dict(id="other", text="X")], [dict(id="p1.1", text=" ")]):
            send.return_value = {"translations": rows}
            with self.assertRaisesRegex(ValueError, "segment ID"):
                translate_document(self.source, **self.options)
        self.assertFalse(list(self.root.rglob("translations.json")))

    @patch("globalforms.translate.dispatch", side_effect=respond)
    def test_dense_page_and_empty_page(self, send):
        source = self.root / "dense.dclg"
        source.write_text("<doclang>" + "<text>Nombre</text>" * 25 + "<page_break/><text>123</text></doclang>")
        result = translate_document(source, **self.options)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(result.read_text().count("Name &amp;"), 25)

    @patch("globalforms.translate.dispatch")
    def test_bad_xml_character_is_not_cached(self, send):
        send.return_value = {"translations": [dict(id="p1.1", text="bad\x01")]}
        with self.assertRaisesRegex(ValueError, "Invalid XML"):
            translate_document(self.source, **self.options)
        self.assertFalse(list(self.root.rglob("*.json")))
