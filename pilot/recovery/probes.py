"""Reproduce synthetic discussion cases with the installed toolkit."""

import json

from globalforms.metrics import SCORER_VERSION, track_b
from globalforms.spec import PredictFormSpec


def example(kind):
    options = {"A": "a", "B": "b"} if kind == "choice" else {}
    ids = list(options.values()) or ["a"]
    field = {
        "type": kind,
        "label": "Answer",
        "section": None,
        "regions": ids,
        "options": options,
        "evidenceIds": ["prompt"],
    }
    if options:
        field["cardinality"] = [1, 2]
    validations = (
        [
            {
                "kind": "date_format",
                "fields": ["x"],
                "format": "DD/MM/YYYY",
                "evidenceIds": ["prompt"],
            }
        ]
        if kind == "date"
        else []
    )
    return PredictFormSpec(
        schemaVersion="pilot-2",
        fields={"x": field},
        sections={},
        rules=[],
        evidence={"prompt": {"page": 1, "bbox": [5, 5, 50, 12]}},
        regions={
            k: {"page": 1, "bbox": [5 + i * 80, 25, 60, 12]} for i, k in enumerate(ids)
        },
        validations=validations,
    )


def run():
    results = {}
    for name, kind, answer, gold in [
        ("single", "choice", "A", "A"),
        ("wrong", "choice", "B", "A"),
        ("multiple", "choice", ["A", "B"], ["A", "B"]),
        ("packed", "choice", "A,B", "A,B"),
        ("printed", "date", "31/12/2026", "2026-12-31"),
        ("iso", "date", "2026-12-31", "2026-12-31"),
        ("other_day", "date", "2026-12-30", "2026-12-31"),
        ("unknown", "text", None, None),
        ("known", "text", None, "Alex"),
    ]:
        model = example(kind)
        ref = model.model_dump(exclude_unset=True)
        recovered = model.model_dump(exclude_unset=True)
        recovered["fields"]["y"] = recovered["fields"].pop("x")
        for rule in recovered["validations"]:
            rule["fields"] = ["y"]
        PredictFormSpec.model_validate(recovered)
        expected = {"x": {"status": "missing"} if gold is None else {"value": gold}}
        result = {}
        for mode, key, spec in [("oracle", "x", None), ("recovered", "y", recovered)]:
            output = {} if answer is None else {key: {"value": answer}}
            grade = track_b(output, expected, ref, spec)
            result[mode] = {k: grade[k] for k in ("value", "coverage", "complete")}
        if kind == "date":
            result["printed_format_pass"] = not model.failed_validations("x", answer)
        if name == "single":
            split = example("choice").model_dump()
            field = split["fields"].pop("x")
            split["fields"] = {
                r: dict(field, regions=[r], options={v: r}, cardinality=[0, 1])
                for v, r in field["options"].items()
            }
            PredictFormSpec.model_validate(split)
            result["split"] = track_b({"a": {"value": "A"}}, expected, ref, split)[
                "value"
            ]
        results[name] = result
    return {"scorer": SCORER_VERSION, "cases": results}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
