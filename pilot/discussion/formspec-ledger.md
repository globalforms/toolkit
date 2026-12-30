# Advanced FormSpec attributes

Reviewed 30 December 2026 against [main at e84b280](https://github.com/globalforms/toolkit/tree/e84b280). The producer contract is **pilot-2**. The first two columns describe current support. The last column tracks proposed changes. Open and draft PRs are excluded from current support.

**Review priority** — Review choice bounds and attachment requests together in [PR #49], which includes [PR #48]. Rules for multi-select controllers, conditional document requests and Track B attachment completion remain open under [#46]. Repeated records remain separate under [#44].

## Field structure and rules

| Attribute | Current schema and scoring | Pending work and status |
| --- | --- | --- |
| Choice cardinality | A choice can carry `[min, max]`. Track A checks it when present in the reference. Track B compares a single value. | **Open** [PR #49] adds named bounds and multi-select answers for `pilot-3` references. Earlier references retain scalar scoring. [#44] also covers attachment and record counts. |
| Attachments | A checkbox can record a declaration. There is no field for the supporting documents themselves. | **Open** [PR #49] adds a Track A diagnostic for examples 3 and 4 of [#47]. Examples 1, 2 and 5 depend on [#46]. Track B remains open. |
| Repeated records | Sections can nest. There is no repeat declaration or matching of record instances. | **Discussion** [Repeating blocks](repeats-5-pages.md) and [#44]. Define instance alignment and count records independently of printed rows. |
| Composite fields | Fields can own multiple regions. Only sections have a parent link. | **Decision pending** [#40]. Test whether a parent field adds meaning and how to avoid scoring a child twice. |
| Tables | Regions have page coordinates. No explicit row, column or header links. | **Investigation** [#41]. Compare recovery from geometry and evidence with explicit table annotations. |
| Applicability | A choice option can activate fields or sections through `eq` or `ne`. Track A scores rule edges. Track B uses reviewed expected entries to identify active fields. | **Under discussion** [#46] proposes conditions on values, presence and combinations of facts. Cross-field consistency remains open. |
| Requiredness | Choice-triggered `required` rules have a separate Track A diagnostic. Track B can credit a missing answer when expected. Its `complete` result measures case success, not submission readiness. | **Under discussion** [#46] distinguishes printed obligations, prohibitions and explicit optionality. [#7] needs a separate readiness check with required, optional and prefilled cases. |
| Roles and section titles | Track A scores section membership and resolves roles from field, ancestor sections, then evaluator default. Titles are stored without a separate title score. | **Discussion** [Roles](role-evaluation.md) and [section titles](section-titles-5-pages.md). Decide how section context distinguishes similar fields and actors. |
| Evidence | Fields, sections, rules and validations can cite anchors. Track A compares validation claims independently of citation quality. | **Proposal** [#39] measures field evidence recovery alongside alignment coverage. |

## Rules under discussion in [#46]

The [proposal based on 26 forms](https://github.com/globalforms/toolkit/issues/46#issuecomment-8088143561) uses `fill`, `not_fill` and `optional` for printed instructions. A field without a printed instruction gets no rule. Only an explicit instruction makes it optional. Cardinality, roles, validation and printed “N/A” markers are separate concerns.

The [28 December clarification](https://github.com/globalforms/toolkit/issues/46#issuecomment-8139513444) treats a section as shorthand when the same action applies to every field. There is no inheritance or override priority. If a spouse section asks for an employer only when the spouse works, the employer rule includes both conditions. An explicitly optional fax gets its own rule. A single `not_fill` can still cover the whole section when there is no spouse.

**Open questions** — How should annotations identify printed facts so predictions can match them and scenarios can assign true, false or unknown? How should a declaration be checked against independently required proof? The discussion favors dropping `iff`. A separate consistency check remains undecided.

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
