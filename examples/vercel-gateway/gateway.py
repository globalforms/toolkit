"""Generate pilot submissions through the Vercel AI Gateway Responses API."""

import base64
from enum import Enum
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from dotenv import dotenv_values
from filelock import FileLock
import typer

from contract import completion_contract, prediction_contract, validate_completion, validate_prediction
from globalforms import PredictFormSpec

app = typer.Typer(help=__doc__, add_completion=False)
GATEWAY_URL = "https://ai-gateway.vercel.sh/v1"
REPO_ROOT = Path(__file__).resolve().parents[2]


class MissingCredentialsError(RuntimeError):
    """No usable credential for a live dispatch."""


def resolve_base_url() -> str:
    """The transport endpoint: OPENAI_BASE_URL override, else the Vercel AI Gateway."""
    return os.getenv("OPENAI_BASE_URL") or GATEWAY_URL


def resolve_api_key() -> str:
    """The credential for the live transport, or a redirect to an offline path."""
    api_key = (os.getenv("AI_GATEWAY_API_KEY") or os.getenv("VERCEL_OIDC_TOKEN")
               or os.getenv("OPENAI_API_KEY"))
    if not api_key:
        raise MissingCredentialsError(
            "Live dispatch needs a credential, and none was found.\n\n"
            "  Vercel AI Gateway (the pilot reference transport): set AI_GATEWAY_API_KEY\n"
            "    (bring your own key) or VERCEL_OIDC_TOKEN, then re-run.\n"
            "  Bring your own provider: set OPENAI_BASE_URL and OPENAI_API_KEY to any\n"
            "    OpenAI-compatible endpoint (e.g. OpenAI's own API), then re-run.\n"
            "  No credentials handy? The offline checks work without them:\n"
            "    python contract.py validate < prediction.json\n"
            "    python score.py prediction.json review.json\n"
            "    Cached predictions also replay without credentials.")
    return api_key


def resolve_cache_dir(cache_dir: Path | None) -> Path:
    """Resolve the cache directory: explicit argument, then the standard env override,
    then a repo-local default under gitignored output/."""
    if cache_dir is not None:
        return Path(cache_dir).expanduser()
    override = os.environ.get("GLOBALFORMS_CACHE_DIR") or dotenv_values(REPO_ROOT / ".env").get("GLOBALFORMS_CACHE_DIR")
    if override:
        return Path(override).expanduser()
    return REPO_ROOT / "output" / "gateway" / "cache"


def generate_cached(*, model, name, contract, content, validate, cache_dir, client=None):
    request = {
        "model": model,
        "instructions": contract["prompt"],
        "input": [{"type": "message", "role": "user", "content": content}],
        # The pilot contract permits dynamic keys and sparse objects.
        "text": {"format": {
            "type": "json_schema", "name": name, "schema": contract["schema"], "strict": False,
        }},
        "store": False,
    }
    base_url = resolve_base_url()
    key = hashlib.sha256(json.dumps([base_url, request], sort_keys=True).encode()).hexdigest()
    cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = cache_dir / f"{key}.json"
    # Hold the per-request lock through dispatch and atomic publication.
    with FileLock(cache_dir / f"{key}.lock"):
        try:
            cached = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            pass
        else:
            return validate(json.loads(cached))

        attempt = cache_dir / f"{key}.attempt"
        if attempt.exists():
            raise RuntimeError(f"Previous dispatch has no usable result. Inspect {attempt} before retrying.")

        if client is None:
            from openai import OpenAI

            api_key = resolve_api_key()
            with OpenAI(api_key=api_key, base_url=base_url, max_retries=0) as gateway:
                result = dispatch(gateway, request, validate, attempt)
        else:
            result = dispatch(client, request, validate, attempt)

        handle = NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache_dir, delete=False)
        temp = Path(handle.name)
        try:
            with handle:
                json.dump(result, handle, allow_nan=False)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        attempt.unlink()
        return result


