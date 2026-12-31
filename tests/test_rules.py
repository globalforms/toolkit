import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from pydantic import ValidationError

from globalforms import FormSpec, PredictFormSpec
from globalforms.fixtures import load_review
from globalforms.metrics import track_a
from globalforms.overlays import page_marks
from globalforms.rules import sentence

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RULES = FIXTURES / "rules"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ticked(field, value, op="eq"):
    return {"field": field, "op": op, "value": value}


def given(field):
    return {"field": field, "op": "exists"}


COMPANY = {"fact": "company_owner"}


class RuleContractTests(TestCase):
    def setUp(self):
        self.ref = load(RULES / "reference.json")

    def changed(self, **changes):
        spec = deepcopy(self.ref)
        spec["rules"][1].update(changes)
        return spec

    def test_reference_round_trips(self):
        self.assertEqual(FormSpec.model_validate(self.ref).model_dump(exclude_unset=True), self.ref)
        self.assertEqual(json.loads(FormSpec.model_validate(self.ref).model_dump_json(exclude_unset=True)), self.ref)

    def test_accepts_every_condition(self):
        for condition in (True, ticked("changes", "Address"), ticked("changes", "Address", "ne"), given("fax"),
                          given("bank_proof"), COMPANY, {"not": COMPANY}, {"all": [COMPANY, given("fax")]},
                          {"any": [{"not": {"all": [COMPANY, given("fax")]}}, given("name")]}):
            with self.subTest(condition=condition):
                spec = self.changed(**{"if": condition})
                self.assertEqual(FormSpec.model_validate(spec).model_dump(exclude_unset=True), spec)

    def test_rejects_invalid_rules(self):
        cases = {
            "false": {"if": False}, "one for true": {"if": 1}, "missing condition": {"if": None},
            "unknown field": {"if": given("nowhere")}, "unknown fact": {"if": {"fact": "nowhere"}},
            "unprinted option": {"if": ticked("changes", "Telephone")},
            "option of a text box": {"if": ticked("fax", "Yes")},
            "number comparison": {"if": ticked("fax", "3", "lt")},
            "value on exists": {"if": {**given("fax"), "value": "x"}},
            "no value on eq": {"if": {"field": "changes", "op": "eq"}},
            "one part": {"if": {"all": [COMPANY]}}, "two joins": {"if": {"all": [COMPANY] * 2, "any": [COMPANY] * 2}},
            "nested unknown": {"if": {"not": {"any": [COMPANY, given("nowhere")]}}},
            "unknown action": {"then": "required"}, "no target": {"fields": []}, "unknown target": {"fields": ["x"]},
            "no evidence": {"evidenceIds": []}, "unknown evidence": {"evidenceIds": ["nowhere"]},
            "else branch": {"else": "fill"},
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(ValidationError):
                FormSpec.model_validate(self.changed(**change))

    def test_facts_are_grounded(self):
        for change in ({"text": " "}, {"evidenceIds": []}, {"evidenceIds": ["nowhere"]}):
            spec = deepcopy(self.ref)
            spec["facts"]["company_owner"].update(change)
            with self.subTest(change=change), self.assertRaises(ValidationError):
                FormSpec.model_validate(spec)

    def test_each_version_keeps_its_own_rules(self):
        incident = load(FIXTURES / "incident/reference.json")
        newer = deepcopy(incident)
        newer["rules"] = [{"if": ticked("incident", "Yes"), "then": "fill", "fields": ["details"],
                           "evidenceIds": list(incident["evidence"])[:1]}]
        with self.assertRaisesRegex(ValidationError, "require pilot-3"):
            FormSpec.model_validate(newer)
        with self.assertRaisesRegex(ValidationError, "Printed facts require pilot-3"):
            FormSpec.model_validate({**incident, "facts": {}})
        older = deepcopy(self.ref)
        older["rules"] = [{"controller": "changes", "op": "eq", "option": "Address", "fields": ["new_address"]}]
        with self.assertRaisesRegex(ValidationError, "if and then in pilot-3"):
            FormSpec.model_validate(older)

    def test_producer_contract_is_unchanged(self):
        schema = PredictFormSpec.model_json_schema()
        self.assertNotIn("facts", schema["properties"])
        self.assertNotIn("Rule", schema["$defs"])
        self.assertEqual(schema["properties"]["rules"]["items"], {"$ref": "#/$defs/ChoiceRule"})


class RuleDisplayTests(TestCase):
    def test_sentence(self):
        spec = load(RULES / "reference.json")
        self.assertEqual([sentence(rule["if"], spec) for rule in spec["rules"][:5]], [
            "always", "not Changes requested = Address", "always",
            "“The policy owner is a company” and Changes requested = Beneficiary",
            "Direct debit account number is answered"])

    def test_marks_start_at_what_the_rule_reads(self):
        spec = FormSpec.model_validate(load(RULES / "reference.json"))
        marks = [m for m in page_marks(spec, 1) if m.layer == "rules"]
        sources = {}
        for mark in marks:
            sources.setdefault((mark.field_id, mark.effect), []).append(mark.source_id)
        self.assertEqual(sources, {
            ("name", "fill"): ["name_label"], ("new_address", "not_fill"): ["change_address"],
            ("fax", "optional"): ["fax_label"], ("voided_check", "fill"): ["debit_box"],
            ("resolution_number", "fill"): ["resolution_rule", "change_beneficiary"],
            ("bank_proof", "fill"): ["proof_yes"], ("bank_proof", "not_fill"): ["proof_no"],
            ("company_search", "fill"): ["resolution_rule"], ("signatory_id", "fill"): ["resolution_rule"]})

    def test_bundle_loads(self):
        self.assertEqual(load_review(RULES / "review.json").reference.schemaVersion, "pilot-3")

    def test_track_a_leaves_the_new_rules_out(self):
        ref = load(RULES / "reference.json")
        ranked, local = track_a(ref, ref)
        self.assertEqual((ranked["rules"], local["requiredness"]), ((0, 0, 0), (0, 0, 0)))
