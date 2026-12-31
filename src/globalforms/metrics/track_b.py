"""Pilot scenario completion metrics."""

from datetime import date
from math import isfinite

from ..spec import bounds
from .alignment import align, normalize


COMPLETION_STATUSES = ("missing", "conflicting", "invalid")


def valid_entry(entry, kind=None):
    """Check the entry shape. A choice field of the given kind may also select a list of options."""
    if not isinstance(entry, dict) or len(entry) != 1:
        return False
    if "status" in entry:
        return entry["status"] in COMPLETION_STATUSES
    if "value" not in entry:
        return False
    value = entry["value"]
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        # An empty selection is an absent answer, like a blank string.
        return kind == "choice" and bool(value) and all(
            isinstance(item, str) and item.strip() for item in value)
    if type(value) is float:
        return isfinite(value)
    return type(value) in (int, bool)


def selection(value):
    """Distinct selected options: one string or a list. Repeating an option adds nothing."""
    return frozenset(value) if isinstance(value, list) else frozenset([value])


def same_answer(pred, ref, field, *, multi_select=False):
    if not valid_entry(pred, field["type"] if multi_select else None) or pred.keys() != ref.keys():
        return False
    if "status" in ref:
        return pred["status"] == ref["status"]
    a, b = pred["value"], ref["value"]
    if field["type"] == "date":
        try:
            return date.fromisoformat(a) == date.fromisoformat(b)
        except (TypeError, ValueError):
            return False
    if field["options"]:
        if multi_select and isinstance(a, (str, list)) and isinstance(b, (str, list)):
            return selection(a) == selection(b)
        return a == b
    return normalize(a) == normalize(b)


def track_b(output, expected, ref, recovered=None):
    """Grade one case. Omit recovered for oracle mode; otherwise align by grounding."""
    bound = {k: k for k in ref["fields"]} if recovered is None else align(recovered, ref)[1]
    # The reviewed reference determines the answer contract even in recovered mode.
    multi_select = ref.get("schemaVersion") == "pilot-3"
    submitted = {bound[k]: v for k, v in output.items() if k in bound}
    unmatched_ids = [key for key in output if key not in bound]
    unmatched = len(unmatched_ids)
    omissions = expected.keys() - submitted.keys()
    inactive = set(ref["fields"]) - expected.keys()
    # Only an absent key can stand in for the reference's missing status.
    accepted_omissions = {k for k, answer in expected.items()
                          if k not in submitted and answer == {"status": "missing"}}
    correct = accepted_omissions | {
        k for k, answer in expected.items()
        if same_answer(submitted.get(k), answer, ref["fields"][k], multi_select=multi_select)
    }
    covered = sum(valid_entry(submitted.get(k), ref["fields"][k]["type"] if multi_select else None)
                  for k in expected)
    inactive_written = len(inactive & submitted.keys())
    extra_entries = inactive_written + unmatched
    success = len(correct) == len(expected) and extra_entries == 0
    return dict(value=(len(correct), len(expected) + extra_entries),
                coverage=(covered, len(expected)),
                inactive=(inactive_written, len(inactive)),
                activity=(covered + len(accepted_omissions) + len(inactive) - inactive_written,
                          len(ref["fields"])),
                complete=(int(success), 1), unmatched=unmatched,
                unmatched_ids=unmatched_ids, omitted_expected=len(omissions),
                omitted_supplied=sum("value" in expected[key] for key in omissions))


def quantity_violations(output, ref, recovered=None):
    """Return reference field IDs whose supplied selection falls outside the cardinality bounds.

    Reported separately from track_b. Absent answers and status reports are not counted here;
    whether an answer was required is a completeness question.
    """
    bound = {k: k for k in ref["fields"]} if recovered is None else align(recovered, ref)[1]
    violations = []
    for key, entry in output.items():
        field = ref["fields"].get(bound.get(key))
        if field is None or field["type"] != "choice" or not valid_entry(entry, "choice"):
            continue
        if "value" not in entry or not isinstance(entry["value"], (str, list)):
            continue
        low, high = bounds(field.get("cardinality"))
        count = len(selection(entry["value"]))
        if (low is not None and count < low) or (high is not None and count > high):
            violations.append(bound[key])
    return sorted(violations)


def paired_pass(outputs, references, targets):
    """Check exact recorded outputs on the specified fields in each paired scenario."""
    return all(all(output.get(k) == reference.get(k) for k in targets)
               for output, reference in zip(outputs, references, strict=True))
