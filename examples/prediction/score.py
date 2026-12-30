"""Score a saved Track A prediction against one fixture manifest."""
import argparse
import json
from pathlib import Path

from globalforms import FormSpec
from globalforms.metrics import f1, track_a


def read_spec(path):
    return FormSpec.model_validate_json(path.read_bytes()).model_dump(exclude_unset=True)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("prediction", type=Path)
parser.add_argument("manifest", type=Path)
args = parser.parse_args()
manifest = json.loads(args.manifest.read_bytes())
ranked, diagnostics = track_a(
    read_spec(args.prediction),
    read_spec(args.manifest.parent / manifest["reference"]),
    default_role=manifest.get("default_role"),
)
for group, metrics in (("Ranked", ranked), ("Diagnostic", diagnostics)):
    print(group)
    for name, counts in metrics.items():
        score = f1(counts)
        display = "N/A" if score is None else f"{score:.1%}"
        tp, fp, fn = counts
        print(f"  {name:<18} {display:>6}   TP {tp}   FP {fp}   FN {fn}")
