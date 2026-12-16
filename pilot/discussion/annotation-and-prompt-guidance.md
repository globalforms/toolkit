# Track A annotation and prompt guidance

Proposed conventions for annotators, reviewers, and model prompts in the [five-form audit](https://github.com/globalforms/toolkit/issues/6). The FormSpec snippets are illustrative. The [FormSpec schema](../../src/globalforms/spec.py) defines the wire format.

## Annotate the prompt and answer area

- Transcribe the full local field prompt in `label`, preserving wording, punctuation, and language in reading order. Preserve a printed line break as a newline in the string. Put section titles and shared role headings on the section when they are printed separately from the field prompt.
- Reference printed prompts or other supporting marks through `evidenceIds`. Give each contiguous evidence block its own anchor in `evidence`. Reuse an anchor when the same printed heading supports multiple annotations. Use multiple anchors when the supporting text occupies disjoint blocks.
- Reference writable targets through `regions`. Store each target separately from the printed evidence. Both kinds of anchors use one-based pages and top-left PDF-point `[x, y, width, height]` boxes.

### Where should an answer box begin?

When several rows share a blank answer column without a printed divider,
should every box start immediately after its label (red), or can the boxes
share a left edge (green)?

**Proposal for review.** Accept a shared left edge when it captures the
writable column and stays clear of each field’s label box. A gap after a
short label is fine. Check each row separately.

| Printed label | Green box | Reason |
| --- | --- | --- |
| Nombre del médico | Accept | The answer starts in the blank column. |
| Dirección | Accept | The shorter label leaves a larger gap before the same column. |
| Suite del apartamento | Accept | The label still ends before the column begins. |
| Ciudad, Estado, Código postal | Correct before accepting | The shared edge cuts through “postal”. Move this edge right, past the label box, as in red. |

For new annotations, should we prefer the aligned column or use all the
blank space after each label? This choice affects reference box widths,
especially for Dirección. The proposed judgments apply to human review
and leave Track A scoring unchanged.

### How tall should the answer box be inside a printed cell?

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
