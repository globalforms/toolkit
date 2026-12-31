import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from pydantic import ValidationError

from globalforms import FormSpec, PredictFormSpec
from globalforms.completions import answer_marks
from globalforms.fixtures import load_review
from globalforms.metrics import cardinality_bounds, quantity_violations, track_a, track_b
from globalforms.spec import bounds

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CARDINALITY = FIXTURES / "cardinality"
INCIDENT = FIXTURES / "incident"


def load(path):
    return json.loads(path.read_text())


def with_cardinality(spec, field, cardinality, version=None):
    result = deepcopy(spec)
    if version:
        result["schemaVersion"] = version
    if cardinality is None:
        result["fields"][field].pop("cardinality", None)
    else:
        result["fields"][field]["cardinality"] = cardinality
    return result


class CardinalityContractTests(TestCase):
    def setUp(self):
        self.ref = load(CARDINALITY / "reference.json")

    def test_named_bounds_round_trip(self):
        self.assertEqual(FormSpec.model_validate(self.ref).model_dump(exclude_unset=True), self.ref)
        for cardinality in ({"min": 2}, {"max": 1}, {"min": 0, "max": 3}, {"min": 3, "max": 3}):
            spec = with_cardinality(self.ref, "methods", cardinality)
            self.assertEqual(FormSpec.model_validate(spec).model_dump(exclude_unset=True), spec)

    def test_rejects_invalid_bounds(self):
        for cardinality in ({}, {"min": None}, {"max": None}, {"min": True}, {"min": 1.0}, {"min": 1.5},
                            {"min": -1}, {"min": 2, "max": 1}, {"min": 1, "exact": 1}, {"max": 4}, {"min": 4}):
            with self.subTest(cardinality=cardinality), self.assertRaises(ValidationError):
                FormSpec.model_validate(with_cardinality(self.ref, "methods", cardinality))

    def test_versions_select_one_encoding(self):
        with self.assertRaisesRegex(ValidationError, "named cardinality bounds"):
            FormSpec.model_validate(with_cardinality(self.ref, "methods", [2, 2]))
        positional = load(CARDINALITY / "predictions/positional.json")
        FormSpec.model_validate(positional)
        with self.assertRaisesRegex(ValidationError, "requires pilot-3"):
            FormSpec.model_validate(with_cardinality(positional, "methods", {"min": 2}))
        named_null, legacy_null = deepcopy(self.ref), deepcopy(positional)
        named_null["fields"]["methods"]["cardinality"] = legacy_null["fields"]["methods"]["cardinality"] = None
        with self.assertRaisesRegex(ValidationError, "instead of setting it to null"):
            FormSpec.model_validate(named_null)
        FormSpec.model_validate(legacy_null)  # pilot-2 has always accepted an explicit null.

    def test_producer_contract_stays_pilot_2(self):
        positional = load(CARDINALITY / "predictions/positional.json")
        PredictFormSpec.model_validate(positional)
        with self.assertRaises(ValidationError):
            PredictFormSpec.model_validate(with_cardinality(positional, "methods", {"min": 2}))
        with self.assertRaises(ValidationError):
            PredictFormSpec.model_validate(self.ref)
        schema = PredictFormSpec.model_json_schema()
        self.assertNotIn("Cardinality", schema["$defs"])
        self.assertEqual(schema["$defs"]["ChoiceField"]["properties"]["cardinality"]["anyOf"][0]["type"], "array")

    def test_legacy_pairs_read_as_bounds(self):
        self.assertEqual(bounds([1, 1]), (1, 1))
        self.assertEqual(bounds({"min": 2}), (2, None))
        self.assertEqual(bounds(None), (None, None))


class TrackACardinalityTests(TestCase):
    def setUp(self):
        self.ref = load(CARDINALITY / "reference.json")

    def score(self, name):
        pred = load(CARDINALITY / f"predictions/{name}.json")
        ranked, diagnostics = track_a(pred, self.ref)
        return ranked["fields"], diagnostics["cardinality"], cardinality_bounds(pred, self.ref)

    def test_positional_and_named_encodings_agree(self):
        # [1, 3] on three options states no maximum, like the omitted max in the reference.
        self.assertEqual(self.score("positional"), (
            (4, 0, 0), (4, 0, 0), {"cardinality min": (3, 0, 0), "cardinality max": (2, 0, 0)}))
        self.assertEqual(track_a(self.ref, self.ref), track_a(load(CARDINALITY / "predictions/positional.json"),
                                                              self.ref))

    def test_invented_maximum(self):
        self.assertEqual(self.score("invented-maximum"), (
            (3, 1, 1), (3, 1, 1), {"cardinality min": (3, 0, 0), "cardinality max": (2, 1, 0)}))

    def test_omitted_minimum(self):
        self.assertEqual(self.score("omitted-minimum"), (
            (3, 1, 1), (3, 1, 1), {"cardinality min": (2, 0, 1), "cardinality max": (2, 0, 0)}))

    def test_tick_one_read_as_at_most_one(self):
        # Ambiguous: Track A separates the readings, Track B cannot, because a supplied answer
        # always holds at least one option.
        self.assertEqual(self.score("tick-one-as-maximum"), (
            (3, 1, 1), (3, 1, 1), {"cardinality min": (2, 0, 1), "cardinality max": (2, 0, 0)}))
        pred = load(CARDINALITY / "predictions/tick-one-as-maximum.json")
        expected = load(CARDINALITY / "expected/robin.json")
        for name in ("reordered", "duplicate", "three-selections"):
            submitted = load(CARDINALITY / f"submissions/{name}.json")
            self.assertEqual(quantity_violations(submitted, pred), quantity_violations(submitted, self.ref))
            self.assertEqual(track_b(submitted, expected, self.ref, pred), track_b(submitted, expected, self.ref))

    def test_unannotated_legacy_reference_is_not_reviewed_absence(self):
        ref = with_cardinality(load(CARDINALITY / "predictions/positional.json"), "updates", None)
        pred = with_cardinality(self.ref, "updates", {"max": 1})
        self.assertEqual(cardinality_bounds(pred, ref)["cardinality max"], (2, 0, 0))
        self.assertEqual(cardinality_bounds(pred, self.ref)["cardinality max"], (2, 1, 0))


