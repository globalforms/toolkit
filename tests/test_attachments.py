import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from pydantic import ValidationError

from globalforms import FormSpec, PredictFormSpec
from globalforms.completions import answer_marks
from globalforms.fixtures import load_review
from globalforms.metrics import attachment_requests, cardinality_bounds, track_a
from globalforms.overlays import page_marks

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
ATTACHMENTS = FIXTURES / "attachments"
CARDINALITY = FIXTURES / "cardinality"


def load(path):
    return json.loads(path.read_text())


def edited(spec, field, **changes):
    result = deepcopy(spec)
    result["fields"][field].update(changes)
    return result


class AttachmentContractTests(TestCase):
    def setUp(self):
        self.ref = load(ATTACHMENTS / "reference.json")

    def test_reference_round_trips(self):
        spec = FormSpec.model_validate(self.ref)
        self.assertEqual(spec.model_dump(exclude_unset=True), self.ref)
        self.assertEqual(spec.fields["photos"].type, "attachment")

    def test_counts_documents_not_types(self):
        # One permitted type, two documents: a choice would reject a minimum above its option count.
        for cardinality in ({"min": 2}, {"max": 5}, {"min": 2, "max": 3}):
            with self.subTest(cardinality=cardinality):
                FormSpec.model_validate(edited(self.ref, "photos", cardinality=cardinality))

    def test_rejects_invalid_requests(self):
        cases = {
            "no document type": {"options": []},
            "blank document type": {"options": ["Passport", " "]},
            "repeated document type": {"options": ["Passport", "passport "]},
            "answer box": {"regions": ["name_box"]},
            "no printed request": {"evidenceIds": []},
            "unknown evidence": {"evidenceIds": ["nowhere"]},
            "empty bounds": {"cardinality": {}},
            "negative bound": {"cardinality": {"min": -1}},
            "inverted bounds": {"cardinality": {"min": 3, "max": 2}},
            "positional pair": {"cardinality": [2, 2]},
            "explicit null": {"cardinality": None},
            "choice options": {"options": {"Passport": "name_box"}},
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(ValidationError):
                FormSpec.model_validate(edited(self.ref, "photos", **change))

    def test_requires_pilot_3(self):
        legacy = deepcopy(self.ref)
        legacy["schemaVersion"] = "pilot-2"
        legacy["fields"]["account_type"]["cardinality"] = [1, 1]
        with self.assertRaisesRegex(ValidationError, "Attachment field at 'photo_id' requires pilot-3"):
            FormSpec.model_validate(legacy)

    def test_rules_may_target_but_not_be_controlled_by_requests(self):
        controlled = deepcopy(self.ref)
        controlled["rules"][0].update(controller="photos", option="Passport-size photo")
        with self.assertRaisesRegex(ValidationError, "Unknown controller"):
            FormSpec.model_validate(controlled)
        validated = deepcopy(self.ref)
        validated["validations"] = [{"kind": "length", "fields": ["photos"], "max": 3, "evidenceIds": ["photos_line"]}]
        with self.assertRaisesRegex(ValidationError, "Expected an entry field at 'photos'"):
            FormSpec.model_validate(validated)

    def test_producer_contract_is_unchanged(self):
        with self.assertRaises(ValidationError):
            PredictFormSpec.model_validate(self.ref)
        self.assertNotIn("AttachmentField", PredictFormSpec.model_json_schema()["$defs"])


class TrackAAttachmentTests(TestCase):
    """Expected document-request counts for each synthetic prediction."""

    EXPECTED = {
        "matches": dict(requests=(4, 0, 0), types=(6, 0, 0), low=(1, 0, 0), high=(0, 0, 0),
                        required=(2, 0, 0), coverage=(4, 4), ambiguous=[]),
        "merged-requests": dict(requests=(2, 1, 2), types=(2, 4, 4), low=(0, 0, 1), high=(0, 0, 0),
                                required=(2, 0, 0), coverage=(2, 4), ambiguous=["photo_id", "photos"]),
        "missing-alternative": dict(requests=(3, 1, 1), types=(5, 0, 1), low=(1, 0, 0), high=(0, 0, 0),
                                    required=(2, 0, 0), coverage=(4, 4), ambiguous=[]),
        "exactly-two-photos": dict(requests=(3, 1, 1), types=(6, 0, 0), low=(1, 0, 0), high=(0, 1, 0),
                                   required=(2, 0, 0), coverage=(4, 4), ambiguous=[]),
        "shared-sentence": dict(requests=(2, 2, 2), types=(4, 2, 2), low=(1, 0, 0), high=(0, 0, 0),
                                required=(0, 2, 2), coverage=(2, 4),
                                ambiguous=["cancelled_cheque", "deposit_slip"]),
        "swapped-branches": dict(requests=(4, 0, 0), types=(6, 0, 0), low=(1, 0, 0), high=(0, 0, 0),
                                 required=(0, 2, 2), coverage=(4, 4), ambiguous=[]),
    }

    def setUp(self):
        self.ref = load(ATTACHMENTS / "reference.json")

    def test_predictions(self):
        for name, expected in self.EXPECTED.items():
            with self.subTest(name):
                result = attachment_requests(load(ATTACHMENTS / f"predictions/{name}.json"), self.ref)
                self.assertEqual(result["requests"], expected["requests"])
                self.assertEqual(result["document types"], expected["types"])
                self.assertEqual(result["cardinality min"], expected["low"])
                self.assertEqual(result["cardinality max"], expected["high"])
                self.assertEqual(result["requiredness"], expected["required"])
                self.assertEqual(result["coverage"], expected["coverage"])
                self.assertEqual(result["ambiguous"], expected["ambiguous"])

    def test_ranked_track_a_ignores_requests(self):
        # Every prediction differs only in its document requests, so the ranked scores agree.
        baseline = track_a(self.ref, self.ref)
        self.assertEqual(baseline[0]["fields"], (2, 0, 0))
        for path in sorted((ATTACHMENTS / "predictions").glob("*.json")):
            with self.subTest(path.stem):
                pred = load(path)
                self.assertEqual(track_a(pred, self.ref), baseline)
                self.assertEqual(cardinality_bounds(pred, self.ref),
                                 {"cardinality min": (1, 0, 0), "cardinality max": (1, 0, 0)})

    def test_document_types_never_decide_the_match(self):
        pred = edited(self.ref, "photo_id", options=["Bank statement"])
        result = attachment_requests(pred, self.ref)
        self.assertEqual(result["coverage"], (4, 4))
        self.assertEqual(result["document types"], (3, 1, 3))

    def test_request_without_overlapping_evidence_is_unmatched(self):
        pred = edited(self.ref, "photos", evidenceIds=["heading"])
        result = attachment_requests(pred, self.ref)
        self.assertEqual(result["coverage"], (3, 4))
        self.assertEqual(result["ambiguous"], [])
        self.assertEqual(result["cardinality min"], (0, 1, 1))

    def test_spec_without_requests(self):
        ref = load(CARDINALITY / "reference.json")
        result = attachment_requests(ref, ref)
        self.assertEqual(result["requests"], (0, 0, 0))
        self.assertEqual(result["coverage"], (0, 0))


class AttachmentDisplayTests(TestCase):
    def setUp(self):
        self.spec = FormSpec.model_validate(load(ATTACHMENTS / "reference.json"))

    def test_requests_are_marked_on_their_printed_request(self):
        marks = [m for m in page_marks(self.spec, 1) if m.field_type == "attachment"]
        fields = {m.field_id: m for m in marks if m.layer == "fields"}
        self.assertEqual(set(fields), {"photo_id", "photos", "deposit_slip", "cancelled_cheque"})
        self.assertEqual(fields["photos"].box, tuple(self.spec.evidence["photos_line"].bbox))
        self.assertEqual(fields["photos"].label, "Passport-size photos: Passport-size photo (at least 2)")
        rules = {m.field_id: m.condition for m in marks if m.layer == "rules"}
        self.assertEqual(rules, {"deposit_slip": "Account type (tick one) = Savings",
                                 "cancelled_cheque": "Account type (tick one) = Cheque"})

    def test_supplied_documents_are_not_drawn(self):
        entries = {"name": {"value": "Ana"}, "photos": {"value": ["photo_001", "photo_002"]}}
        marks, unplaced = answer_marks(self.spec, entries)
        self.assertEqual([m.field_id for m in marks], ["name"])
        self.assertEqual(list(unplaced), ["photos"])


class ReviewBundleTests(TestCase):
    def test_bundle_loads(self):
        bundle = load_review(ATTACHMENTS / "review.json")
        gold = bundle.reference.model_dump(exclude_unset=True)
        self.assertEqual(gold, load(ATTACHMENTS / "reference.json"))
        self.assertEqual([attachment_requests(case.spec.model_dump(exclude_unset=True), gold)["requests"]
                          for case in bundle.track_a],
                         [(4, 0, 0), (2, 1, 2), (3, 1, 1), (3, 1, 1), (2, 2, 2), (4, 0, 0)])
        self.assertEqual(bundle.track_b, [])
