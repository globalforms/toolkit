# How to mark an answer

## Problem

A person encloses a passport. One checklist asks for a tick and another asks for a cross. Both answers say
“Passport” and both go in the passport box. Today the completed pages look identical. Which printed instructions
should Track A recover so Track B can put the right mark on the page?

This is a proposal for review. The [text renderings brief](text-renderings.md) asks whether two answers mean
the same thing. Here the answer stays fixed and the instruction for writing it changes.

## Examples

### 1. One instruction for a column (licence application)

![Three alternative identity documents and a separate row for photos under Enclosed and Checked](images/attachments-3.png)

**What the form says.** “Enclosed (please tick)” covers both the ID choice and the separate photos tick.
“Checked (office use only)” assigns a role. It gives no marking instruction.

**What goes wrong today.** The default tick happens to work. A system that missed the heading gets the same
score. The attachment itself has no box to mark. The applicant's declaration does.

### 2. Two local instructions in a repeated block (retirement benefit)

![Benefit option and special needs trust with explicit tick instructions above unqualified Yes and No boxes](images/repeats-1.png)

**What the form says.** Tick one benefit option. Tick the trust box if applicable.

**What goes wrong today.** Applying one convention to the whole block would invent instructions for the
membership, gender and relationship boxes. A repeated field carries its own instruction to its copies.

### 3. One answer and several possible endorsements (vessel licence)

![Tick one licence box and tick the endorsements requested in the applicable section](images/rules-1.png)

**What the form says.** Tick one licence box. Tier 1 applicants can tick each endorsement they want.

**What goes wrong today.** The same tick appears under two different selection rules. Recovering the mark
alone tells us neither how many answers to select nor when the endorsement section applies.

### 4. A cross for each enclosed item (redrawn checklist)

![Synthetic checklist asking for a cross next to each enclosed item](images/field-rendering-4.svg)

**What the form says.** Put a cross beside each enclosed item.

**What goes wrong today.** A tick in the correct cell earns full semantic credit. The printed instruction
explicitly asks for a different mark. A cross here means the item is selected.

### 5. Capitals for a name (redrawn application)

![Synthetic application asking for a family name in capital letters, with a separate email field](images/field-rendering-5.svg)

**What the form says.** Write the family name in capital letters. The instruction ends at that field.

**What goes wrong today.** The renderer copies “Diaz” verbatim. It should write “DIAZ” and leave the email
address alone. An instruction to print legibly or use block letters alone does not establish a case requirement.

## Solution

Add one optional field property, `renderAs`, in a future schema version. Keep regions geometric. Keep the
answer value and option-to-region mapping unchanged. Use the field's existing `evidenceIds` to cite the
printed instruction, including a shared heading when appropriate. Annotate only explicit directions. Neither
the shape of a box nor the word “choice” establishes how to mark it.

| Field excerpt today | Proposed field excerpt | Track B answer |
| --- | --- | --- |
| `{"type":"choice"}` | `{"type":"choice","renderAs":"cross"}` | `{"value":"Passport"}` |
| `{"type":"text"}` | `{"type":"text","renderAs":"uppercase"}` | `{"value":"Diaz"}` |

| Proposed value | Field type | Operation on the selected region or supplied text |
| --- | --- | --- |
| `tick` | choice | Draw a check mark |
| `cross` | choice | Draw an X |
| `fill` | choice | Shade the target |
| `circle` | choice | Ring the printed option |
| `strike` | choice | Draw a line through the selected option |
| `uppercase` | text | Apply uppercase at drawing time, preserving the submitted value |

Start with **tick, cross and uppercase** for reviewed cases. Keep fill, circle and strike experimental until
we have reviewed examples and suitable target geometry. A circle or strike needs the printed option bounds.
“Delete whichever does not apply” would mark the *unselected* option and is outside this proposal. Leave
ambiguous instructions for review. Do not equate any dot, V or X with a tick by default.

Omission keeps the current drawing default and makes no claim about the required mark. Reject unknown values
and incompatible field types in the proposed schema. Never infer a rendering from a neighbouring field.
A status such as missing supplies no answer to draw. Preserve existing status handling in review overlays.

### Applied to the examples

These are field updates keyed by illustrative IDs. Merge the cited evidence with the field's other evidence.
The first two fields share the same heading. No field gains ownership of another field's regions.

```json
{
  "enclosed_id": {"renderAs": "tick", "evidenceIds": ["enclosed", "passport", "licence", "other", "instructions"]},
  "enclosed_photos": {"renderAs": "tick", "evidenceIds": ["enclosed", "photos"]},
  "benefit_option": {"renderAs": "tick", "evidenceIds": ["option_tick_one"]},
  "special_needs_trust": {"renderAs": "tick", "evidenceIds": ["tick_if_trust"]},
  "licence": {"renderAs": "tick", "evidenceIds": ["tick_one_box"]},
  "endorsements": {"renderAs": "tick", "evidenceIds": ["tick_if_applying"]},
  "unable_cause": {"renderAs": "tick", "evidenceIds": ["reason_tick_one"]},
  "delivery_method": {"renderAs": "tick", "evidenceIds": ["delivery_tick_one"]},
  "passport_copy": {"renderAs": "cross", "evidenceIds": ["cross_heading"]},
  "family_name": {"renderAs": "uppercase", "evidenceIds": ["name_capitals"]}
}
```

