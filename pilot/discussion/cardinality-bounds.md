# Selection cardinality as named bounds

Implements the choice-field part of [#44](https://github.com/globalforms/toolkit/issues/44). Attachments and repeated sections are not in the schema yet, so they are left to #47 and later work.

## 1. Observation

Some forms state how many options to tick: "Tick two", "Tick at least one", "select one". The [attachments brief in #34, example 3](https://github.com/globalforms/toolkit/pull/34) shows why the quantity needs its own definition. One tick declares two photos, and three printed ID rows are one choice. #44 proposes one format, `{"min": …, "max": …}`, with unstated bounds omitted, for choices, attachments and repeats. For a choice it counts distinct selected options.

Affected tasks: recovery (Track A) and completion (Track B).

## 2. What pilot-2 does today

`pilot-2` writes the bounds as a `[min, max]` pair and checks `0 <= min <= max <= options`. Track B accepts only one string per choice. So a form that asks for two ticks can be annotated as `[2, 2]`, but its correct answer cannot be scored.

The [cardinality fixture](../../fixtures/cardinality) is a synthetic "Contact preferences" form:
- **Methods:** "Tick two ways we may contact you" (Phone, Email, Post), bounds `{"min": 2, "max": 2}`.
- **Updates:** "Which updates would you like? Tick at least one." (Billing, Service, Offers), bounds `{"min": 1}`.

Track B, scenario `robin`. **main** uses the same form as `pilot-2` pairs `[2, 2]` and `[1, 3]`; **this branch** gives the same counts on the pilot-2 form and the pilot-3 form.

| Submission for "methods" | main: value | main: coverage | branch: value | branch: coverage | Outside bounds |
|---|---|---|---|---|---|
| `["Email", "Phone"]` (correct, reordered) | 1/3 | 1/3 | 3/3 | 3/3 | none |
| `["Phone", "Phone"]` | 1/3 | 1/3 | 2/3 | 3/3 | methods |
| `"Phone"` | 1/3 | 2/3 | 2/3 | 3/3 | methods |
| `["Phone", "Email", "Post"]` | 1/3 | 1/3 | 2/3 | 3/3 | methods |
| `[]` | 1/3 | 1/3 | 2/3 | 2/3 | none (absent) |

On main even the correct answer fails, because both multi-select fields are rejected.

## 3. Corpus evidence

This change adds no new corpus evidence. The motivating cases are the redrawn examples and counts in #34 and the contract agreed in #44. The fixture is synthetic, and no corpus page, identifier or excerpt is included.

## 4. Change and fixture impact

| | pilot-2 (unchanged) | pilot-3 (this branch) |
|---|---|---|
| Exactly two | `[2, 2]` | `{"min": 2, "max": 2}` |
| At least one | `[1, 3]` on three options | `{"min": 1}` |
| At most one | `[0, 1]` | `{"max": 1}` |
| No stated quantity | omitted | omitted |

**Validator.**
- `FormSpec` reads `pilot-3` with named bounds only, and `pilot-0`–`pilot-2` with pairs only.
- It rejects empty bounds, explicit nulls, booleans, fractions, negatives, `min > max` and bounds above the option count.
- `PredictFormSpec` and its JSON schema are unchanged: producers still emit `pilot-2`.

**Track A.**
- Old `pilot-2` pairs are compared exactly as before.
- Other comparisons drop bounds that add nothing (a zero minimum, or a maximum equal to the option count).
- The new diagnostic `cardinality_bounds` scores each lower and upper bound separately:

| Prediction | Joint fields | `cardinality min` | `cardinality max` |
|---|---|---|---|
| `positional` (pilot-2 pairs) | 3/0/0 | 2/0/0 | 1/0/0 |
| `invented-maximum` (`{"min": 1, "max": 1}` on updates) | 2/1/1 | 2/0/0 | 1/1/0 |
| `omitted-minimum` (`{"max": 2}` on methods) | 2/1/1 | 1/0/1 | 1/0/0 |

From pilot-3 on, an omitted cardinality is a reviewed absence, so an invented maximum counts as a false positive. In older references, only fields that record cardinality are evaluated.

**Track B.**
- A choice answer may be a string or a list. It is compared as a set of distinct options.
- A list is valid only for a choice field, and an empty list counts as absent.
- `quantity_violations` reports supplied selections that fall outside the bounds.

**Kept outside ranked scores.** Both new diagnostics are separate functions, so the outputs of `track_a` and `track_b` keep their keys. The published incident scores are unchanged. The incident `[1, 1]` pair, rewritten as `{"min": 1, "max": 1}` in `pilot-3`, gives identical Track A and Track B results on every incident prediction and submission.

## 5. Open questions

1. **Version names.** `pilot-3` is a working name for the reader. The scorer stays `pilot-metrics-2`. What should the next schema and scorer versions be called?
2. **Producer schema.** Should it move to named bounds now, or once with #46 and #47, so producers, prompts and caches change once?
3. **"Two different forms of ID".** This needs a count of distinct document types, not instances. A uniqueness constraint was suggested in #44 and is not decided. Nothing here encodes it.
4. **Repeats and attachments.** Bounds for these, and the unconditional group obligation, wait for those field kinds.
