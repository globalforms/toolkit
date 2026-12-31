# Rules: when does a question apply?

## Problem

Many questions on a form apply only in some cases. A heading says a section is for one kind of applicant, an
instruction says to skip ahead, or a note says a box must be filled in only above a certain age. In a scan of 992
real forms, 460 (46%) print at least one such condition.

Pilot-2 has one kind of rule: "if one tick-box question has (or does not have) a given answer, these questions apply
(or must be answered)". The tick-box question is the rule's `controller`, and it must be a choice field. Each rule has
exactly one condition. So pilot-2 cannot write a rule that:

- depends on a typed answer, such as a date of birth, or on whether a name was filled in;
- depends on something the form never asks, such as whether a pregnancy is normal;
- needs two or more conditions together, such as being 18 or older **and** choosing a plan.

Why it matters:

- **Track A** (reading the blank form into a FormSpec). The scorer turns each rule into one edge per target field,
  with the rule's truth table over the controller's answers. `applicable` rules count in the ranked `rules` score;
  `required` rules count in the diagnostic `requiredness` score. A rule pilot-2 cannot write is missing from both the
  reference and the model's output, so a model that reads it correctly gets no credit, and a model that ignores it
  loses nothing. Where pilot-2 can write only an approximation, a reference and a model that write the same
  approximation agree, and the wrong rule scores as right.
- **Track B** (filling the form in for a person). The scorer does not read rules. A field that the scenario's
  reviewed answers leave out is inactive, and writing in it is penalised. Without the rule in the spec, the reviewer
  decides by hand which fields are inactive for each person, and nothing ties that choice to the printed condition.

## Examples

### 1. Sections only for one tier of applicant (UK, vessel master's licence application)

![Sections only for one tier of applicant](images/rules-1.png)

**[Field rendering proposal](field-rendering.md).** “Tick one box” gives `licence` the property `"renderAs":
"tick"`. “Tick if applying” gives the same property to the endorsements. The Tier 1 rule still determines when
they apply.

**Coloured boxes:** green: the tick boxes the condition reads (both Tier 1 levels); orange: the words stating the
rule; blue: the sections the rule switches on or off.

**What the form says:** Page 1 asks the applicant to tick one box: Tier 1 or Tier 2, each at Level 1 or Level 2.
Sections 4, 5 and 6 each carry the heading note "Tier 1 applicants only".

**What goes wrong today:** The licence choice is one question with four boxes, and "Tier 1" means either of two of
them. A pilot-2 rule has one condition (`eq` or `ne` one box), so it cannot say "either Tier 1 box". Two rules on the
same sections are not an option: the rule evaluator in the repo's tests (`tests/test_incident.py`) rejects a second
applicability rule on one field. The nearest pilot-2 rule turns the sections off for a Tier 1, Level 2 applicant.

### 2. A skip for a normal pregnancy (US, physician's statement for a disability claim)

![A skip for a normal pregnancy](images/rules-2.png)

**[Field rendering proposal](field-rendering.md).** Only the reason for stopping work (`unable_cause`) says
“tick one”. It would get `"renderAs": "tick"`. Later Yes / No boxes have no printed marking direction.

**Coloured boxes:** green: the Pregnancy tick box in item 1; red: the skip instruction, whose condition "normal
pregnancy" the form never asks about; orange: the words stating the rule for items 7 to 24; blue: items 7 to 24 (they
continue below the excerpt).

**What the form says:** For a pregnancy, the doctor fills in items 3 to 6. For a normal pregnancy, the doctor fills in
only items 3 to 6 and goes to item 25. Items 7 onward are for every condition except a normal pregnancy.

**What goes wrong today:** No question on the form asks whether the pregnancy is normal, so pilot-2 has nothing to put
as the controller. The nearest pilot-2 rule is "items 7 to 24 apply if the cause is not Pregnancy". That rule skips
items 7 to 24 for an abnormal pregnancy, where the form says to fill them in.

### 3. Occupation needed only from age 18 with the critical illness add-on (Hong Kong, health insurance proposal, English / Chinese)

![Occupation needed only from age 18 with the critical illness add-on](images/rules-3.png)

**Coloured boxes:** teal: the date of birth; green: the critical illness plan tick boxes; orange: the words stating
the rule (the English line); blue: the three occupation boxes.

**What the form says:** The occupation boxes must be filled in if the insured person is 18 or older and also takes
the critical illness add-on. The same note is printed in Chinese below.

**What goes wrong today:** The date of birth is a date field, and pilot-2 rules can read only choice fields, so the age
limit cannot be written. Pilot-2 also has no "answered" test for "takes the add-on" (any of three plans). The nearest
pilot-2 rule is "required if the Gold plan is ticked", which is wrong for the other two plans and for anyone under 18.