def dispatch(client, request, validate, attempt):
    """Dispatch once and validate; retain the raw output for review on failure.

    A failed dispatch keeps its attempt marker (retries stay blocked until a
    human inspects it), and the artifact beside the marker records the status,
    error and raw model output so evaluation workflows can analyze invalid
    predictions instead of losing them.
    """
    attempt.touch(mode=0o600, exist_ok=False)
    response = client.responses.create(**request)
    try:
        if response.status != "completed" or not response.output_text:
            raise ValueError(f"Gateway returned no complete JSON output ({response.status})")
        return validate(json.loads(response.output_text))
    except Exception as exc:
        artifact = attempt.with_name(attempt.name + ".json")
        temp = artifact.with_name(artifact.name + ".tmp")
        temp.write_text(json.dumps(
            {"status": response.status, "error": f"{type(exc).__name__}: {exc}",
             "raw_output": response.output_text or ""}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        temp.replace(artifact)
        raise


def predict_form_spec(model, pdf, cache_dir, *, client=None, rasterize=False,
                      image_box_space=None, raster_dpi=None):
    """Generate a Track A FormSpec from a blank PDF.

    With ``rasterize``, pages are sent as PNG ``input_image`` parts for endpoints
    that accept images but not PDF file input, and an explicit ``image_box_space``
    is required: predicted anchor boxes are remapped from that convention to PDF
    points after validation. The cache stores the model's raw output, so replay
    remaps again without double-applying.
    """
    if rasterize and image_box_space not in IMAGE_BOX_SPACES:
        raise ValueError(
            f"Rasterizing requires an explicit image box space, one of "
            f"{', '.join(IMAGE_BOX_SPACES)} (got {image_box_space!r}); the convention "
            "is provider-specific and a wrong guess silently misplaces every box")
    if rasterize:
        from globalforms.rasterize import render_pdf
        pages = render_pdf(pdf, dpi=raster_dpi)
        if not pages:
            raise ValueError("The PDF has no pages to rasterize")
        content = [{"type": "input_image", "image_url": page.data_url()} for page in pages]
        value = generate_cached(
            model=model, name="form_spec", contract=prediction_contract(),
            content=content, validate=validate_prediction, cache_dir=cache_dir, client=client,
        )
        return remap_image_boxes(value, pages, image_box_space)
    data = base64.b64encode(pdf).decode("ascii")
    return generate_cached(
        model=model, name="form_spec", contract=prediction_contract(),
        content=[{"type": "input_file", "filename": "form.pdf", "file_data": f"data:application/pdf;base64,{data}"}],
        validate=validate_prediction, cache_dir=cache_dir, client=client,
    )


class ImageBoxSpace(str, Enum):
    """Coordinate convention of predicted boxes when dispatching page rasters."""

    pixels = "pixels"      # top-left raster pixels, absolute
    normalized = "normalized"  # 0-1000 per axis (Qwen-VL style grounding)
    points = "points"      # already PDF points in the pilot frame


IMAGE_BOX_SPACES = tuple(space.value for space in ImageBoxSpace)


def remap_image_boxes(prediction, pages, space):
    """Convert predicted region/evidence boxes from the declared raster space to PDF points.

    The cache stores the model's raw output, so this is applied to every replay and
    must stay side-effect free apart from the returned boxes. Remapped boxes must
    land on the page (small edge overshoot allowed); a systematic miss means the
    declared space does not match the provider's convention at this resolution --
    the raw output stays cached, so replay with the matching space instead of
    dispatching again.
    """
    for group in ("regions", "evidence"):
        for anchor in prediction[group].values():
            number = anchor["page"]
            if not 1 <= number <= len(pages):
                raise ValueError(
                    f"Prediction references unknown page {number} of {len(pages)} rasterized pages")
            page = pages[number - 1]
            box = anchor["bbox"]
            if space == ImageBoxSpace.pixels:
                box = page.to_pdf_points(box)
            elif space == ImageBoxSpace.normalized:
                box = page.normalized_to_points(box)
            # "points" is already in the pilot frame.
            width_pts, height_pts = page.size_pts
            slack = 0.05 * max(width_pts, height_pts)
            x, y, width, height = box
            if (x < -slack or y < -slack
                    or x + width > width_pts + slack or y + height > height_pts + slack):
                raise ValueError(
                    f"{group} box [{x:.1f}, {y:.1f}, {width:.1f}, {height:.1f}] falls outside "
                    f"the {width_pts:.0f}x{height_pts:.0f} pt page {number}; the declared image "
                    f"box space {getattr(space, 'value', space)!r} does not match the provider's "
                    "convention at this resolution. The raw output is cached: replay with the "
                    "matching --image-box-space instead of dispatching again.")
            anchor["bbox"] = box
    return prediction


def predict_completion(model, spec, scenario, cache_dir, *, client=None):
    return generate_cached(
        model=model, name="completion", contract=completion_contract(spec),
        content=[{"type": "input_text", "text": json.dumps({"spec": spec, "scenario": scenario})}],
        validate=lambda value: validate_completion(spec["fields"], value),
        cache_dir=cache_dir, client=client,
    )


# Qwen-VL grounding: the model's native detection format is a flat JSON list of
# {"bbox_2d": [x1, y1, x2, y2], "label": ...} on a 0-1000 per-axis grid. Eliciting
# boxes in that format -- instead of inside the nested FormSpec schema -- keeps the
# grounding head in its trained mode; assembly into a FormSpec is a separate step.
GROUNDING_INSTRUCTIONS = (
    "Detect every form field and answer area on this page of a blank form. "
    'Return a JSON list of objects: {"bbox_2d": [x1, y1, x2, y2], "label": "<label>"}. '
    "Box only the writable input area -- the line, box or checkbox mark where someone writes or "
    "marks an answer -- not the printed label text and not surrounding whitespace. For "
    "multiple-choice questions, emit one entry per option, boxing that option's mark or answer "
    "line. Coordinates use the 0-1000 grid: x1,y1 is the top-left corner, x2,y2 the bottom-right. "
    "One entry per input area, labeled with its printed text when present. JSON only."
)


def grounding_contract():
    """Schema for the native bbox_2d grounding list (internal elicitation format)."""
    return {"prompt": GROUNDING_INSTRUCTIONS, "schema": {
        "type": "array",
        "items": {"type": "object", "additionalProperties": False,
                  "properties": {
                      "bbox_2d": {"type": "array", "items": {"type": "number"},
                                  "minItems": 4, "maxItems": 4},
                      "label": {"type": "string"}},
                  "required": ["bbox_2d", "label"]},
    }}


def validate_grounding(value):
    """Check the native bbox_2d list shape; keep values as emitted (grid space)."""
    if not isinstance(value, list):
        raise ValueError("Grounding output must be a JSON list of {bbox_2d, label} objects")
    grounded = []
    for index, item in enumerate(value):
        box = item.get("bbox_2d") if isinstance(item, dict) else None
        label = item.get("label") if isinstance(item, dict) else None
        if (not isinstance(box, list) or len(box) != 4
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box)):
            raise ValueError(f"Grounding item {index}: bbox_2d must be [x1, y1, x2, y2] numbers")
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"Grounding item {index}: label must be a nonblank string")
        grounded.append({"bbox_2d": [float(v) for v in box], "label": label.strip()})
    return grounded


