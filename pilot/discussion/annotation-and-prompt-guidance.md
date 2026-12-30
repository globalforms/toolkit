# Track A annotation and prompt guidance

Proposed conventions for annotators, reviewers, and model prompts in the [five-form audit](https://github.com/globalforms/toolkit/issues/6). The FormSpec snippets are illustrative. The [FormSpec schema](../../src/globalforms/spec.py) defines the wire format.

For a practical check, compare the [recovery audit](recovery-audit.md) with the [geometry experiment](../recovery/README.md#refine-an-archived-prediction). Inspect field ownership and row placement before interpreting an overlap score. The four selected pages informed tuning. They cannot establish a scoring threshold.

## Annotate the prompt and answer area

- Transcribe the full local field prompt in `label`, preserving wording, punctuation, and language in reading order. Preserve a printed line break as a newline in the string. Put section titles and shared role headings on the section when they are printed separately from the field prompt.
- Reference printed prompts or other supporting marks through `evidenceIds`. Give each contiguous evidence block its own anchor in `evidence`. Reuse an anchor when the same printed heading supports multiple annotations. Use multiple anchors when the supporting text occupies disjoint blocks.
- Reference writable targets through `regions`. Store each target separately from the printed evidence. Both kinds of anchors use one-based pages and top-left PDF-point `[x, y, width, height]` boxes.

### Can label and answer boxes overlap?

**Proposed review rule.** Can a reader tell which prompt owns the answer
from the layout, and does the field link to that same writable region in
FormSpec? Check both. Then check that the expected answer fits without
covering printed text or crossing a cell boundary.

A rectangle around a wrapped label can include blank space beside its
last line. An answer can occupy that space even though the two rectangles
intersect. Forcing them apart can leave too little room to write.

### Field 39 — Where should an answer box begin?

![Green boxes align vertically. Red boxes follow the labels.](images/field-39.png)

When several rows share a blank answer column without a printed divider,
should every box start immediately after its label (red), or can the boxes
share a left edge (green)?

**Proposal for review.** Accept a shared left edge when it captures the
writable column and stays clear of printed text. A gap after a
short label is fine. Check each row separately.

| Printed label | Green box | Reason |
| --- | --- | --- |
| Nombre del médico | Accept | The answer starts in the blank column. |
| Dirección | Accept | The shorter label leaves a larger gap before the same column. |
| Suite del apartamento | Accept | The label still ends before the column begins. |
| Ciudad, Estado, Código postal | Correct before accepting | The shared edge cuts through “postal”. Move this edge right, past the printed text, as in red. |

Either left edge can work for Dirección. Prefer the visible column when
drawing a new box, and accept a wider box if it serves the same row.

### Field 41 — How tall should the answer box be inside a printed cell?

![Green is a thin strip. Red crosses the bottom border.](images/field-41.png)

In field 41, the Spanish taxpayer ID prompt wraps across four lines.
The last line ends with “de contribuyente”, leaving room to write to its right.

- **Green is too shallow.** It spans nearly the full cell width but captures
  only a thin strip along the bottom. A line of digits would barely fit.
- **Red is closer.** It uses the space beside the last line, but its bottom
  edge crosses the printed rule into the next row.

**Proposal for review.** Start just after “de contribuyente” and use the
available height beside that line. Keep the top clear of the text above
and stop inside the right and bottom borders. A reviewer should be able
to fit a line of digits inside the region without writing over the prompt
or into the next cell.

### What should overlap measure?

Intersection over union (IoU) measures agreement between two answer
rectangles. It cannot tell whether extra area is harmless whitespace,
printed text or part of another cell. A wide and a narrow box can both
work for Dirección, while a small extension across a border can leave
IoU high despite a real error.

The [pilot matcher](../../src/globalforms/metrics/alignment.py) requires
same-page overlap covering at least 50% of the reference and 20% of the
prediction. Field pairing depends on matching the full set of owned
regions. A geometry miss can therefore also prevent field credit.

Consider two hypothetical boxes of equal height, one fully inside the
other and 40% as wide. IoU is 0.40 in either direction. With the wider
reference, coverage is 40% of the reference and 100% of the prediction,
so the pair fails. Reverse them and the pair passes (100% and 40%).

**Suggested pilot.** Keep published scoring fixed. Have two annotators
independently box a sample of aligned rows and wrapped labels. Adjudicate
field ownership and usability separately. Include wrong-row matches,
clipped writing space, text collisions and border crossings as controls.

1. Report one-to-one field correspondence separately from localization,
   following the [shifted-box proposal](track-a-shifted-box-matching.md).
   Require consistent page, row or cell and ownership. Repeated label
   text alone cannot resolve an ambiguous pairing.
2. Report IoU and both coverage fractions for paired boxes, plus unmatched
   counts. Flag text and border conflicts for visual review where the
   underlying text or cell geometry is unavailable.
3. For ambiguous layouts, compare the current result with a match against
   any reviewer-approved alternative for the same target. Count the target
   once. Measure how many usable boxes this recovers and how many invalid
   controls it admits before considering a scoring change.

### Bilingual label

A Chinese line and an English line above or beside one writable target form one field. An illustrative `fields` entry:

```json
{
  "name_in_chinese": {
    "type": "text",
    "label": "姓名（中文）\nName in Chinese",
    "section": null,
    "evidenceIds": ["e1"],
    "regions": ["r1"],
    "options": {}
  }
}
```

Anchor `e1` around both printed lines if they occupy one block. If the translations are printed in separate blocks, link both anchors, for example `["e1", "e2"]`. In either case, `r1` encloses the same writable target. Track A normalizes case and whitespace for label comparison, so the newline and an inter-line space compare equally. Omitting either language changes the label being scored.

### Repeated roles

Use a short field ID that preserves distinctions on the page. With a single printed “Applicant name” and “Applicant address,” `name` and `address` are sufficient IDs. Keep the full printed prompts in `label`.

When both Applicant and Guardian sections contain prompts printed as “Name” and “Address,” use the following convention:

| Section and section role | Field ID | Printed label |
| --- | --- | --- |
| Applicant / `applicant` | `applicant_name` | Name |
| Applicant / `applicant` | `applicant_address` | Address |
| Guardian / `guardian` | `guardian_name` | Name |
| Guardian / `guardian` | `guardian_address` | Address |

Link fields to their sections and anchor each role heading as section evidence. Use a field-level `role` when the field itself establishes a different assignment. The role prefix makes references readable. Track A resolves the role from the field or section hierarchy, with an optional evaluator default.

### Nearby fields with duplicate labels

Suppose two adjacent rows both print “Name” under the same role, each with its own blank. Use a printed distinction such as a row heading when available. Otherwise, assign `name_1` and `name_2` in document reading order after locating the targets. Keep `label` as `Name` for each. For two stacked rows, the top field links to its own prompt `e1` and blank `r1`, and the lower field links to `e2` and `r2`. Review the two boxes together at page scale and confirm that each covers only its own target.

[Current Track A alignment](../../src/globalforms/metrics/alignment.py) pairs same-page regions one-to-one using overlap thresholds, then aligns fields by their owned regions. A broad box that passes the threshold for both targets can create multiple eligible pairings. Exact ties can depend on ID ordering. [Field and role scoring](../../src/globalforms/metrics/track_a.py) happens after alignment.

## Prompt excerpt for prediction drafts

> Locate each writable target and its supporting printed prompt. Emit separate answer-region and evidence anchors in top-left PDF points. Transcribe the complete local prompt in `label`. Keep both printed languages for a bilingual prompt, preserving their reading order.
>
> Give each field a short, document-unique ID. Use a role or section qualifier when it distinguishes otherwise similar fields, and record the role in the field or section property when supported by the form. When no printed distinction is available, number duplicates by page and document reading order, independent of output order.
>
> Use short unique IDs for anchors, for example `e1` and `r1`. Reuse an evidence ID for the same printed block where appropriate. Check adjacent targets individually and verify that each field links to its own writable region. Report unresolved readings or ownership ambiguities for review alongside the draft.

## Review before accepting a reference

- Compare bilingual labels and evidence boxes against the page.
- Check role assignments against local prompts and section headings.
- Inspect adjacent or overlapping boxes together and verify each field-to-region link. Check that all references resolve and that each answer region has one owner.
- Keep the original prediction and record corrections or unresolved cases separately. Treat prediction-derived annotations as drafts until a reviewer has checked them against the source.

For discussion, should the pilot adopt this transcription convention for all scored labels, and should authors use role-qualified field IDs only when they help distinguish fields?
