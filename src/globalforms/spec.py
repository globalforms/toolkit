"""Wire format of the staged synthetic fixtures. Coordinates are top-left PDF points."""

from typing import Annotated, ClassVar, Literal

from pydantic import (BaseModel, ConfigDict, Discriminator, Field, FiniteFloat, NonNegativeInt, PositiveInt, Tag,
                      model_validator)

from .rules import Fact, Rule, checks
from .validations import Constraint, DateFormat, DateValidation, ReadableConstraint


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Anchor(Model):
    """One-based page and [x, y, width, height] in PDF points from its top-left corner."""

    page: PositiveInt
    bbox: Annotated[list[FiniteFloat], Field(min_length=4, max_length=4)]

    @model_validator(mode="after")
    def check_rectangle(self):
        x, y, width, height = self.bbox
        if min(x, y) < 0 or min(width, height) <= 0:
            raise ValueError("Expected nonnegative origin and positive dimensions")
        return self


class Section(Model):
    title: str
    evidenceIds: list[str]
    role: str | None = None
    parent: str | None = None


class FieldSpec(Model):
    label: str
    section: str | None
    role: str | None = None
    evidenceIds: list[str]
    regions: Annotated[list[str], Field(min_length=1)]


class EntryField(FieldSpec):
    type: Literal["text", "date"]
    options: Annotated[dict[str, str], Field(max_length=0)]


class Cardinality(Model):
    """Inclusive bounds on how many items a supplied answer holds. Omit an unstated bound."""

    min: NonNegativeInt = None
    max: NonNegativeInt = None

    @model_validator(mode="before")
    @classmethod
    def check_present(cls, data):
        if isinstance(data, dict):
            if not data:
                raise ValueError("Give at least one bound or omit cardinality")
            if any(value is None for value in data.values()):
                raise ValueError("Omit an unstated bound instead of setting it to null")
        return data

    @model_validator(mode="after")
    def check_order(self):
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("Cardinality min exceeds max")
        return self


LEGACY_VERSIONS = ("pilot-0", "pilot-1", "pilot-2")


def bounds(cardinality) -> tuple[int | None, int | None]:
    """Read a legacy [min, max] pair or a named object as (min, max); None means unstated."""
    if cardinality is None:
        return None, None
    if isinstance(cardinality, Cardinality):
        return cardinality.min, cardinality.max
    if isinstance(cardinality, dict):
        return cardinality.get("min"), cardinality.get("max")
    low, high = cardinality
    return low, high


class ChoiceField(FieldSpec):
    type: Literal["choice"]
    options: Annotated[dict[str, str], Field(min_length=1)]
    cardinality: list[int] | None = None

    @model_validator(mode="after")
    def check_options(self):
        if sorted(self.options.values()) != sorted(set(self.regions)):
            raise ValueError("Each option must own exactly one distinct field region")
        if isinstance(self.cardinality, list):
            if len(self.cardinality) != 2 or not 0 <= self.cardinality[0] <= self.cardinality[1] <= len(self.options):
                raise ValueError("Invalid selection cardinality")
        elif self.cardinality is not None:
            # A choice counts distinct selected options, so neither bound can exceed the option count.
            if any(bound is not None and bound > len(self.options) for bound in bounds(self.cardinality)):
                raise ValueError("Selection cardinality exceeds the number of options")
        return self


class VersionedChoiceField(ChoiceField):
    """Reads positional [min, max] pairs through pilot-2 and named bounds from pilot-3."""

    cardinality: Cardinality | list[int] | None = None

    def __repr_name__(self) -> str:
        return "ChoiceField"  # Keep notebook output unchanged.


class AttachmentField(Model):
    """A request for supporting documents, from pilot-3.

    Options list the document types that satisfy the request. A request has no answer box:
    the printed request grounds it, and a box ticked to declare an enclosure is a choice field.
    """

    type: Literal["attachment"]
    label: str
    section: str | None
    role: str | None = None
    evidenceIds: Annotated[list[str], Field(min_length=1)]
    regions: Annotated[list[str], Field(max_length=0)]
    options: Annotated[list[str], Field(min_length=1)]
    # Counts supplied documents, so two photos of one type are allowed.
    cardinality: Cardinality | None = None

    @model_validator(mode="after")
    def check_options(self):
        names = [" ".join(option.casefold().split()) for option in self.options]
        if not all(names) or len(set(names)) != len(names):
            raise ValueError("Attachment document types must be distinct and nonblank")
        return self


class ChoiceRule(Model):
    effect: Literal["applicable", "required"] = "applicable"
    controller: str
    op: Literal["eq", "ne"]
    option: str
    fields: list[str] = Field(default_factory=list)
    sections: list[str] = Field(default_factory=list)
    evidenceIds: list[str] = Field(default_factory=list)


def _rule_format(value):
    if not isinstance(value, (dict, BaseModel)):
        return None
    names = value.keys() if isinstance(value, dict) else type(value).model_fields.keys()
    return "choice" if "controller" in names or "effect" in names else "rule"


# ChoiceRule through pilot-2, Rule from pilot-3. check_references enforces the version.
VersionedRule = Annotated[Annotated[ChoiceRule, Tag("choice")] | Annotated[Rule, Tag("rule")],
                          Discriminator(_rule_format)]


