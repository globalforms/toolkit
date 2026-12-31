# FormSpec and evaluation proposals

Start with the [Aetna worked review](aetna-proposal-review.md), then read the proposals relevant to the decisions below. Use the existing [annotated Aetna fixture](../../fixtures/annotations/aetna/README.md) to check which claims the example supports. The briefs describe proposed changes and open decisions. Track A recovers a FormSpec from a blank form. Track B completes a scenario using a FormSpec.

Use the [FormSpec change process](../../CONTRIBUTE.MD#proposing-a-formspec-change) to turn observations into reviewed proposals.

See the [advanced FormSpec attribute ledger](formspec-ledger.md) for current scoring support, open proposals and remaining decisions.

## FormSpec and scoring decisions

| Read | Decision for review |
| --- | --- |
| [Five end-to-end examples](five-end-to-end-examples.md) | Which distinctions recur across forms and merit changes to the spec or evaluator? [Audit issue #6](https://github.com/globalforms/toolkit/issues/6) |
| [Field types and document validations](field-types-and-validations.md) | Which answer types belong in FormSpec, and how should Track A and Track B score printed constraints? [Issue #9](https://github.com/globalforms/toolkit/issues/9) |
| [Requiredness and completeness](requiredness-and-completeness.md) | How should Track B score applicability, omitted answers, and completeness? [Issue #7](https://github.com/globalforms/toolkit/issues/7) |
| [Roles](role-evaluation.md) | How should the evaluator score field ownership and anonymous actors? |
| [Supporting documents](supporting-documents.md) | What evidence should support an attachment requirement, and how should Track B score it? |
| [Validation strategy](validation-strategy.md) | Which document-specific validations should be recovered and applied during completion? |
| [Shifted answer-box matching](track-a-shifted-box-matching.md) | When should Track A allow a second alignment pass for shifted boxes? |
| [Annotation and prompt guidance](annotation-and-prompt-guidance.md) | Which conventions should annotators and participants share for grouping, labels, and evidence? |
| [Signature and stamp requirements](signature-or-stamp-observation.md) | Does the pilot need to distinguish permitted marks, scenario evidence, and submission readiness? |
| [How many options to tick](cardinality-bounds.md) | Should choice cardinality use named bounds, and how should Track A and Track B score them? [Issue #44](https://github.com/globalforms/toolkit/issues/44) |
| [Documents to enclose](attachment-fields.md) | Should FormSpec record document requests as attachment fields, and how should Track A match and score them? [Issue #47](https://github.com/globalforms/toolkit/issues/47) |
| [When to fill a field](rules-engine.md) | Should rules say fill, not fill or optional, with printed facts for conditions no box asks? [Issue #46](https://github.com/globalforms/toolkit/issues/46) |

## Synthetic worked examples adapted from Jishu Sengupta

| Read | Decision for review |
| --- | --- |
| [Attachments](attachments-5-pages.md) | How should attachment requests and supplied evidence be represented and scored? |
| [Labels](labels-5-pages.md) | When should differences in label text affect a match? |
| [Narratives](narratives-5-pages.md) | How should Track B score narrative answers that express the same facts? |
| [Numbers](numbers-5-pages.md) | When should differently formatted numeric answers count as equivalent? |
| [Repeating blocks](repeats-5-pages.md) | How should repeated instances be identified and aligned? |
| [Rules](rules-5-pages.md) | How should conditional applicability be represented and evaluated? |
| [Section titles](section-titles-5-pages.md) | How should section context establish ownership and distinguish similar fields? |
| [Text renderings](text-renderings-5-pages.md) | Which valid renderings of the same text should receive credit? |
| [Units](units-5-pages.md) | How should the spec and evaluator handle printed units and equivalent quantities? |

## Observed in pilot-corpus forms, with pictures

The first nine briefs each show five forms from the pilot corpus. The field rendering brief revisits three excerpts and adds two synthetic contrasts. The attachment examples follow [#49](https://github.com/globalforms/toolkit/pull/49). The rules and repeats briefs distinguish current discussions from earlier encodings. Field rendering remains a proposal. The pictures are redrawn excerpts in our own wording: they keep each form's layout and mark what the example is about, without corpus page images, document identifiers or original text.

| Read | Decision for review |
| --- | --- |
| [Documents to attach](observed/attachments.md) | Should FormSpec gain an attachment field for documents the form asks for? |
| [Labels](observed/labels.md) | Should Track A compare labels by text similarity instead of exact match? |
| [Narratives](observed/narratives.md) | Should Track B judge free-text answers by the facts they state? |
| [Numbers](observed/numbers.md) | Should Track B compare numeric answers by value instead of text? |
| [Repeating blocks](observed/repeats.md) | How should FormSpec mark printed copies of one block and their limits? |
| [Rules](observed/rules.md) | Should a rule condition test typed answers, unasked facts, and combinations? |
| [Section titles](observed/section-titles.md) | Should Track A score section titles that say whose data a block holds? |
| [Text renderings](observed/text-renderings.md) | Should Track B accept the other correct ways to write the same text? |
| [Units](observed/units.md) | Should FormSpec record the printed unit of a value? |
| [Field rendering](observed/field-rendering.md) | Should a field record how to mark its answer when the form specifies it? |

Earlier review threads remain available for [Jishu's examples](https://github.com/globalforms/toolkit/pull/10), [the Aetna review](https://github.com/globalforms/toolkit/pull/12), [shifted-box matching](https://github.com/globalforms/toolkit/pull/14), and [annotation guidance](https://github.com/globalforms/toolkit/pull/15). The [Python Gateway, contract and scoring starter](https://github.com/globalforms/toolkit/pull/13) has its own implementation review.

## Recovery audit and geometry experiment

[Candidate recovery and Track B probes](recovery-audit.md) cover selection lists, date rendering, requiredness and segmented entries. The [geometry experiment](../recovery/README.md#use-an-existing-prediction) aligns saved predictions to PDF controls and ruled cells.
