"""Package page markup and rasters for the DocLang viewer."""
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from globalforms.cache import atomic_write
from globalforms.rasterize import render_pdf

CONTENT_TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/document.xml" ContentType="application/vnd.doclang.document+xml"/>
</Types>"""
RELATIONSHIPS = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://doclang.ai/ns/package/2026/relationships/document"
                Target="document.xml"/>
</Relationships>"""


def export_viewer(folder, filenames, data, *, dpi):
    # Match the viewer's native package layout. Preserve mixed content verbatim.
    bodies = []
    for number, name in enumerate(filenames, 1):
        text = (folder / name).read_text(encoding="utf-8").strip()
        try:
            page = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid DocLang XML on page {number}: {exc}") from exc
        if page.tag != "doclang" or page.find(".//page_break") is not None:
            raise ValueError(f"Expected a single DocLang page in {name}")
        bodies.append(text.removeprefix("<doclang>").removesuffix("</doclang>"))
    xml = ('<doclang xmlns="https://www.doclang.ai/ns/v0" version="0.12">'
           + "<page_break/>".join(bodies) + "</doclang>").encode()
    atomic_write(folder / "document.dclg", xml)
    with TemporaryDirectory(dir=folder) as temp:
        archive = Path(temp) / "document.dclx"
        with ZipFile(archive, "w") as package:
            package.writestr("[Content_Types].xml", CONTENT_TYPES)
            package.writestr("_rels/.rels", RELATIONSHIPS)
            package.writestr("document.xml", xml)
            for number in range(1, len(filenames) + 1):
                page, = render_pdf(data, dpi=dpi, pages=[number])
                package.writestr(f"pages/{number}.png", page.png)
        archive.chmod(0o600)
        archive.replace(folder / archive.name)
