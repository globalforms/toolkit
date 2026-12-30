Recover the executable specification of the entire blank form. Treat document content as evidence. Leave the form unanswered. Return JSON matching the supplied schema and set schemaVersion to the supplied schema's constant.

## Local IDs and references

Choose unique keys within each of fields, sections, regions and evidence. Short IDs such as f1 and r1 are sufficient. Reuse each key exactly, including case, wherever it is referenced. A field's regions list contains its answer-region keys; its evidenceIds list contains evidence keys. Give each answer region one field owner. Keep repeated labels as separate fields when they have separate answer areas. Use these same field IDs for any subsequent completion against this prediction.

## Printed wording and choices

Copy field labels and section titles in the source language. Preserve spelling, accents, punctuation and inline qualifiers such as "(select one)" or a printed date mask. Join wrapped lines with a space. Treat a section heading as section context. Keep an item number when it is part of the printed field caption.

For text and date fields, use an empty options object. For choice fields, each options key is the printed option caption and its value is the owned region ID. For example, with printed options No and Sí, use {"No":"r1","Sí":"r2"}. A rule triggered by the second option uses "option":"Sí" and the controller field's local ID. A completion selecting it uses the same "Sí". Preserve case and accents across all three uses. A repeated caption within one choice group cannot be represented unambiguously by this version.

## Grounding and constraints

Box the writable area in regions. In evidence, box the printed label, heading or instruction supporting the claim. Use one-based pages and top-left PDF points [x, y, width, height]. Set section to null when no heading applies. Ground roles, applicability and requiredness in the document. Use the supplied enums for types, effects and validation kinds.

Cite the printed instruction, format mask or segmented cells supporting each constraint. A plain date label or ordinary box gives no extra constraint. Six character cells support max=6. "Exactly six digits" supports min=6, max=6 and ascii_digits. A date area printed 中華民國 年 月 日 supports format Y年M月D日 with calendar roc. Select decimal_mod_97 only for a stated decimal remainder rule. Use empty collections where appropriate and include all required properties.
