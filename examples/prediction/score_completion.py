"""Score a saved Track B completion against a scenario key."""
import argparse
import json
from pathlib import Path

from globalforms import FormSpec
from globalforms.metrics import track_b


def score(submission, expected, reference, recovered=None):
    def spec(path):
        return FormSpec.model_validate_json(path.read_bytes()).model_dump(exclude_unset=True)

    return track_b(json.loads(submission.read_bytes()), json.loads(expected.read_bytes()),
                   spec(reference), spec(recovered) if recovered else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("submission", type=Path)
    parser.add_argument("expected", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--recovered", type=Path, help="Spec whose IDs the participant used")
    args = parser.parse_args()
    print(json.dumps(score(**vars(args)), indent=2))