class TrackBCardinalityTests(TestCase):
    def setUp(self):
        self.ref = load(CARDINALITY / "reference.json")
        self.expected = load(CARDINALITY / "expected/robin.json")

    def score(self, name, ref=None):
        submitted = load(CARDINALITY / f"submissions/{name}.json")
        ref = ref or self.ref
        result = track_b(submitted, self.expected, ref)
        return result["value"], result["coverage"], result["complete"], quantity_violations(submitted, ref)

    def test_submissions(self):
        cases = {
            "reordered": ((4, 4), (4, 4), (1, 1), []),
            "duplicate": ((3, 4), (4, 4), (0, 1), ["methods"]),
            "one-selection": ((3, 4), (4, 4), (0, 1), ["methods"]),
            "three-selections": ((3, 4), (4, 4), (0, 1), ["methods"]),
            "empty-selection": ((3, 4), (3, 4), (0, 1), []),
        }
        positional = load(CARDINALITY / "predictions/positional.json")
        for name, expected in cases.items():
            with self.subTest(name):
                self.assertEqual(self.score(name), expected)
                self.assertEqual(self.score(name, positional)[0], (2, 4))

    def test_reference_version_controls_list_answers(self):
        legacy = load(CARDINALITY / "predictions/positional.json")
        answer = {"methods": {"value": ["Phone", "Email"]}}
        for recovered in (None, self.ref):
            result = track_b(answer, answer, legacy, recovered)
            self.assertEqual((result["value"], result["coverage"]), ((0, 1), (0, 1)))
        result = track_b(answer, answer, self.ref, legacy)
        self.assertEqual((result["value"], result["coverage"]), ((1, 1), (1, 1)))

    def test_quantity_skips_absent_answers_and_maps_recovered_ids(self):
        self.assertEqual(quantity_violations({"methods": {"status": "missing"}}, self.ref), [])
        self.assertEqual(quantity_violations({"name": {"value": "Robin Lee"}}, self.ref), [])
        recovered = deepcopy(self.ref)
        recovered["fields"]["contact_by"] = recovered["fields"].pop("methods")
        self.assertEqual(quantity_violations({"contact_by": {"value": ["Phone"]}}, self.ref, recovered),
                         ["methods"])

    def test_lists_only_answer_choice_fields(self):
        expected = {"name": {"value": "Robin Lee"}}
        result = track_b({"name": {"value": ["Robin Lee"]}}, expected, self.ref)
        self.assertEqual((result["value"], result["coverage"]), ((0, 1), (0, 1)))

    def test_single_string_equals_one_item_list(self):
        expected = {"methods": {"value": "Phone"}}
        result = track_b({"methods": {"value": ["Phone"]}}, expected, self.ref)
        self.assertEqual(result["value"], (1, 1))

    def test_each_selection_is_drawn(self):
        marks, unplaced = answer_marks(FormSpec.model_validate(self.ref),
                                       load(CARDINALITY / "submissions/duplicate.json"))
        methods = [mark.region_id for mark in marks if mark.field_id == "methods"]
        self.assertEqual((methods, unplaced), (["methods_phone"], {}))
        marks, unplaced = answer_marks(FormSpec.model_validate(self.ref), {"methods": {"value": ["Fax"]}})
        self.assertEqual((marks, list(unplaced)), ([], ["methods"]))


class ReviewBundleTests(TestCase):
    def test_bundle_loads_and_scores(self):
        bundle = load_review(CARDINALITY / "review.json")
        gold = bundle.reference.model_dump(exclude_unset=True)
        self.assertEqual(gold, load(CARDINALITY / "reference.json"))
        self.assertEqual([track_a(case.spec.model_dump(exclude_unset=True), gold)[0]["fields"]
                          for case in bundle.track_a], [(4, 0, 0), (3, 1, 1), (3, 1, 1), (3, 1, 1)])
        self.assertEqual([track_b(case.submitted, case.expected, gold)["value"] for case in bundle.track_b],
                         [(4, 4), (3, 4), (3, 4)])

    def test_choice_fields_keep_their_printed_name(self):
        incident = load_review(INCIDENT / "review.json").reference
        self.assertTrue(repr(incident.fields["incident"]).startswith("ChoiceField("))


class LegacyIncidentTests(TestCase):
    """Named bounds leave both tracks unchanged. The pilot-3 rules are not scored yet, so they are left out."""

    def test_named_incident_scores_match_pilot_2(self):
        ref = load(INCIDENT / "reference.json")
        named = with_cardinality(ref, "incident", {"min": 1, "max": 1}, "pilot-3")
        named["rules"] = []
        ref = {**ref, "rules": []}
        FormSpec.model_validate(named)
        for path in sorted((INCIDENT / "predictions").glob("*.json")):
            with self.subTest(path.stem):
                pred = load(path)
                pred["rules"] = []
                self.assertEqual(track_a(pred, named), track_a(pred, ref))
        expected = load(INCIDENT / "expected/incident-yes.json")
        for path in sorted((INCIDENT / "submissions").glob("*.json")):
            with self.subTest(path.stem):
                submitted = load(path)
                self.assertEqual(track_b(submitted, expected, named), track_b(submitted, expected, ref))
                self.assertEqual(quantity_violations(submitted, named), [])