class FormSpec(Model):
    schemaVersion: Literal["pilot-0", "pilot-1", "pilot-2", "pilot-3"]
    fields: dict[str, Annotated[EntryField | VersionedChoiceField | AttachmentField, Field(discriminator="type")]]
    sections: dict[str, Section]
    regions: dict[str, Anchor]
    evidence: dict[str, Anchor]
    # Printed conditions no box asks, from pilot-3. Rules refer to them by ID.
    facts: dict[str, Fact] = Field(default_factory=dict)
    rules: list[VersionedRule]
    validations: list[ReadableConstraint]

    def failed_validations(self, field_id: str, value: str) -> list[ReadableConstraint]:
        """Check document constraints on a supplied string. Omission is graded separately."""
        if field_id not in self.fields:
            raise KeyError(field_id)
        if not isinstance(value, str):
            raise TypeError("Pass the value as entered, including any leading zeroes")
        return [rule for rule in self.validations if field_id in rule.fields and not rule.accepts(value)]

    def _repr_html_(self) -> str:
        """Show the semantic JSON groups when a notebook displays a FormSpec."""
        from .spec_view import formspec_html

        return formspec_html(self)

    @model_validator(mode="after")
    def check_references(self):
        owned = set()
        legacy_version = self.schemaVersion in LEGACY_VERSIONS
        for key, field in self.fields.items():
            cardinality = getattr(field, "cardinality", None)
            if legacy_version and isinstance(cardinality, Cardinality):
                raise ValueError(f"Named cardinality at {key!r} requires pilot-3")
            if not legacy_version and isinstance(cardinality, list):
                raise ValueError(f"Use named cardinality bounds at {key!r} in {self.schemaVersion}")
            if legacy_version and field.type == "attachment":
                raise ValueError(f"Attachment field at {key!r} requires pilot-3")
            if not legacy_version and cardinality is None and "cardinality" in field.model_fields_set:
                raise ValueError(f"Omit cardinality at {key!r} instead of setting it to null")
            if field.section is not None and field.section not in self.sections:
                raise ValueError(f"Unknown section {field.section!r}")
            for region in field.regions:
                if region not in self.regions or region in owned:
                    raise ValueError(f"Unknown or multiply owned region {region!r}")
                owned.add(region)
        for start in self.sections:
            section = start
            seen = set()
            while section is not None:
                if section in seen or section not in self.sections:
                    raise ValueError(f"Cyclic or unknown section {section!r}")
                seen.add(section)
                section = self.sections[section].parent
        if legacy_version and "facts" in self.model_fields_set:
            raise ValueError("Printed facts require pilot-3")
        for rule in self.rules:
            if legacy_version != isinstance(rule, ChoiceRule):
                raise ValueError("Rules with if and then require pilot-3" if legacy_version else
                                 f"Write rules with if and then in {self.schemaVersion}")
            if isinstance(rule, ChoiceRule):
                controller = self.fields.get(rule.controller)
                if not isinstance(controller, ChoiceField) or rule.option not in controller.options:
                    raise ValueError(f"Unknown controller or option in rule for {rule.controller!r}")
            else:
                self._check_condition(rule)
            if (not rule.fields and not rule.sections or set(rule.fields) - self.fields.keys()
                    or set(rule.sections) - self.sections.keys()):
                raise ValueError("Missing or unknown rule target")
        for validation in self.validations:
            legacy = isinstance(validation, DateValidation)
            if legacy and self.schemaVersion not in ("pilot-0", "pilot-1"):
                raise ValueError(f"{validation.kind} is unavailable in {self.schemaVersion}")
            if not legacy and self.schemaVersion in ("pilot-0", "pilot-1"):
                raise ValueError(f"{validation.kind} requires pilot-2")
            for key in validation.fields:
                if key not in self.fields:
                    raise ValueError(f"Unknown validation field {key!r}")
                if isinstance(validation, (DateFormat, DateValidation)) and self.fields[key].type != "date":
                    raise ValueError(f"Calendar validator requires a date field at {key!r}")
                if self.fields[key].type in ("choice", "attachment"):
                    raise ValueError(f"Expected an entry field at {key!r}")
        for item in [*self.fields.values(), *self.sections.values(), *self.facts.values(), *self.rules,
                     *self.validations]:
            if set(item.evidenceIds) - self.evidence.keys():
                raise ValueError("Unknown source evidence ID")
        return self

    def _check_condition(self, rule):
        """Every check names a known fact, an answerable field or one of a choice's printed options."""
        for check in checks(rule.model_dump()["if"]):
            if "fact" in check:
                if check["fact"] not in self.facts:
                    raise ValueError(f"Unknown printed fact {check['fact']!r}")
                continue
            field = self.fields.get(check["field"])
            if field is None:
                raise ValueError(f"Unknown field {check['field']!r} in a rule condition")
            if check["op"] != "exists" and (field.type != "choice" or check["value"] not in field.options):
                raise ValueError(f"{check['op']} needs a printed option of a choice field, not "
                                 f"{check['value']!r} at {check['field']!r}")


class PredictFormSpec(FormSpec):
    """Current output contract supplied to producers. FormSpec also reads archived versions."""
    schemaVersion: Literal["pilot-2"]
    # The pilot-2 producer contract keeps the positional pair until the next version is agreed.
    fields: dict[str, Annotated[EntryField | ChoiceField, Field(discriminator="type")]]
    facts: ClassVar[dict] = {}  # Not part of the pilot-2 wire format.
    rules: list[ChoiceRule]
    validations: list[Constraint]


# Preserve the original public import for existing producers.
PredictionFormSpec = PredictFormSpec