For example 1, `{"enclosed_id":{"value":"Passport"}}` selects `enclosed_passport` through the existing
options map. Draw one tick there. Leave the office column blank for the applicant. Supplying the document
and declaring it remain separate tasks. The “see above” paragraph explains acceptable ID and the heading
specifies the mark. See [evidence recovery](https://github.com/globalforms/toolkit/issues/39).

### Where the proposal applies in the other briefs

Review covered the 45 redrawn excerpts in [PR #34](https://github.com/globalforms/toolkit/pull/34) and the
earlier [discussion text](https://github.com/globalforms/toolkit/pull/10). Five pictures explicitly request
ticks. These are instructions visible in the redraws. We cannot infer instructions outside the crops.

| Brief and example | Add `renderAs: "tick"` to | Leave unchanged |
| --- | --- | --- |
| [Attachments 3](attachments.md#3-one-photo-id-out-of-three-and-two-photos-united-kingdom-licence-application) | Both Enclosed fields | Office checks and attachment requests |
| [Repeats 1](repeats.md#1-three-beneficiary-blocks-more-allowed-on-extra-copies-us-retirement-benefit-form) | Benefit option and trust declaration | Member Yes/No and other unqualified boxes |
| [Rules 1](rules.md#1-sections-only-for-one-tier-of-applicant-uk-vessel-masters-licence-application) | Licence and requested endorsements | Applicability rule |
| [Rules 2](rules.md#2-a-skip-for-a-normal-pregnancy-us-physicians-statement-for-a-disability-claim) | Reason the patient stopped work | Later Yes/No questions |
| [Text renderings 1](text-renderings.md#1-name-and-full-address-in-one-box-canada-college-enrolment-letter-request) | Delivery method | Name and address text |

The health history in rules 5 and the employee particulars in section titles 5 mention block lettering.
Keep case unspecified pending stronger evidence. “Pick one” in rules 3 constrains selection only.

A separate English phrase search of the text layers of 200 local shortlist PDFs found instructions for
ticks, crosses and uppercase letters. Examples 4 and 5 isolate those patterns with invented wording and
layout. These are existence checks, not prevalence estimates. Search can miss symbols, scans and other
languages. Review original wording with a fluent reader before admitting a reference case.

### Regression and scoring

The following synthetic pilot-2 fixture represents two pages with identical geometry in separate test cases.
Change only the printed instruction at `how` between “Tick the box” and “Mark with a cross”.

```json
{
  "schemaVersion": "pilot-2",
  "fields": {
    "item": {
      "type": "choice", "label": "Copy enclosed", "section": null,
      "options": {"Copy": "box"}, "regions": ["box"], "evidenceIds": ["how"]
    }
  },
  "regions": {"box": {"page": 1, "bbox": [20, 40, 12, 12]}},
  "evidence": {"how": {"page": 1, "bbox": [20, 10, 140, 12]}},
  "sections": {}, "rules": [], "validations": []
}
```

With `{"item":{"value":"Copy"}}` as both submission and key, [pilot-metrics-2](../../../src/globalforms/metrics/track_b.py)
returned value 1/1 and [answer_marks](../../../src/globalforms/completions.py) produced ✓ for both cases.
The strict pilot-2 validator rejected either added property as an extra field. These are measured results.

Proposed diagnostics for one aligned field with the correct answer and region:

| Printed requirement | Recovered property | Drawn | Track A explicit instruction | Track B rendering |
| --- | --- | --- | --- | --- |
| Tick | tick | ✓ | 1/1 | 1/1 |
| Tick | omitted | ✓ | 0/1 | 1/1 |
| Cross | omitted | ✓ | 0/1 | 0/1 |
| Cross | cross | ✓ | 1/1 | 0/1 |
| No direction | omitted | ✓ | N/A | N/A |

- **Track A.** Compare exact values on aligned fields with reviewed explicit instructions. Report alignment
  coverage and count invented instructions on reviewed unconstrained fields separately. Skip unreviewed cases.
- **Track B.** Among correct active answers with explicit directions and correct destinations, compare the
  emitted drawing operation or transformed text with the reference requirement. A missing mark fails.
  Report eligible answers over all required renderings alongside accuracy. Show wrong destinations and extra
  marks separately. A correct semantic answer keeps its credit. Report no score for an empty denominator.
- **Attribution.** With a recovered spec this tests the pipeline. With an oracle spec and a shared renderer
  it tests the toolkit. Neither measures a participant's drawing skill. Checking pixels, legibility, overflow
  or handwritten variants would require separate output and evaluation.

### Decision for review

Should the next schema support the three evidenced operations as diagnostics? If accepted, update the field
validator, annotation editor, prediction prompt, renderer and scorer together. Add the paired regression above
and an omitted-property control. Keep pilot-2 incident, locker and length fixtures and their scores unchanged.
No change to the leaderboard, answer format or runtime is proposed for this discussion PR.
