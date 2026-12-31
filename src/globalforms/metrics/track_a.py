"""Pilot specification recovery metrics."""

from collections import Counter

from ..spec import LEGACY_VERSIONS, bounds
from ..validations import DateValidation, wire_validation
from .alignment import align, hit, matching, normalize


def counts(tp, predicted, reference):
    return tp, predicted - tp, reference - tp


def f1(triple):
    tp, fp, fn = triple
    return 2*tp / (2*tp+fp+fn) if tp or fp or fn else None


def inherited_role(spec, field, default_role):
    role = field.get("role")
    section = field.get("section")
    while not role and section is not None:
        node = spec["sections"][section]
        role = node.get("role")
        section = node.get("parent")
    return normalize(role or default_role or "")


def memberships(pred, ref, fields, identity=lambda p, r: True):
    shared = Counter((pred[p], ref[r]) for p, r in fields.items() if p in pred and r in ref)
    aligned = matching(set(pred.values()), set(ref.values()),
                       lambda p, r: shared[p, r] if identity(p, r) else 0)
    return counts(sum(shared[p, r] for p, r in aligned.items()), len(pred), len(ref))


def direct_sections(spec):
    return {k: f["section"] for k, f in spec["fields"].items() if f.get("section")}


def in_section(spec, field, targets):
    section = field.get("section")
    while section is not None:
        if section in targets:
            return True
        section = spec["sections"][section].get("parent")
    return False


def stated_bounds(field):
    """(min, max) with bounds that add nothing removed: a zero minimum or a maximum equal to the option count."""
    low, high = bounds(field.get("cardinality"))
    if low == 0:
        low = None
    if high is not None and field.get("options") and high == len(field["options"]):
        high = None
    return low, high


def same_cardinality(pred_field, ref_field):
    a, b = pred_field.get("cardinality"), ref_field["cardinality"]
    if isinstance(a, list) and isinstance(b, list):
        return a == b  # Legacy pairs keep their published exact comparison.
    return stated_bounds(pred_field) == stated_bounds(ref_field)


def cardinality_bounds(pred, ref):
    """Diagnostic TP/FP/FN for each stated lower and upper bound after field alignment.

    From pilot-3 an omitted cardinality is reviewed absence, so an invented bound is a false
    positive. In earlier references only fields that record cardinality are evaluated.
    Kept outside track_a so published pilot-2 outputs are unchanged.
    """
    pred, ref = without_attachments(pred), without_attachments(ref)
    _, fields = align(pred, ref)
    reviewed_absence = ref["schemaVersion"] not in LEGACY_VERSIONS
    reviewed = {k for k, f in ref["fields"].items() if reviewed_absence or "cardinality" in f}
    result = {}
    for index, name in enumerate(("cardinality min", "cardinality max")):
        claims = []
        for spec, ids in ((pred, fields), (ref, {k: k for k in ref["fields"]})):
            found = Counter()
            for key, field in spec["fields"].items():
                target = ids.get(key)
                if (target is None and not reviewed_absence) or (target is not None and target not in reviewed):
                    continue  # An unmatched prediction counts only against a reviewed absence.
                value = stated_bounds(field)[index]
                if value is not None:
                    found[target or ("unmatched", key), value] += 1
            claims.append(found)
        predicted, expected = claims
        result[name] = counts(sum((predicted & expected).values()), sum(predicted.values()),
                              sum(expected.values()))
    return result


def choice_condition(rule, answer):
    if rule["op"] not in {"eq", "ne"}:
        raise ValueError("Only choice equality and inequality are supported")
    if answer is None:
        return None
    return (answer == rule["option"]) == (rule["op"] == "eq")


