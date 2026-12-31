"""Serve the local annotation app and validate candidates against the pilot model."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from pydantic import ValidationError

from globalforms.fixtures import load_review
from globalforms.spec import FormSpec

APP = Path(__file__).resolve().parent
FIXTURE = APP.parents[1] / "fixtures" / "incident" / "review.json"
MAX_IMPORT_BYTES = 1_000_000


def handler_for(bundle):
    width, height = bundle.page_size

    class AnnotationHandler(SimpleHTTPRequestHandler):
        def send_json(self, status, payload):
            self.send_bytes(status, "application/json", json.dumps(payload).encode())

        def send_bytes(self, status, media_type, data):
            self.send_response(status)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/api/incident":
                self.send_json(200, {
                    "page": {"number": bundle.page, "width": width, "height": height},
                    "spec": bundle.reference.model_dump(mode="json", exclude_unset=True),
                })
            elif self.path == "/incident-page.png":
                self.send_bytes(200, "image/png", bundle.image.read_bytes())
            else:
                super().do_GET()

        def do_POST(self):
            if self.path != "/api/validate":
                self.send_error(404)
                return
            length = self.headers.get("Content-Length", "")
            if not length.isascii() or not length.isdecimal() or len(length) > 7:
                self.send_json(400, {"error": "A JSON request body is required."})
                return
            size = int(length)
            if size > MAX_IMPORT_BYTES:
                self.send_json(413, {"error": "Select a FormSpec JSON file under 1 MB."})
                return
            try:
                spec = FormSpec.model_validate_json(self.rfile.read(size))
                if spec.schemaVersion != bundle.reference.schemaVersion:
                    raise ValueError(f"Expected schema version {bundle.reference.schemaVersion}.")
                for layer, anchors in (("regions", spec.regions), ("evidence", spec.evidence)):
                    for key, anchor in anchors.items():
                        x, y, w, h = anchor.bbox
                        if anchor.page != bundle.page or x + w > width + 1e-8 or y + h > height + 1e-8:
                            raise ValueError(f"{layer}.{key} falls outside the incident source page.")
            except ValidationError as error:
                issue = error.errors(include_url=False, include_input=False)[0]
                location = ".".join(map(str, issue["loc"]))
                self.send_json(422, {"error": f"{location}: {issue['msg']}" if location else issue["msg"]})
            except ValueError as error:
                self.send_json(422, {"error": str(error)})
            else:
                self.send_json(200, spec.model_dump(mode="json", exclude_unset=True))

    return partial(AnnotationHandler, directory=APP / "dist")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not (APP / "dist" / "index.html").is_file():
        parser.exit(1, "Build the app first with npm run build in apps/annotation.\n")
    bundle = load_review(FIXTURE)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(bundle)) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
