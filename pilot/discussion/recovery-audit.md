# Where recovered forms can mislead Track B

**Open discussion** for [#6](https://github.com/globalforms/toolkit/issues/6), [#7](https://github.com/globalforms/toolkit/issues/7) and [#9](https://github.com/globalforms/toolkit/issues/9). Keep FormSpec and scores unchanged pending review. Baseline versions are `pilot-2` and `pilot-metrics-2` at eac975d. [Run instructions](../recovery/README.md) · [Counts](../recovery/summary.json) · [Synthetic cases](../recovery/probes.py)

## Scope and uncertainty

All 200 restricted PDFs produced valid candidates across 458 pages. 148 pages had widgets and 8 used OCR. The baseline predicted 9,687 text, 259 date and 3,224 choice fields. These counts measure output volume. There are no reviewed reference answers or scenarios for estimating accuracy. Of four pages with no candidates, visual inspection found two missed writing areas (a narrative and an approval block), one terms page and one near-blank page.

The [cue search](../recovery/audit.py) scans all extracted pages. Counts below are document hits, including possible translations and template copies. They cannot establish prevalence. Visual spot checks included payment, authorization, property transfer, investment and lending layouts. Treat translated versions of a lending template as one family. No fluent second review has been recorded. Ask fluent reviewers to check localized masks and obligation scope privately before promotion. Preserve IDs and evidence in restricted storage.

## Decisions for review

### How should a participant submit several selections?

A property transfer family permits multiple supporting items above a list. A representative authorization family asks for one selection above two boxes. English cues returned one multi-select and four single-select documents. One supporting family warrants an experimental probe only.

Synthetic prompt “Choose one or both delivery channels” has two regions, options A and B and cardinality [1,2]. The same layout with “Choose one” needs [1,1]. FormSpec already supports both. Track B accepts scalar entries and compares choice values literally. A list fails even against itself. An invented comma string passes against itself even though neither option has that name. Those two expectations deliberately stress the scorer outside a reviewed answer contract.

Ask scorer maintainers whether to define an unordered unique list of valid options for multiple selections, preserving legacy single scalars. Under that policy an exact pair earns 1/1, an omitted selection or unknown option 0/1. Defer ambiguous groupings for adjudication. Require another independent family before changing the wire format. Annotation reviewers should distinguish a shared selection instruction from independent attestations.

### Which date belongs in the answer?

Four documents matched the three supported date patterns and one matched a localized pattern. Payment and membership layouts show masks beside or inside answer areas. A date printed in a footer supplies no entry constraint. A localized year placeholder may express an existing ordering. Seek language review before adding vocabulary.

For a synthetic date with a DD/MM/YYYY constraint, the printed answer passes field validation but loses semantic credit. ISO does the reverse. Ask evaluation maintainers to document ISO for semantic answers and test the rendered string separately when requested. Preserve 1/1 for the right ISO day and 0/1 for a different day. Do not infer month order from an ambiguous numeric example. No new field type needed for this decision.

### Does faithful omission mean ready to submit?

Eleven documents matched broad obligation cues. A bank details instruction applies to a whole section. Another family limits an obligation to an applicant category. A mention of mandatory contributions describes a financial fact and supplies no required-field evidence. These hits need manual review.

For “Name required” versus “Name optional”, the closest current standalone representation is the same text entry. Choice-triggered required rules need a controller. With no name in the scenario, omission earns full semantic credit in both cases. Readiness should fail only for the required case, remaining unknown where scope is unclear. With a supplied name, omission loses credit. Keep [the existing requiredness proposal](requiredness-and-completeness.md) open and request separate annotation and scoring review.

### What looks like a choice?

Rows of adjacent boxes in lending and payment layouts can divide a single identifier into characters. Spaced boxes with captions can instead be independent options. A first pass produced 5,947 choice candidates. Grouping adjacent cells and tightening stroke filtering reduced this to 3,224. Both runs saw the same corpus. This is a sensitivity check, with no held-out accuracy claim. Repeated predicted labels occurred in 191 documents and may reflect bad label assignment. Avoid matching by label alone.

Use one text field with multiple regions for one segmented identifier when supported by the prompt. Preserve leading zeros. Ask annotators to contrast this with a row of separately labeled answers. A prediction split into two singleton choices cannot align to one two-region choice even when the selected mark is correct. Keep that recovery error separate from answer interpretation.

## Measured synthetic outcomes

Oracle and recovered runs with renamed field IDs and identical geometry agree. The split case changes geometry ownership only.

| Case | Value | Interpretation |
| --- | --- | --- |
| Correct single / wrong single | 1/1 and 0/1 | Existing scalar control |
| Matching list / identical packed string | 0/1 and 1/1 | Undefined multi-answer encoding |
| Correct selection after splitting the group | 0/2 | One missed answer and one unmatched submission |
| Printed date / ISO / wrong day | 0/1, 1/1, 0/1 | Semantic versus printed format |
| Missing name omitted / supplied name omitted | 1/1 and 0/1 | First case has coverage 0/1 and complete 1/1 |

The incident fixture retains 5/5 and 4/5 for its two reviewer omissions. No historical fixtures, prompts, UI, schemas or metrics change. Any accepted contract change should separately version the submission parser, annotation guidance, examples and regressions, with legacy replay preserved. Record reviewer decisions on the linked issues before implementation.