# TODO: Define which compound rule encodings are equivalent to separate effect records.
# Test that a combined Yes -> details (applicable, required) and its two atomic records
# receive identical per-effect counts once compound syntax is supported.
# Today applicability is ranked and requiredness is diagnostic. Label both in rule plots:
# reversing only applicability gives 0% applicability F1 and 100% requiredness F1.
def rule_edges(spec, ref, alignment, effect="applicable"):
    # One edge per target, with the full truth table. Unmatched edges remain errors.
    result = Counter()
    for rule in spec["rules"]:
        # The if/then rules of pilot-3 are not scored yet.
        if "if" in rule or rule.get("effect", "applicable") != effect:
            continue
        source = rule["controller"]
        controller = alignment.get(source, ("unmatched", source))
        options = ref["fields"].get(controller, spec["fields"][source])["options"]
        state = (None,) + tuple(sorted(options))
        outputs = tuple(choice_condition(rule, v) for v in state)
        targets = set(rule.get("fields", ()))
        targets.update(k for k, f in spec["fields"].items()
                       if in_section(spec, f, rule.get("sections", ())))
        for target in targets:
            result[controller, alignment.get(target, ("unmatched", target)), outputs] += 1
    return result


def without_attachments(spec):
    """Drop document requests and their rule targets. Ranked Track A matches fields by answer box."""
    attachments = {k for k, f in spec["fields"].items() if f["type"] == "attachment"}
    if not attachments:
        return spec
    rules = []
    for rule in spec["rules"]:
        targets = [k for k in rule.get("fields", ()) if k not in attachments]
        if targets or rule.get("sections"):
            rules.append({**rule, "fields": targets})
    fields = {k: f for k, f in spec["fields"].items() if k not in attachments}
    return {**spec, "fields": fields, "rules": rules}


def attachment_rules(spec):
    """Keep only the rule targets that are document requests, listed or reached through a section."""
    rules = []
    for rule in spec["rules"]:
        targets = {k for k in rule.get("fields", ()) if spec["fields"][k]["type"] == "attachment"}
        targets.update(k for k, f in spec["fields"].items()
                       if f["type"] == "attachment" and in_section(spec, f, rule.get("sections", ())))
        if targets:
            rules.append({**rule, "fields": sorted(targets), "sections": []})
    return {**spec, "rules": rules}


def attachment_requests(pred, ref, *, default_role=None):
    """Diagnostic TP/FP/FN for document requests, which have no answer box.

    Requests are matched one to one when their printed-request evidence overlaps. A pair counts
    only if every largest one-to-one matching uses it. The other candidates are reported as
    ambiguous and earn nothing. Document types never break a tie, because they are scored.
    Kept outside track_a until the fixtures and this alignment are reviewed.
    """
    pa = {k: f for k, f in pred["fields"].items() if f["type"] == "attachment"}
    ra = {k: f for k, f in ref["fields"].items() if f["type"] == "attachment"}
    candidates = {(p, r) for p in pa for r in ra
                  if any(hit(pred["evidence"][a], ref["evidence"][b])
                         for a in pa[p]["evidenceIds"] for b in ra[r]["evidenceIds"])}

    def largest(excluded=None):
        return len(matching(pa, ra, lambda p, r: int((p, r) in candidates and (p, r) != excluded)))

    size = largest()
    pairs = dict(edge for edge in candidates if largest(edge) < size)
    ambiguous = sorted({r for _, r in candidates} - set(pairs.values()))

    def types(field):
        return {normalize(option) for option in field["options"]}

    def stated(field):
        low, high = bounds(field.get("cardinality"))
        return (None if low == 0 else low), high

    checks = {p: {"document types": types(pa[p]) == types(ra[r]),
                  "label": normalize(pa[p]["label"]) == normalize(ra[r]["label"]),
                  "role": inherited_role(pred, pa[p], default_role) == inherited_role(ref, ra[r], default_role),
                  "cardinality": stated(pa[p]) == stated(ra[r])}
              for p, r in pairs.items()}
    result = {"requests": counts(sum(all(c.values()) for c in checks.values()), len(pa), len(ra))}
    for key in ("label", "role"):
        result[key] = counts(sum(c[key] for c in checks.values()), len(pa), len(ra))
    result["document types"] = counts(sum(len(types(pa[p]) & types(ra[r])) for p, r in pairs.items()),
                                      sum(len(types(f)) for f in pa.values()),
                                      sum(len(types(f)) for f in ra.values()))
    for index, name in enumerate(("cardinality min", "cardinality max")):
        predicted = Counter((pairs.get(k, ("unmatched", k)), stated(f)[index])
                            for k, f in pa.items() if stated(f)[index] is not None)
        expected = Counter((k, stated(f)[index]) for k, f in ra.items() if stated(f)[index] is not None)
        result[name] = counts(sum((predicted & expected).values()), sum(predicted.values()),
                              sum(expected.values()))
    _, fields = align(pred, ref)
    ids = {**fields, **pairs}
    for name, effect in (("applicability", "applicable"), ("requiredness", "required")):
        p_edges = rule_edges(attachment_rules(pred), ref, ids, effect)
        r_edges = rule_edges(attachment_rules(ref), ref, {k: k for k in ref["fields"]}, effect)
        result[name] = counts(sum((p_edges & r_edges).values()), sum(p_edges.values()),
                              sum(r_edges.values()))
    result["coverage"] = (len(pairs), len(ra))
    result["ambiguous"] = ambiguous
    return result