def grounding_to_points(grounded, page):
    """Convert bbox_2d grid corners to [x, y, width, height] in top-left PDF points.

    Grid values clamp to 0-1000; degenerate boxes (no positive area after clamping)
    are dropped. The result carries the one-based page number.
    """
    width_pts, height_pts = page.size_pts
    results = []
    for item in grounded:
        x1, y1, x2, y2 = (min(max(v, 0.0), 1000.0) for v in item["bbox_2d"])
        if x2 <= x1 or y2 <= y1:
            continue
        results.append({"page": page.page, "label": item["label"],
                        "bbox": [x1 / 1000 * width_pts, y1 / 1000 * height_pts,
                                 (x2 - x1) / 1000 * width_pts, (y2 - y1) / 1000 * height_pts]})
    return results


def ground_page(model, pdf, page_number, cache_dir, *, client=None, dpi=None):
    """Ground one page's form fields with the native bbox_2d list format.

    Returns {page, label, bbox} entries in top-left PDF points. Per-page dispatch
    keeps the model in its single-image grounding mode; each page caches
    independently because the request embeds that page's raster.
    """
    from globalforms.rasterize import render_pdf
    page = render_pdf(pdf, dpi=dpi, pages=[page_number])[0]
    grounded = generate_cached(
        model=model, name="grounding", contract=grounding_contract(),
        content=[{"type": "input_image", "image_url": page.data_url()},
                 {"type": "input_text", "text": "Ground every form field and answer area on this page."}],
        validate=validate_grounding, cache_dir=cache_dir, client=client,
    )
    return grounding_to_points(grounded, page)


CONSOLIDATION_INSTRUCTIONS = (
    "You are given the grounded regions of a blank form: a JSON list of {id, label, page}. "
    "The boxes are already fixed; do not invent, move or re-describe coordinates. "
    "Produce the semantic layer of a pilot-2 FormSpec: "
    "- group regions into fields; each field owns one or more region ids;\n"
    "- for a choice field set type to \"choice\" and map each option caption to exactly one "
    "region id it owns via \"optionRegions\";\n"
    "- otherwise set type to \"text\" or \"date\" and list the owned region ids;\n"
    "- \"label\" is the printed field label; \"section\" is a section id or null; \"role\" a role or null;\n"
    "- \"evidenceIds\" may list grounded region ids that serve as printed-label evidence;\n"
    "- \"sections\" lists each section with an \"id\" and its printed \"title\". "
    "Return JSON only."
)


