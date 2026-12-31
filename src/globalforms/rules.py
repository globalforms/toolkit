"""Rules from pilot-3: when a printed instruction says a field is filled, left blank or optional.

A rule reads `if CONDITION: ACTION(targets)`. Conditions are option checks, presence checks and
printed facts, joined with all, any and not. The functions below take serialized conditions.
"""

from typing import Annotated, Literal, Union

from pydantic import (BaseModel, BeforeValidator, ConfigDict, Discriminator, Field, Tag, create_model,
                      field_validator, model_validator)


class RuleModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Fact(RuleModel):
    """A printed condition that no box on the form asks. A scenario binds it to true, false or unknown."""

    text: str
    evidenceIds: Annotated[list[str], Field(min_length=1)]

    @field_validator("text")
    @classmethod
    def check_text(cls, value):
        if not value.strip():
            raise ValueError("Write the printed fact as one sentence")
        return value


class OptionCheck(RuleModel):
    """Whether one printed option of a choice is selected, alone or among others."""

    field: str
    op: Literal["eq", "ne"]
    value: str


class PresenceCheck(RuleModel):
    """Whether a field has a supplied answer, or an attachment has a supplied document."""

    field: str
    op: Literal["exists"]


class FactCheck(RuleModel):
    fact: str


def _kind(value):
    if not isinstance(value, (dict, BaseModel)):
        return None
    names = value.keys() if isinstance(value, dict) else type(value).model_fields.keys()
    for key in ("all", "any", "not", "fact"):
        if key in names:
            return key
    if "field" not in names:
        return None
    op = value.get("op") if isinstance(value, dict) else value.op
    return "exists" if op == "exists" else "option"


Condition = Annotated[Union[
    Annotated[OptionCheck, Tag("option")],
    Annotated[PresenceCheck, Tag("exists")],
    Annotated[FactCheck, Tag("fact")],
    Annotated["All", Tag("all")],
    Annotated["Any_", Tag("any")],
    Annotated["Not", Tag("not")],
], Discriminator(_kind)]

# The wire names `if` and `not` are Python keywords, so these models are built by name.
_several = (Annotated[list["Condition"], Field(min_length=2)], ...)
All = create_model("All", __base__=RuleModel, __module__=__name__, all=_several)
Any_ = create_model("Any_", __base__=RuleModel, __module__=__name__, any=_several)
Not = create_model("Not", __base__=RuleModel, __module__=__name__, **{"not": ("Condition", ...)})
for _model in (All, Any_, Not):
    _model.model_rebuild()


class _RuleBody(RuleModel):
    then: Literal["fill", "not_fill", "optional"]
    fields: list[str] = Field(default_factory=list)
    # Shorthand for the same action on every field inside. Nothing is inherited.
    sections: list[str] = Field(default_factory=list)
    evidenceIds: Annotated[list[str], Field(min_length=1)]

    @model_validator(mode="after")
    def check_targets(self):
        if not self.fields and not self.sections:
            raise ValueError("A rule names at least one field or section")
        return self


def _exactly_true(value):
    if type(value) is int:
        raise ValueError("Write an unconditional rule as true")
    return value


Rule = create_model("Rule", __base__=_RuleBody, __module__=__name__,
                    **{"if": (Annotated[Union[Literal[True], Condition], BeforeValidator(_exactly_true)], ...)})
Rule.__doc__ = "One printed instruction. A printed else branch is a second rule with the condition negated."


def checks(condition) -> list[dict]:
    """The distinct field and fact checks inside a condition, in reading order."""
    if condition is True:
        return []
    if "not" in condition:
        return checks(condition["not"])
    for key in ("all", "any"):
        if key in condition:
            found = []
            for part in condition[key]:
                found.extend(c for c in checks(part) if c not in found)
            return found
    return [condition]


def sentence(condition, spec, nested=False) -> str:
    """A condition in words, using the printed labels and options."""
    if condition is True:
        return "always"
    if "not" in condition:
        return f"not {sentence(condition['not'], spec, True)}"
    for key, word in (("all", " and "), ("any", " or ")):
        if key in condition:
            text = word.join(sentence(part, spec, True) for part in condition[key])
            return f"({text})" if nested else text
    if "fact" in condition:
        return f"“{spec['facts'][condition['fact']]['text']}”"
    field = spec["fields"][condition["field"]]
    if condition["op"] == "exists":
        return f"{field['label']} is {'supplied' if field['type'] == 'attachment' else 'answered'}"
    return f"{field['label']} {'=' if condition['op'] == 'eq' else '≠'} {condition['value']}"
