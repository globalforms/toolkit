# How many options to tick

This observation applies the [FormSpec change process](../../CONTRIBUTE.MD#proposing-a-formspec-change) to choice fields, the first part of [#44](https://github.com/globalforms/toolkit/issues/44). Some forms print how many options to tick: "tick one", "tick two", "tick at least one". This affects reading the form (Track A) and filling it in (Track B). **Status: experimental.** The corpus has few choices that need a bound other than one (see below).

## Observation

![A contact form with three choice groups](images/cardinality.png)

The quantity is printed in the question, directly above its tick boxes. It varies by question, not by scenario: the same "tick two" applies to every applicant.

**Coloured boxes:**
- **blue:** the printed instruction that states the quantity
- **green:** the tick boxes

The form is synthetic. It is the [cardinality fixture](../../fixtures/cardinality/review.json).

| The form prints | Bounds | A correct answer | A mistake |
| --- | --- | --- | --- |
| Tick two ways we may contact you | at least 2, at most 2 | Phone and Email | Phone twice |
| Which updates would you like? Tick at least one. | at least 1 | Billing and Service | reading it as exactly one |
| Best time to call (tick one) | exactly 1 | Evening | Morning and Evening |

## What the pilot does now

Checked on `pilot-2` and `pilot-metrics-2`.

| Check | Result |
| --- | --- |
| Write "tick two" | `"cardinality": [2, 2]`. The validator accepts it. |
| Write "tick at least one" on three options | `[1, 3]`. A pair has no way to leave the maximum out. |
| Track B, answer `["Phone", "Email"]` | Not a valid entry. Only one string per choice is accepted. |
| Track B, correct answers to all four fields | 2/4. Both multi-tick fields fail. |
| Track A, a named bound such as `{"min": 1}` | Cannot be recorded. The reader rejects it. |

The spec can record "tick two", but its correct answer cannot be scored.

## Corpus evidence

Searched the text of the 1,114 parsed pilot forms (994 random, 120 long forms). Patterns were in English, plus a few French, German, Spanish, Japanese and Chinese phrasings. The wording was not checked by fluent speakers. A sample of hits for each pattern was opened to check precision.

| The form prints | Forms (all) | Organisations | Random stratum | Sample precision |
| --- | ---: | ---: | ---: | ---: |
| Tick or select exactly one | 79 | 64 | 47 / 994 | 24 / 25 |
| Tick all that apply (no quantity) | 22 | 16 | 9 / 994 | 25 / 25 |
| Tick at least N | 5 | 2 | 1 / 994 | all 5 checked |
| Tick exactly N, N ≥ 2 | 0 | 0 | 0 | |
| Tick at most N, N ≥ 2 | 0 | 0 | 0 | |

Repeated copies of one template are counted once in the Organisations column. The "exactly one" forms come from 24 countries.

Two of these cases matter for this change:
- **"Check all that apply" with "you must check at least one":** one template repeated in 4 forms.
- **"Check at least 2 topics":** one Thai form.

The hits for "up to N" were periods, amounts and one list of jurisdictions, which is a repeated entry and not a choice. So for choices, the common bound is "one" and the new bounds are rare. The motivating cases for #44 are attachments ("two photos") and repeated sections, as in the [#34 briefs](https://github.com/globalforms/toolkit/pull/34). Document identifiers and excerpts stay in restricted notes.

## Known, inferred and unresolved

- **Known:**
  - The pilot-2 validator accepts `[2, 2]`, while Track B rejects a two-item answer.
  - The contract in #44 was agreed in its discussion.
  - The counts above.
- **Inferred:**
  - That a repeated tick adds nothing. #44 says "Repeating a selection cannot increase the count".
  - That an empty list is a blank answer. #44 treats "empty collections" as absence.
- **Unresolved:**
  - Whether "tick one" means exactly one or at most one (the ambiguous case below).
  - Distinct document types ("two different forms of ID").
  - Version names.

## Proposed change

| Today (`pilot-2`) | Proposed (`pilot-3`) |
| --- | --- |
| `"cardinality": [2, 2]` | `"cardinality": {"min": 2, "max": 2}` |
| `"cardinality": [1, 3]` on three options | `"cardinality": {"min": 1}` |
| `"cardinality": [1, 1]` | `"cardinality": {"min": 1, "max": 1}` |
| omitted | omitted: the form states no quantity |

- **Values.**
  - Whole numbers from 0, with at least one bound given.
  - Leave out a bound the form does not state.
  - Neither bound may exceed the number of options, and `min` may not exceed `max`.
  - Nulls, booleans and fractions are rejected.
- **Old records.**
  - `pilot-0` to `pilot-2` keep the pair. `pilot-3` uses names only.
  - `bounds()` reads both as `(min, max)`.
  - The producer contract stays `pilot-2`, and its JSON schema is unchanged.
- **Evidence.** The printed instruction, such as "tick two" or "(select one)".
- **Track A.**
  - Old pairs are compared exactly, as published. Other comparisons drop a zero minimum, and a maximum equal to the option count.
  - The new diagnostic `cardinality_bounds` scores each bound as its own claim. In a `pilot-3` reference, a missing bound means the form states none, so an invented maximum counts.
  - The ranked components are unchanged.
- **Track B.**
  - With a `pilot-3` reference, choice answers may be strings or lists and are compared as sets. Earlier references keep scalar scoring, including when a recovered form uses newer bounds.
  - The new diagnostic `quantity_violations` lists answers outside the bounds. Blank answers are left to completeness.
- **Affected parts:**
  - the schema reader
  - both scorers
  - drawing ticks in the notebook
- **Unaffected parts:**
  - The prompts don't change, because the producer contract doesn't.
  - The draft annotation editor ([#22](https://github.com/globalforms/toolkit/pull/22)) does not edit cardinality.

**Track A, in [the sample](../../fixtures/cardinality/review.json)**

| Case | Joint fields | Lower bound | Upper bound |
| --- | --- | --- | --- |
| Correct: the same bounds written as `pilot-2` pairs | 4 TP | 3 TP | 2 TP |
| Mistake: "at least one" read as exactly one | 3 TP, 1 FP, 1 FN | 3 TP | 2 TP, 1 FP |
| Mistake: "tick two" read as at most two | 3 TP, 1 FP, 1 FN | 2 TP, 1 FN | 2 TP |
| Ambiguous: "tick one" read as at most one | 3 TP, 1 FP, 1 FN | 2 TP, 1 FN | 2 TP |

**Track B, scenario Robin** (wants phone and email)

| Answer to "tick two" | Before | After | Outside the bounds |
| --- | --- | --- | --- |
| Email and Phone | 2/4 | 4/4 | no |
| Phone twice | 2/4 | 3/4 | yes |
| Phone only | 2/4 | 3/4 | yes |
| Phone, Email and Post | 2/4 | 3/4 | yes |
| nothing ticked | 2/4 | 3/4 | not counted, blank |

"Before" uses the same form written as `pilot-2` pairs on main. Incident, Length and Locker keep their scores. The incident `[1, 1]` rewritten as `{"min": 1, "max": 1}` gives the same scores on both tracks.

## Open questions

- **Does "tick one" mean exactly one or at most one?** A supplied answer always has at least one tick, so Track B treats both readings the same, but Track A scores them differently. Should Track A treat a minimum of one on a choice as no minimum?
- **What should the next schema and scorer versions be called?** `pilot-3` is a working name.
- **When should producers move to named bounds?** Now, or together with [#46](https://github.com/globalforms/toolkit/issues/46) and [#47](https://github.com/globalforms/toolkit/issues/47)?
- **"Provide two different forms of identification".** This counts distinct document types. A uniqueness constraint was suggested in #44 and is not decided.
- **Attachments and repeated sections.** Their bounds wait for those field kinds.