def consolidation_contract():
    """Schema for the semantics-only consolidation layer (coordinates never round-trip)."""
    return {"prompt": CONSOLIDATION_INSTRUCTIONS, "schema": {
        "type": "object", "additionalProperties": False,
        "required": ["sections", "fields"],
        "properties": {
            "sections": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["id", "title"],
                "properties": {"id": {"type": "string"}, "title": {"type": "string"}}}},
            "fields": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["id", "label", "type", "regionIds"],
                "properties": {
                    "id": {"type": "string"}, "label": {"type": "string"},
                    "type": {"enum": ["text", "date", "choice"]},
                    "regionIds": {"type": "array", "items": {"type": "string"}},
                    "optionRegions": {"type": "object", "additionalProperties": {"type": "string"}},
                    "evidenceIds": {"type": "array", "items": {"type": "string"}},
                    "section": {"type": ["string", "null"]},
                    "role": {"type": ["string", "null"]},
                }}},
        },
    }}


def assemble_form_spec(grounded, semantics):
    """Assemble a pilot-2 FormSpec: boxes come from grounding, semantics from the model.

    Grounded entries gain deterministic ids g1..gN in input order. Choice fields take
    their regions from optionRegions; the FormSpec validators catch unknown references
    and multiply owned regions.
    """
    by_id = {f"g{i}": entry for i, entry in enumerate(grounded, start=1)}
    regions = {rid: {"page": e["page"], "bbox": e["bbox"]} for rid, e in by_id.items()}
    evidence, fields, sections = {}, {}, {}
    for section in semantics.get("sections", []):
        sections[section["id"]] = {"title": section["title"], "evidenceIds": []}
    for field in semantics.get("fields", []):
        field_id = field["id"]
        if field["type"] == "choice":
            options = {str(k): str(v) for k, v in (field.get("optionRegions") or {}).items()}
            region_ids = list(options.values())
        else:
            options = {}
            region_ids = [str(r) for r in field.get("regionIds", [])]
        unknown = [r for r in region_ids if r not in by_id]
        unknown += [v for v in options.values() if v not in by_id]
        unknown += [str(e) for e in field.get("evidenceIds", []) if str(e) not in by_id]
        if unknown:
            raise ValueError(f"Field {field_id!r} references unknown grounded regions: {unknown}")
        for evidence_id in (str(e) for e in field.get("evidenceIds", [])):
            entry = by_id[evidence_id]
            evidence[evidence_id] = {"page": entry["page"], "bbox": entry["bbox"]}
        fields[field_id] = {
            "label": field["label"], "section": field.get("section"), "role": field.get("role"),
            "evidenceIds": [str(e) for e in field.get("evidenceIds", [])],
            "regions": region_ids, "type": field["type"], "options": options,
        }
    spec = PredictFormSpec.model_validate({
        "schemaVersion": "pilot-2", "fields": fields, "sections": sections,
        "regions": regions, "evidence": evidence, "rules": [], "validations": []})
    return spec.model_dump(mode="json", exclude_unset=True)


def validate_semantics(value):
    """Shape check for the consolidation layer; assembly happens after caching so the
    cache stores the model's raw semantics and replay re-assembles without double-applying."""
    if (not isinstance(value, dict)
            or not isinstance(value.get("fields"), list)
            or not isinstance(value.get("sections"), list)):
        raise ValueError("Consolidation output must be an object with 'fields' and 'sections' lists")
    return value


def consolidate_form_spec(model, grounded, cache_dir, *, client=None):
    """Assemble a pilot-2 FormSpec from grounded regions; the model adds semantics only."""
    listing = [{"id": f"g{i}", "label": e["label"], "page": e["page"]}
               for i, e in enumerate(grounded, start=1)]
    semantics = generate_cached(
        model=model, name="consolidation", contract=consolidation_contract(),
        content=[{"type": "input_text", "text": json.dumps(listing, ensure_ascii=False)}],
        validate=validate_semantics,
        cache_dir=cache_dir, client=client,
    )
    return assemble_form_spec(grounded, semantics)


