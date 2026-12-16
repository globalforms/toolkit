"""Rasterize PDF pages to PNG with exact point-to-pixel transforms.

The pilot coordinate frame is one-based pages and ``[x, y, width, height]`` in
top-left PDF points relative to the unrotated CropBox (``spec.Anchor``).
``render_pdf`` rasterizes pages with pypdfium2 (the ``raster`` extra), and each
``RenderedPage`` maps boxes between raster pixels and that frame exactly, at
any resolution. Pages with nonzero ``/Rotate`` are rejected to match the pilot
frame, like ``fixtures.pdf_page_png``.
"""

import base64
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Iterable, Sequence

# Matches the fixtures pipeline's pdftoppm -scale-to 1200 convention.
DEFAULT_MAX_EDGE_PX = 1200


@dataclass(frozen=True)
class RenderedPage:
    """One rasterized page: PNG bytes, CropBox extent in points, raster size in pixels."""

    page: int
    png: bytes
    size_pts: tuple[float, float]
    image_size: tuple[int, int]

    @property
    def scale(self) -> tuple[float, float]:
        """Pixels per PDF point on each axis; exact for the rendered raster."""
        return self.image_size[0] / self.size_pts[0], self.image_size[1] / self.size_pts[1]

    def to_pdf_points(self, box: Sequence[float]) -> list[float]:
        """Map an ``[x, y, width, height]`` box in top-left raster pixels to PDF points."""
        scale_x, scale_y = self.scale
        x, y, width, height = box
        return [x / scale_x, y / scale_y, width / scale_x, height / scale_y]

    def to_image_points(self, box: Sequence[float]) -> list[float]:
        """Map an ``[x, y, width, height]`` box in PDF points to top-left raster pixels."""
        scale_x, scale_y = self.scale
        x, y, width, height = box
        return [x * scale_x, y * scale_y, width * scale_x, height * scale_y]

    def normalized_to_points(self, box: Sequence[float]) -> list[float]:
        """Map a box normalized to 0-1000 per axis to PDF points (Qwen-VL style grounding)."""
        width_pts, height_pts = self.size_pts
        x, y, width, height = box
        return [x / 1000 * width_pts, y / 1000 * height_pts,
                width / 1000 * width_pts, height / 1000 * height_pts]

    def data_url(self) -> str:
        """The raster as a data URL for a Responses API ``input_image`` part."""
        return "data:image/png;base64," + base64.b64encode(self.png).decode("ascii")


def _page_size(page, number):
    rotation = page.get_rotation()
    if rotation:
        raise ValueError(
            f"Expected an unrotated page {number} of the PDF, got /Rotate {rotation}")
    size_pts = tuple(float(value) for value in page.get_size())
    if min(size_pts) <= 0:
        raise ValueError(f"Page {number} has a degenerate CropBox {size_pts}")
    return size_pts


def pdf_page_sizes(pdf: str | Path | bytes) -> list[tuple[float, float]]:
    """Read the same page geometry as render_pdf without creating any bitmaps."""
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(pdf) as document:
        return [_page_size(document[i], i + 1) for i in range(len(document))]


def render_pdf(pdf: str | Path | bytes, *, max_edge_px: int = DEFAULT_MAX_EDGE_PX,
               dpi: float | None = None, pages: Iterable[int] | None = None) -> list[RenderedPage]:
    """Rasterize pages (one-based ``pages``, default all) to PNG rasters.

    By default the longest raster edge is capped at ``max_edge_px``; ``dpi``
    takes precedence and renders each page at exactly that resolution (pixels =
    PDF points x dpi / 72). Servers often clamp larger images -- oMLX defaults
    to a 2048 px longest side, about 186 DPI on US Letter -- so check the
    deployment before sending more. The actual size is whatever the renderer
    produces, and transforms derive from it, so boxes round-trip exactly.
    Accepts a path or in-memory PDF bytes.
    """
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise RuntimeError(
            "Rasterizing PDF pages requires the raster extra: "
            "uv sync --locked --extra raster") from exc

    if max_edge_px <= 0:
        raise ValueError("max_edge_px must be positive")
    if dpi is not None and dpi <= 0:
        raise ValueError("dpi must be positive")
    rendered = []
    with pdfium.PdfDocument(pdf) as document:
        total = len(document)
        selected = range(1, total + 1) if pages is None else pages
        for number in selected:
            if not isinstance(number, int) or not 1 <= number <= total:
                raise ValueError(f"Page {number!r} is outside 1..{total} of the PDF")
            page = document[number - 1]
            size_pts = _page_size(page, number)
            scale = dpi / 72 if dpi else max_edge_px / max(size_pts)
            bitmap = page.render(scale=scale)
            try:
                raster = bitmap.to_pil()
                handle = BytesIO()
                raster.save(handle, format="PNG")
                rendered.append(RenderedPage(number, handle.getvalue(), size_pts, raster.size))
            finally:
                bitmap.close()
    return rendered