### 4. An adviser's number only for a representative who is an immigration adviser (UK, immigration application form)

![An adviser's number only for a representative who is an immigration adviser](images/rules-4.png)

**Coloured boxes:** teal: the representative's name (1.15); orange: "if you filled in 1.15"; red: "that address
belongs to your immigration adviser", which the form never asks about; blue: the adviser registration number boxes.

**What the form says:** Item 1.18 asks for the adviser's registration number if the applicant filled in 1.15 and the
address given is that of their immigration adviser.

**What goes wrong today:** The first condition reads a text field (the name in 1.15). Pilot-2 rejects such a rule:
the spec check fails when the `controller` is not a choice field. The second condition is never asked on the form, so
pilot-2 has nothing to point at. The rule cannot be written at all.

### 5. Health history only for recent policies (Philippines, critical illness claim form)

![Health history only for recent policies](images/rules-5.png)

**Coloured boxes:** red: the condition, which the form never asks about (no policy dates appear on the form); blue:
the health history section.

**What the form says:** The health history section is to be filled in only if one of the claimant's policies is less
than two years past its start date, its last reinstatement, the addition of a rider, or a benefit increase.

**What goes wrong today:** No field on the form holds any of these dates, so there is no controller. Pilot-2 cannot
write this rule at all.

## Solution

The [current discussion in #46](https://github.com/globalforms/toolkit/issues/46#issuecomment-8139513444) proposes `fill`, `not_fill` and explicitly printed `optional`. Silence leaves requiredness unspecified. A section is shorthand for the same action on every field. There is no inheritance. List exceptions separately and include all conditions on each affected field.

For example, if a spouse section applies when married, require the employer only when married **and** the spouse works. Give an explicitly optional fax its own rule when married. When unmarried, one `not_fill` can cover the whole section. Printed facts and consistency checks still need scenario tests.

### Earlier encoding for comparison

The examples below preserve the original proposal for review.

A rule keeps its current parts: **which questions** it is about (`fields`, `sections`), **what** it does to them
(`effect`), and **where** the form says it (`evidenceIds`). Only the condition changes. Pilot-2 wrote the condition as
three keys (`controller`, `op`, `option`). The new spec writes it as one key, `when`, which takes one of three kinds
of condition:

1. **A check on an answer.** `{"field": "<field id>", "op": "<op>", "value": <value>}`. For example "the licence is
   Tier 1, Level 1", or "the date of birth is at least 18 years before signing". With `"op": "answered"` there is no
   `value`: the check is whether the field was filled in at all.
2. **A sentence the form never asks about.** `{"printed": "<the condition, in plain words>"}`. For example "the
   pregnancy is normal". The rule's `evidenceIds` point to where the form prints it. Use this only when no question on
   the form can decide it.
3. **Two or more conditions joined.** `{"all": [A, B]}` (all of them are true), `{"any": [A, B]}` (at least one is
   true), or `{"not": A}` (A is false). A and B are any of the three kinds, so joins can nest.

`op` is one of `eq` and `ne` (as in pilot-2), `answered`, or a comparison `lt`, `le`, `gt`, `ge`. On a date
field, a comparison's value is an ISO 8601 duration counted back from the signing date:
`{"field": "dob", "op": "ge", "value": "P18Y"}` means the date of birth is at least 18 years before the form is
signed, that is, the person is 18 or older.

A rule does one of two things:

- **required** (the usual case): if the condition is true, the question must be answered. If not, answering is
  optional.
- **applicable**: used only when the form says "only", "skip", "do not complete" or "except". If the condition is
  false, the question must be left blank.

As in pilot-2, a rule on a section covers every field inside it.

This is the smallest change that covers the five examples. Each kind of condition is needed by at least one of them:
example 1 needs a join (`any`); example 2 needs `printed`, `all` and `not`; example 3 needs a date comparison and
`answered`; example 4 needs `answered` on a text field and `printed`; example 5 needs only `printed`. Targets, effects
and evidence keep their pilot-2 keys.

**Scoring.** Track A keeps today's method: one edge per target field, with the condition's truth table. The inputs
of the truth table are now every field the condition reads plus its `printed` parts. A predicted `printed` part is
matched to a reference one by the overlap of its evidence boxes, not by its wording, with the test used today for answer
boxes: the overlap covers at least half of the reference box and at least 20% of the predicted one. `applicable` rules stay in the
ranked `rules` score and `required` rules in the diagnostic `requiredness` score. Track B scoring does not change; the
rule tells the reviewer which fields a scenario must leave blank, and a scenario that depends on a `printed` condition
needs to state that fact.

**Existing pilot-2 records** convert mechanically: `controller` becomes `field`, `option` becomes `value`, and `op`
stays. A condition with one check on a choice field has the same truth table as before, so existing scores do not
change.

Before (pilot-2):

```json
{"effect": "required", "controller": "has_representative", "op": "eq", "option": "Yes", "fields": ["rep_name"]}
```

After:

```json
{"effect": "required", "when": {"field": "has_representative", "op": "eq", "value": "Yes"}, "fields": ["rep_name"]}
```

### Applied to the examples

In each spec below, every `bbox` is `[x, y, width, height]` in points on the picture above it, given as `page` 1.

**1. Tier 1 only**

```json
{
  "rules": [
    {
      "effect": "applicable",
      "when": {
        "any": [
          {"field": "licence", "op": "eq", "value": "Tier 1, Level 1"},
          {"field": "licence", "op": "eq", "value": "Tier 1, Level 2"}
        ]
      },
      "sections": ["background_knowledge", "extra_endorsements", "local_waters"],
      "evidenceIds": ["ev_tier1_s4", "ev_tier1_s5", "ev_tier1_s6"]
    }
  ],
  "evidence": {
    "ev_tier1_s4": {"page": 1, "bbox": [216.5, 136.5, 100.5, 12.0]},
    "ev_tier1_s5": {"page": 1, "bbox": [226.5, 234.5, 100.5, 12.0]},
    "ev_tier1_s6": {"page": 1, "bbox": [226.5, 364.5, 100.5, 12.0]}
  }
}
```

The two values are option names of the one licence question; `any` lets either Tier 1 box switch the three sections
on, and "only" makes the effect `applicable`, so a Tier 2 applicant leaves them blank.

**2. Normal pregnancy**

```json
{
  "rules": [
    {
      "effect": "applicable",
      "when": {
        "not": {
          "all": [
            {"field": "unable_cause", "op": "eq", "value": "Pregnancy"},
            {"printed": "the pregnancy is normal"}
          ]
        }
      },
      "sections": ["items_7_24"],
      "evidenceIds": ["ev_skip_to_25", "ev_except"]
    }
  ],
  "evidence": {
    "ev_skip_to_25": {"page": 1, "bbox": [117.0, 71.0, 263.0, 11.0]},
    "ev_except": {"page": 1, "bbox": [22.5, 108.0, 251.6, 11.0]}
  }
}
```

A tick box the form asks (Pregnancy) and a fact it never asks (normal) in one rule: items 7 to 24 apply unless both
are true, so an abnormal pregnancy keeps them.

**3. Age 18 and the add-on**

```json
{
  "rules": [
    {
      "effect": "required",
      "when": {
        "all": [
          {"field": "dob", "op": "ge", "value": "P18Y"},
          {"field": "ci_plan", "op": "answered"}
        ]
      },
      "fields": ["business_type", "position", "main_duties"],
      "evidenceIds": ["ev_occupation_note"]
    }
  ],
  "evidence": {
    "ev_occupation_note": {"page": 1, "bbox": [18.5, 46.5, 333.8, 11.0]}
  }
}
```

A threshold on a date and an "answered" test, joined: the occupation boxes are printed for everyone and the note says
"must", so the effect is `required` (optional otherwise, never forbidden).

**4. Representative who is an adviser**

```json
{
  "rules": [
    {
      "effect": "required",
      "when": {
        "all": [
          {"field": "rep_name", "op": "answered"},
          {"printed": "the address given is that of the applicant's immigration adviser"}
        ]
      },
      "fields": ["adviser_number"],
      "evidenceIds": ["ev_1_18"]
    }
  ],
  "evidence": {
    "ev_1_18": {"page": 1, "bbox": [18.0, 180.0, 323.7, 23.0]}
  }
}
```

"You filled in 1.15" is checked on the name field; "is an immigration adviser" is never asked, so it stays as printed
text, cited by the 1.18 instruction.

**5. Recent policies only**

```json
{
  "rules": [
    {
      "effect": "applicable",
      "when": {
        "printed": "a policy is less than two years past its start date, last reinstatement, rider addition or benefit increase"
      },
      "sections": ["health_history"],
      "evidenceIds": ["ev_only_fill_if"]
    }
  ],
  "evidence": {
    "ev_only_fill_if": {"page": 1, "bbox": [22.0, 39.5, 324.0, 21.5]}
  }
}
```

The whole condition is something the form never asks, so it is printed text cited by its box; "only"
makes the effect `applicable`, so the section is left blank otherwise.
