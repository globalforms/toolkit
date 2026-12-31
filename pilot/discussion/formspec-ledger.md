# Advanced FormSpec attributes

Reviewed 31 December 2026 against [main at c62137a](https://github.com/globalforms/toolkit/tree/c62137a) with [PR #49]. The producer contract is **pilot-2**. The first two columns describe current support. The last column tracks proposed changes. Open and draft PRs are excluded from current support.

**Review priority** — Review the `pilot-3` reader in [PR #49] as a whole: choice bounds, attachment requests and [rules](rules-engine.md). The producer contract stays `pilot-2`. Scoring the new rules, Track B completeness and repeated records ([#44]) remain open.

## Field structure and rules

| Attribute | Current schema and scoring | Pending work and status |
| --- | --- | --- |
| Choice cardinality | Through `pilot-2` a choice can carry `[min, max]`. From `pilot-3` it carries [named bounds](cardinality-bounds.md) and Track B compares several selected options. Earlier references retain scalar scoring. | **Experimental.** [#44] also covers record counts and distinct document types. |
| Attachments | From `pilot-3` an [attachment field](attachment-fields.md) records a document request. Track A reports requests in a diagnostic outside the ranked components. A rule can require, prohibit or test a request, which covers all five examples of [#47]. | **Experimental.** Review request matching. Rules on requests and supplied documents are not scored. |
| Repeated records | Sections can nest. There is no repeat declaration or matching of record instances. | **Discussion** [Repeating blocks](repeats-5-pages.md) and [#44]. Define instance alignment and count records independently of printed rows. |
| Composite fields | Fields can own multiple regions. Only sections have a parent link. | **Decision pending** [#40]. Test whether a parent field adds meaning and how to avoid scoring a child twice. |
| Tables | Regions have page coordinates. No explicit row, column or header links. | **Investigation** [#41]. Compare recovery from geometry and evidence with explicit table annotations. |
| Applicability | Through `pilot-2` a choice option activates fields or sections through `eq` or `ne`, and Track A ranks those edges. From `pilot-3` a [`not_fill` rule](rules-engine.md) can depend on ticked options, supplied answers, printed facts and combinations. It is not scored yet. Track B uses reviewed expected entries to identify active fields. | **Experimental.** Review the format under [#46]. A declaration that contradicts supplied documents is not reported. |
| Requiredness | Through `pilot-2` choice-triggered `required` rules are a Track A diagnostic. From `pilot-3` `fill` and `optional` rules share the conditions above and are not scored yet. Track B can credit a missing answer when expected. Its `complete` result measures case success, not submission readiness. | **Decision pending** [#46]: which actions to rank. [#7] needs a separate readiness check with required, optional and prefilled cases. |
| Roles and section titles | Track A scores section membership and resolves roles from field, ancestor sections, then evaluator default. Titles are stored without a separate title score. | **Discussion** [Roles](role-evaluation.md) and [section titles](section-titles-5-pages.md). Decide how section context distinguishes similar fields and actors. |
| Evidence | Fields, sections, rules and validations can cite anchors. Track A compares validation claims independently of citation quality. | **Proposal** [#39] measures field evidence recovery alongside alignment coverage. |

## Rules in `pilot-3`

[When to fill a field](rules-engine.md) implements the [proposal based on 26 forms](https://github.com/globalforms/toolkit/issues/46#issuecomment-8088143561) and the [28 December clarification](https://github.com/globalforms/toolkit/issues/46#issuecomment-8139513444). Rules use `fill`, `not_fill` and `optional` for printed instructions. A field without a printed instruction gets no rule. A section is shorthand for the same action on every field, with no inheritance or override priority. Cardinality, roles, validation and printed “N/A” markers are separate concerns. See the [tests](../../tests/test_rules.py) and [fixture](../../fixtures/rules/review.json).

**Open questions** — Which actions should Track A rank? How prescriptive must the wording of printed facts be for predictions to match them consistently? How should a declaration be checked against independently required proof? “At least one of these”, number and age comparisons, and rules inside repeated records are not supported.

**Next test** — The [proposed Track B review](https://github.com/globalforms/toolkit/issues/46#issuecomment-8093533087) will use multiple scenarios per form on a subset of the 26 forms. Check whether Track A annotations suffice to decide applicability, requiredness, validity and submission completeness, including section exceptions and additional conditions.

## Answer types and rendering

| Attribute | Current schema and scoring | Pending work and status |
| --- | --- | --- |
| Types and printed constraints | Types are `text`, `date` and `choice`. Track A scores type in the field match and reports a separate diagnostic for date format, length, ASCII digits and checksum claims. Track B does not run these predicates on every entry. | **Proposal** [#9]. Separate numeric types from identifiers and test document constraints during completion. |
| Calendar and date format | The producer supports three date masks. Track B compares dates using Python’s ISO date parser. | **Draft** [PR #35] adds the Republic of China calendar and grades dates as printed. Resolve the interchange format and add reviewed examples. |
| Numbers and units | No numeric field type or unit property. The scorer has no unit conversion. | **Discussion** [Numbers](numbers-5-pages.md) and [units](units-5-pages.md). Specify when formatting or conversion preserves the answer. |
| Marking instructions | Option ownership links a choice to its region. There is no explicit marking instruction. | **Proposal** [PR #34] includes the marking examples from #42 and proposes field-level `renderAs`. Decide which instructions affect completion. |
| Signatures and stamps | No dedicated representation for permitted marks or signing authority. | **Discussion** [Signature and stamp requirements](signature-or-stamp-observation.md). Separate what the form permits from what the scenario supplies. |
| Labels and text variants | Track A compares normalized labels. Track B compares normalized text with no list of accepted variants. | **Discussion** [Labels](labels-5-pages.md) and [text renderings](text-renderings-5-pages.md). Define acceptable differences separately for each track. |
| Narratives | Free text uses the same comparison as short text. | **Discussion** [Narratives](narratives-5-pages.md). Decide how to credit equivalent facts in different wording. |

## Merged tools and evidence

- [PR #45] added optional [DocLang generation and translation](../../docs/doclang.md). Translation preserves the original page images and coordinates. These tools do not change the FormSpec producer contract or scoring.
- [PR #43] added the [recovery audit](recovery-audit.md), [annotation guidance](annotation-and-prompt-guidance.md) and [geometry experiment](../recovery/README.md#refine-an-archived-prediction). Review field association separately from overlap. Refinement was tuned on four selected pages and remains experimental. Published scoring thresholds are unchanged.

## Related reviews

- [PR #22] provides an incident geometry editor and FormSpec round-trip test. Semantic editing remains separate.
- [PR #34] combines the illustrated observations and rendering proposal. Its rule and repeat examples retain earlier encodings for comparison.
- [PR #35] remains a separate calendar proposal. Reconcile its Track B changes with [PR #49] before merging both.

## Updating the ledger

[Update this ledger in the same PR](../../CONTRIBUTE.MD#required-formspec-ledger-update) whenever a capability, interpretation or tracked decision changes. Check the [schema](../../src/globalforms/spec.py), [Track A](../../src/globalforms/metrics/track_a.py), [Track B](../../src/globalforms/metrics/track_b.py) and [tests](../../tests/) as applicable. Record the review date and base commit. Describe implemented behavior separately from open decisions.

[PR #34] collects worked examples for review. The end-to-end audit is tracked in [#6].

[#6]: https://github.com/globalforms/toolkit/issues/6
[#7]: https://github.com/globalforms/toolkit/issues/7
[#9]: https://github.com/globalforms/toolkit/issues/9
[#39]: https://github.com/globalforms/toolkit/issues/39
[#40]: https://github.com/globalforms/toolkit/issues/40
[#41]: https://github.com/globalforms/toolkit/issues/41
[#44]: https://github.com/globalforms/toolkit/issues/44
[#46]: https://github.com/globalforms/toolkit/issues/46
[#47]: https://github.com/globalforms/toolkit/issues/47
[PR #34]: https://github.com/globalforms/toolkit/pull/34
[PR #35]: https://github.com/globalforms/toolkit/pull/35
[PR #22]: https://github.com/globalforms/toolkit/pull/22
[PR #45]: https://github.com/globalforms/toolkit/pull/45
[PR #43]: https://github.com/globalforms/toolkit/pull/43
[PR #48]: https://github.com/globalforms/toolkit/pull/48
[PR #49]: https://github.com/globalforms/toolkit/pull/49