@app.command()
def predict(model: str, pdf: Path, cache_dir: Path | None = typer.Argument(None),
            rasterize: bool = typer.Option(False, "--rasterize", help=(
                "Rasterize pages and send them as images, for endpoints that accept images "
                "but not PDF file input (requires the raster extra).")),
            image_box_space: ImageBoxSpace | None = typer.Option(None, "--image-box-space", help=(
                "Required with --rasterize. Coordinate convention of predicted boxes: pixels "
                "(absolute raster pixels, top-left), normalized (0-1000 per axis, Qwen-VL "
                "style grounding) or points (already PDF points).")),
            raster_dpi: float | None = typer.Option(None, "--raster-dpi", help=(
                "With --rasterize: render at this resolution instead of the 1200 px longest-edge "
                "default. Servers may clamp large images; the cache key includes the rendered "
                "content, so DPI changes never collide with earlier caches."))) -> None:
    """Generate a Track A FormSpec from a blank PDF.

    CACHE_DIR defaults to GLOBALFORMS_CACHE_DIR (env or repo .env), else output/gateway/cache.
    """
    if rasterize and image_box_space is None:
        typer.echo(
            "--rasterize requires --image-box-space: the box convention is provider-specific.\n"
            "  normalized  0-1000 per axis (Qwen-VL grounding)\n"
            "  pixels      absolute top-left raster pixels\n"
            "  points      already PDF points in the pilot frame",
            err=True)
        raise typer.Exit(code=1)
    try:
        value = predict_form_spec(model, pdf.read_bytes(), resolve_cache_dir(cache_dir),
                                  rasterize=rasterize, image_box_space=image_box_space,
                                  raster_dpi=raster_dpi)
    except MissingCredentialsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1)
    if rasterize:
        typer.echo(
            f"Note: boxes remapped from raster {image_box_space.value} space to PDF points; "
            "verify the provider's grounding convention (Form2Agent #338).", err=True)
    print(json.dumps(value))


@app.command()
def complete(model: str, spec: Path, scenario: Path, cache_dir: Path | None = typer.Argument(None)) -> None:
    """Generate a Track B submission using an oracle or recovered FormSpec.

    CACHE_DIR defaults to GLOBALFORMS_CACHE_DIR (env or repo .env), else output/gateway/cache.
    """
    try:
        value = predict_completion(model, json.loads(spec.read_text(encoding="utf-8")),
                                   scenario.read_text(encoding="utf-8"), resolve_cache_dir(cache_dir))
    except MissingCredentialsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1)
    print(json.dumps(value))


@app.command()
def ground(model: str, pdf: Path, cache_dir: Path | None = typer.Argument(None),
           page: int | None = typer.Option(None, "--page", help=(
               "Ground only this one-based page (default: every page).")),
           raster_dpi: float | None = typer.Option(None, "--raster-dpi", help=(
               "Render at this resolution instead of the 1200 px longest-edge default. "
               "Servers may clamp large images."))) -> None:
    """Ground form fields per page in Qwen's native bbox_2d list format.

    Prints one JSON list of {page, label, bbox} with bbox in top-left PDF points.
    Per-page dispatch keeps the model in its single-image grounding mode; each
    page caches independently. CACHE_DIR defaults to GLOBALFORMS_CACHE_DIR (env
    or repo .env), else output/gateway/cache.
    """
    try:
        from globalforms.rasterize import render_pdf
        pdf_bytes = pdf.read_bytes()
        numbers = [page] if page is not None else [p.page for p in render_pdf(pdf_bytes, dpi=raster_dpi)]
        results = []
        for number in numbers:
            results.extend(ground_page(model, pdf_bytes, number, resolve_cache_dir(cache_dir),
                                       dpi=raster_dpi))
    except MissingCredentialsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1)
    print(json.dumps(results))


@app.command()
def consolidate(model: str, grounding: Path, cache_dir: Path | None = typer.Argument(None)) -> None:
    """Assemble a pilot-2 FormSpec from a grounding JSON; boxes come from grounding only.

    The model supplies semantics (field grouping, types, options, sections) keyed by the
    grounded region ids; coordinates never round-trip through the model. CACHE_DIR defaults
    to GLOBALFORMS_CACHE_DIR (env or repo .env), else output/gateway/cache.
    """
    try:
        value = consolidate_form_spec(model, json.loads(grounding.read_text(encoding="utf-8")),
                                      resolve_cache_dir(cache_dir))
    except MissingCredentialsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1)
    print(json.dumps(value))


if __name__ == "__main__":
    app()