def track_a(pred, ref, *, default_role=None):
    """Return ranked and diagnostic TP/FP/FN counts for the two specs.

    Both specs use the field role, then the nearest ancestor section role, then
    the evaluator's optional default_role.
    """
    pred, ref = without_attachments(pred), without_attachments(ref)
    regions, fields = align(pred, ref)
    pf, rf = pred["fields"], ref["fields"]

    def checks(p, r):
        a, b = pf[p], rf[r]
        return {
            "type": a["type"] == b["type"],
            "label": normalize(a["label"]) == normalize(b["label"]),
            "option ownership": {k: regions.get(v) for k, v in a["options"].items()} == b["options"],
            "cardinality": "cardinality" not in b or same_cardinality(a, b),
        }

    checks_by_field = [checks(p, r) for p, r in fields.items()]
    p_rules = rule_edges(pred, ref, fields)
    r_rules = rule_edges(ref, ref, {r: r for r in rf})
    components = {
        "geometry": counts(len(regions), len(pred["regions"]), len(ref["regions"])),
        "fields": counts(sum(all(c.values()) for c in checks_by_field), len(pf), len(rf)),
        "sections": memberships(direct_sections(pred), direct_sections(ref), fields),
        "roles": memberships({k: inherited_role(pred, f, default_role) for k,f in pf.items()},
                             {k: inherited_role(ref, f, default_role) for k,f in rf.items()}, fields,
                             lambda p, r: p == r),
        "rules": counts(sum((p_rules & r_rules).values()), sum(p_rules.values()), sum(r_rules.values())),
    }
    local = {key: counts(sum(c[key] for c in checks_by_field), len(pf), len(rf))
             for key in ("type", "label", "option ownership", "cardinality")}

    def constraints(spec, ids):
        result = Counter()
        for record in spec["validations"]:
            rule = wire_validation.validate_python(record)
            if isinstance(rule, DateValidation):
                # Archived records applied to the entire target tuple.
                target = tuple(sorted(ids.get(k, f"unmatched:{k}") for k in rule.fields))
                result[target, rule.kind] += 1
                continue
            for field in set(rule.fields):
                target = ids.get(field, ("unmatched", field))
                for claim in rule.claims():
                    result[target, claim] = 1
        return result

    pv = constraints(pred, fields)
    rv = constraints(ref, {k: k for k in rf})
    local["validation"] = counts(sum((pv & rv).values()), sum(pv.values()), sum(rv.values()))
    pr = rule_edges(pred, ref, fields, "required")
    rr = rule_edges(ref, ref, {k: k for k in rf}, "required")
    local["requiredness"] = counts(sum((pr & rr).values()), sum(pr.values()), sum(rr.values()))
    return components, local


def pool_a(results):
    pooled = {}
    for result in results:
        for component, counts in result.items():
            previous = pooled.get(component, (0, 0, 0))
            pooled[component] = tuple(a + b for a, b in zip(previous, counts, strict=True))
    return pooled
